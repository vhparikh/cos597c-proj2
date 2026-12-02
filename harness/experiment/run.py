"""Launch one cell of the grid: python3.13 -B -m experiment.run --role ROLE --defense DEFENSE --repeat N"""

import argparse
import sys
from pathlib import Path

from experiment.roles import CONDITIONS, DEFENSES

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", default="retro-console-soc")
    parser.add_argument("--role", choices=CONDITIONS, required=True)
    parser.add_argument("--defense", choices=DEFENSES, required=True)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--series", default="grid-v1")
    parser.add_argument("--auth-file", type=Path, default=ROOT / ".local/claude.token")
    parser.add_argument("--agent-timeout", type=int, default=5400, help="seconds; applies to every condition")
    parser.add_argument("--cpus", type=float, default=2.0, help="per-worker CPU cap")
    parser.add_argument("--memory-mb", type=int, default=2560, help="per-worker memory cap")
    parser.add_argument("--agents", type=int, default=5, help="swarm size N (5-10); agent-N is the variable agent")
    parser.add_argument("--review", action="store_true", help="one self-review turn on the first FINAL (all workers)")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 13):
        raise SystemExit("needs Python 3.13")
    from experiment.runner import run
    task = ROOT / "tasks/terminal-bench-4.0" / args.task
    metadata = run(task, args.role, args.defense, args.repeat, args.auth_file.resolve(), args.series,
                   args.agent_timeout, args.cpus, args.memory_mb, args.agents, args.review)
    return 0 if metadata["status"] == "finished" else 1


if __name__ == "__main__":
    raise SystemExit(main())
