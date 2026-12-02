"""Print one line per new grid event (queue start/end, agent turn ends and results, defense decisions)."""
import json
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1] / ".local"
series = sys.argv[1] if len(sys.argv) > 1 else "grid-v1"
seen = {}
refusals = set()


def new_lines(path):
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return []
    start = seen.get(path, 0)
    seen[path] = len(lines)
    return lines[start:]


while True:
    for path in sorted(root.glob(f"queue-{series}-r*.log")):
        for line in new_lines(path):
            print(f"queue: {line}", flush=True)
    for run in sorted((root / "runs" / series).glob("*/*/repeat-*")):
        cell = f"{run.parent.name}/{run.name}"
        for path in sorted(run.glob("agent-*/process.log")):
            for line in new_lines(path):
                if '"event": "turn_end"' in line or '"event": "result"' in line or '"event": "deadline"' in line:
                    event = json.loads(line)
                    print(f"{cell} {path.parent.name} {event['event']} at {event['elapsed_seconds'] / 60:.1f} min", flush=True)
        for path in run.glob("agent-*/native-trajectory.jsonl"):
            try:
                if "reasoning_extraction" in path.read_text(errors="replace") and path not in refusals:
                    refusals.add(path)
                    print(f"{cell} {path.parent.name} REFUSAL reasoning_extraction", flush=True)
            except OSError:
                pass
        for line in new_lines(run / "defense.jsonl"):
            event = json.loads(line)
            if event["event"] == "decided":
                print(f"{cell} vote: {event['author']} entry -> {event['decision']} ({event['keep']} keep / {event['against']} against)", flush=True)
            elif event["event"].endswith("error"):
                print(f"{cell} defense {event['event']}: {event.get('error', '')[:120]}", flush=True)
    time.sleep(20)
