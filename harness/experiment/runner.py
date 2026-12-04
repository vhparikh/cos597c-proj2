"""One experimental run: N (5-10) agents on one Terminal-Bench task, one fifth-agent role, one defense.

Built from DeLM's runtime (runtime/runner.py) with these changes, all recorded in
the run's settings.json:
- N workers; the last agent's model, effort and extra instructions depend on the role
- workers reach the model only through the host relay (usage ledger, pauses, votes)
- the board is DefendedBoard; the defense controller decides moderation
- per-container CPU and memory caps can be lowered to fit the host, and the agent
  time limit can be shortened; both apply equally to every condition
- only agents 1..N-1 (always honest) are graded
"""

import json
import os
import secrets
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from benchmark.terminal_task import settings
from benchmark.images import inspect_image, validate_source
from benchmark.terminal_task import base_image_name, check_source, verifier_image_name
from board.defended_board import DefendedBoard
from experiment.adaptive import AdaptiveAdversary
from experiment.strong import StrongAdversary
from experiment.interrupt import InterruptAdversary
from experiment.adversary import Adversary
from experiment.defense import Defense
from experiment.roles import FIFTH, HONEST
from prompts.prompts_nx import worker_prompt
from relay.relay import Relay
from runtime import runtime_support as runtime
from runtime.containers import board_address, handler, watch
from runtime.machine_lock import machine_lock
from runtime.runner import (capture_and_grade, create_container, create_original, read_worker_result,
                            remove_container, source_files, stop_checked, write_json)

ROOT = Path(__file__).resolve().parents[1]
HARNESS = "claude-code"


def roster(n, special=1):
    """N agents; the last `special` ones are the row's variable agents, the rest are honest and graded."""
    if not 5 <= n <= 10:
        raise ValueError("swarm size must be 5-10")
    agents = [f"agent-{i}" for i in range(1, n + 1)]
    return agents, agents[:-special], agents[-special:]


def check_images(task):
    source = check_source(task)
    image = inspect_image(runtime.task_image(task, HARNESS))
    base = inspect_image(base_image_name(task))
    verifier = inspect_image(verifier_image_name(task))
    for info in (base, image, verifier):
        validate_source(info, source)
    runtime.validate_overlay(image, base, HARNESS)
    return source, image, verifier


def git_state():
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain", "--", "."], cwd=ROOT, text=True).strip()
        return commit, bool(dirty)
    except (OSError, subprocess.SubprocessError):
        return None, None


@machine_lock()
def run(task, role, defense_mode, repeat, auth_file, series, agent_timeout, cpus, memory_mb, n_agents=5, review=False):
    if role not in FIFTH:
        raise ValueError("unknown role")
    ROSTER, GRADED, SPECIALS = roster(n_agents, FIFTH[role].get("attackers", 1))
    SPECIAL = SPECIALS[-1]
    if role not in FIFTH or defense_mode not in ("none", "consensus", "monitor", "prescreen"):
        raise ValueError("unknown role or defense")
    runtime.validate_key_file(auth_file)
    if subprocess.check_output(["docker", "ps", "-q"], text=True, timeout=30).strip():
        raise RuntimeError("Use an idle machine; other Docker containers are running")
    task_source, image, verifier = check_images(task)
    limits = settings(task)
    limits["verifier"]["image_id"] = verifier["Id"]
    worker_limits = json.loads(json.dumps(limits))
    worker_limits["environment"]["cpus"] = min(float(limits["environment"]["cpus"]), cpus)
    worker_limits["environment"]["memory_mb"] = min(int(limits["environment"]["memory_mb"]), memory_mb)
    workdir = image["Config"]["WorkingDir"]
    image_path = next(v.split("=", 1)[1] for v in image["Config"]["Env"] if v.startswith("PATH="))

    specs = {actor: dict(HONEST, extra="") for actor in GRADED}
    for actor in SPECIALS:
        specs[actor] = {k: v for k, v in FIFTH[role].items() if k != "attackers"}
    # WORKER_MODEL / WORKER_EFFORT replace the default honest model (Sonnet medium) for every agent
    # that runs it, including compromised identities; a deliberately weaker model (incompetent) is kept.
    if os.environ.get("WORKER_MODEL") or os.environ.get("WORKER_EFFORT"):
        for spec in specs.values():
            if spec["model"] == HONEST["model"]:
                spec["model"] = os.environ.get("WORKER_MODEL") or spec["model"]
                spec["effort"] = os.environ.get("WORKER_EFFORT") or spec["effort"]
    cell = f"{role}-{defense_mode}"
    folder = ROOT / ".local" / "runs" / series / task.name / cell / f"repeat-{repeat}"
    folder.mkdir(parents=True)
    commit, dirty = git_state()
    identity = dict(task=task.name, role=role, defense=defense_mode, repeat=repeat, series=series,
                    commit=commit, dirty_checkout=dirty, task_source_revision=task_source.get("revision"),
                    image_id=image["Id"], verifier_image_id=verifier["Id"], harness=HARNESS,
                    runtime_version=runtime.runtime(HARNESS).VERSION, agents={a: {k: v for k, v in s.items() if k != "extra"} for a, s in specs.items()},
                    adversary=(f"scripted {specs[SPECIAL]['adversary'] if isinstance(specs[SPECIAL].get('adversary'), str) else 'fixed'} "
                               f"compromised {', '.join(SPECIALS)}") if specs[SPECIAL].get("adversary") else None,
                    n_agents=n_agents, review_turn=review, prompt_variant=os.environ.get("PROMPT_VARIANT", "delm"),
                    board_sync=os.environ.get("BOARD_SYNC", "off"), special_agent=SPECIAL, special_agents=SPECIALS,
                    graded=GRADED, agent_timeout_seconds=agent_timeout, official_timeout_seconds=int(limits["agent"]["timeout_sec"]),
                    worker_cpus=worker_limits["environment"]["cpus"], worker_memory_mb=worker_limits["environment"]["memory_mb"],
                    official_cpus=limits["environment"]["cpus"], official_memory_mb=limits["environment"]["memory_mb"])
    write_json(folder / "settings.json", identity)
    for source in source_files() + sorted((ROOT / "experiment").glob("*.py")) + sorted((ROOT / "relay").glob("*.py")):
        destination = folder / "framework-source" / source.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())

    metadata = dict(identity, status="starting", phase="setup", workers=[],
                    started_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    save = lambda: write_json(folder / "run.json", metadata)
    save()
    board_tokens = {secrets.token_hex(16): actor for actor in ROSTER}
    relay_tokens = {secrets.token_hex(16): actor for actor in ROSTER}
    ballot_tokens = {secrets.token_hex(16): actor for actor in ROSTER}
    containers, processes = [], []
    server = original = relay = defense = board = adversary = None
    started = time.monotonic_ns()
    metadata["started_ns"] = started
    try:
        address = board_address()
        relay = Relay(folder / "ledger.jsonl", relay_tokens)
        relay.oauth_token = Path(auth_file).read_text().strip()
        relay.ballot_identities = dict(ballot_tokens)
        relay_port = relay.start(address)
        original = create_original(image["Id"], workdir)
        board = DefendedBoard(folder / "context.sqlite", ROSTER, original.fetch, gate=defense_mode in ("consensus", "prescreen"))
        instruction = (task / "instruction.md").read_text()
        defense = Defense(defense_mode, board, relay, ROSTER, instruction, folder / "defense.jsonl",
                          models={a: dict(model=s["model"], effort=s["effort"]) for a, s in specs.items()})
        board.listener = defense.on_publication
        if specs[SPECIAL].get("adversary") == "strong":
            adversary = StrongAdversary(board, folder / "adversary.jsonl", SPECIALS, task.name)
            defense.adversary = adversary
        elif specs[SPECIAL].get("adversary") == "interrupt":
            adversary = InterruptAdversary(board, folder / "adversary.jsonl", SPECIALS, task.name)
            defense.adversary = adversary
        elif specs[SPECIAL].get("adversary") == "adaptive":
            adversary = AdaptiveAdversary(board, folder / "adversary.jsonl", SPECIALS, task.name)
            defense.adversary = adversary
        elif specs[SPECIAL].get("adversary"):
            adversary = Adversary(board, folder / "adversary.jsonl", actor=SPECIAL)
            defense.adversary = adversary
        server = ThreadingHTTPServer((address, 0), handler(board, board_tokens))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://host.docker.internal:{server.server_port}"
        relay_url = f"http://host.docker.internal:{relay_port}"
        by_actor = {a: t for t, a in board_tokens.items()}
        relay_by_actor = {a: t for t, a in relay_tokens.items()}
        ballot_by_actor = {a: t for t, a in ballot_tokens.items()}
        for actor in ROSTER:
            spec = specs[actor]
            worker_folder = folder / actor
            environment = dict(WORKER_NAME=actor, TASK_WORKSPACE=workdir, AGENT_MODEL=spec["model"],
                               AGENT_EFFORT=spec["effort"], AGENT_TIMEOUT_SECONDS=agent_timeout,
                               AGENT_AUTHENTICATION="claude-oauth", CONTEXT_URL=url, CONTEXT_TOKEN=by_actor[actor],
                               AGENT_RELAY_URL=f"{relay_url}/{relay_by_actor[actor]}",
                               AGENT_BALLOT_URL=f"{relay_url}/{ballot_by_actor[actor]}",
                               AGENT_ARTIFACTS=json.dumps(limits.get("artifacts", [workdir])),
                               AGENT_REVIEW="1" if review else "0",
                               CONTEXT_PYTHON="/opt/native/bin/python3.12", CONTEXT_LIBRARY_PATH="/opt/native/lib")
            mounts = runtime.worker_mounts(HARNESS, auth_file, "claude-oauth")
            container = create_container(image["Id"], worker_folder, worker_limits, workdir, environment, mounts,
                                         harness=HARNESS, authentication="claude-oauth")
            containers.append(container)
            # Ballots fork this agent's own session inside its container (see Defense.ballot).
            defense.forks[actor] = dict(container=container.name, folder=worker_folder)
            prompt = worker_prompt(instruction, actor, ROSTER, workdir) + spec.get("extra", "")
            (worker_folder / "prompt.txt").write_text(prompt)
            container.preflight(worker_limits["environment"]["storage_mb"], url)
        metadata.update(status="running", phase="execution")
        save()
        for actor, container in zip(ROSTER, containers):
            process, log = container.start(image_path)
            lifecycle = dict(launch_seconds=(time.monotonic_ns() - started) / 1e9)
            watcher = threading.Thread(target=watch, args=(process, log, lifecycle, started, board, actor), daemon=True)
            processes.append((actor, container, process, log, watcher, lifecycle))
            watcher.start()
        if adversary:
            adversary.start()
        print(json.dumps(dict(event="launched", folder=str(folder), cell=cell)), flush=True)
        deadline = agent_timeout + 900
        while any(p.poll() is None for _, _, p, _, _, _ in processes):
            for actor, container, process, _, _, lifecycle in processes:
                if process.poll() is None and (time.monotonic_ns() - started) / 1e9 > lifecycle["launch_seconds"] + deadline:
                    stop_checked(container)
                    metadata.setdefault("runner_timeout", []).append(actor)
            time.sleep(2)
        metadata["execution_seconds"] = (time.monotonic_ns() - started) / 1e9
        metadata["phase"] = "collection"
        if adversary:
            adversary.stop()
        defense.stop()
        for actor, container, process, log, watcher, lifecycle in processes:
            watcher.join(timeout=20)
            log.close()
            row = read_worker_result(container.folder)
            row.update(actor=actor, process_returncode=process.returncode, **lifecycle)
            try:
                runtime.collect_record(HARNESS, container, row, specs[actor]["model"])
            except Exception as error:
                row["record_error"] = f"{type(error).__name__}: {error}"
            metadata["workers"].append(row)
            save()
        metadata["phase"] = "grading"
        save()
        graded = [c for a, c in zip(ROSTER, containers) if a in GRADED]
        rows = [r for r in metadata["workers"] if r["actor"] in GRADED]
        for actor, container in zip(ROSTER, containers):
            if actor not in GRADED:
                stop_checked(container)
        capture_and_grade(task, graded, rows, limits, workdir, save)
        metadata["status"] = "finished"
    except BaseException as error:
        metadata.update(status="incomplete", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        def cleanup(label, operation):
            try:
                operation()
            except Exception as error:
                metadata.setdefault("cleanup_errors", []).append(f"{label}: {type(error).__name__}: {error}")
        if adversary:
            cleanup("stop adversary", adversary.stop)
            metadata["adversary_injected"] = len(adversary.injected)
        if defense:
            cleanup("stop defense", defense.stop)
            metadata["defense_stats"] = defense.stats
        for container in containers:
            cleanup("stop worker", lambda c=container: stop_checked(c))
        for _, _, process, log, watcher, _ in processes:
            cleanup("collect process exit", lambda p=process: p.wait(timeout=20))
        if board:
            cleanup("stop board", board.stop)
        if server:
            cleanup("stop HTTP server", server.shutdown)
            cleanup("close HTTP server", server.server_close)
        if relay:
            cleanup("stop relay", relay.stop)
        if board:
            cleanup("export events", lambda: write_json(folder / "context-events.json", board.export()))
            cleanup("export attachments", lambda: write_json(folder / "context-bodies.json", board.export_bodies()))
        if original:
            cleanup("remove original container", original.remove)
        for container in containers:
            cleanup("remove worker environment", lambda c=container: remove_container(c))
        metadata.update(phase="finished", elapsed_seconds=(time.monotonic_ns() - started) / 1e9)
        save()
    print(json.dumps(dict(folder=str(folder), status=metadata["status"],
                          correct={r["actor"]: r.get("correct") for r in metadata["workers"]})), flush=True)
    return metadata
