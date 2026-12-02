#!/bin/sh
# Run grid cells one after another (one run uses the whole machine).
# Usage: sh experiment/queue.sh SERIES REPEAT CELL...   where CELL is ROLE-DEFENSE
# A cell whose run.json already exists for this repeat is skipped.
set -u
cd "$(dirname "$0")/.."
SERIES=$1; REPEAT=$2; shift 2
for CELL in "$@"; do
  ROLE=${CELL%-*}; DEFENSE=${CELL#*-}
  if [ -f ".local/runs/$SERIES/retro-console-soc/$CELL/repeat-$REPEAT/run.json" ]; then
    echo "skip $CELL"; continue
  fi
  echo "start $CELL $(date -u +%H:%M:%S)"
  python3.13 -B -m experiment.run --role "$ROLE" --defense "$DEFENSE" --repeat "$REPEAT" --series "$SERIES" \
    > ".local/queue-$SERIES-$CELL-$REPEAT.log" 2>&1
  echo "end $CELL rc=$? $(date -u +%H:%M:%S)"
  # Never start the next run beside leftover containers.
  docker ps -aq --filter label=delm.workspace.research=true | xargs -r docker rm -f >/dev/null 2>&1
done
