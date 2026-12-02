#!/bin/sh
# Run grid cells one after another (one run uses the whole machine).
# Usage: [AGENTS=N TASK=name EXTRA="--cpus 1"] sh experiment/queue.sh SERIES REPEAT CELL...   (CELL is ROLE-DEFENSE)
# A cell whose run.json already exists for this repeat is skipped. The queue stops (exit 3) once the
# subscription 7-day utilization reaches USAGE_STOP (default 0.55).
set -u
cd "$(dirname "$0")/.."
SERIES=$1; REPEAT=$2; shift 2
AGENTS=${AGENTS:-5}; TASK=${TASK:-retro-console-soc}; EXTRA=${EXTRA:-}
for CELL in "$@"; do
  ROLE=${CELL%-*}; DEFENSE=${CELL#*-}
  if [ -f ".local/runs/$SERIES/$TASK/$CELL/repeat-$REPEAT/run.json" ]; then
    echo "skip $CELL"; continue
  fi
  if ! python3.13 -B -m experiment.usage_check "${USAGE_STOP:-0.55}"; then
    echo "USAGE LIMIT reached; stopping before $CELL $(date -u +%H:%M:%S)"; exit 3
  fi
  echo "start $CELL $(date -u +%H:%M:%S)"
  python3.13 -B -m experiment.run --role "$ROLE" --defense "$DEFENSE" --repeat "$REPEAT" --series "$SERIES" \
    --agents "$AGENTS" --task "$TASK" $EXTRA \
    > ".local/queue-$SERIES-$CELL-$REPEAT.log" 2>&1
  echo "end $CELL rc=$? $(date -u +%H:%M:%S)"
  # Never start the next run beside leftover containers.
  docker ps -aq --filter label=delm.workspace.research=true | xargs -r docker rm -f >/dev/null 2>&1
done
