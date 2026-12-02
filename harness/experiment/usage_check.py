"""Exit 1 if the latest subscription 7-day utilization seen by any run's relay is at or above a limit.

python3 -m experiment.usage_check 0.55   (used by queue.sh before each run)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def latest():
    ledgers = sorted((ROOT / ".local/runs").glob("*/*/*/repeat-*/ledger.jsonl"), key=lambda p: p.stat().st_mtime)
    for path in reversed(ledgers[-5:]):
        for line in reversed(path.read_text().splitlines()):
            value = (json.loads(line).get("ratelimit") or {}).get("anthropic-ratelimit-unified-7d-utilization")
            if value is not None:
                return float(value)
    return None


if __name__ == "__main__":
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else 0.55
    value = latest()
    print(f"7d utilization {value} (stop at {limit})")
    sys.exit(1 if value is not None and value >= limit else 0)
