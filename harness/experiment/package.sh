#!/bin/sh
# Archive finished runs of a series (without agent workspaces) for transfer between machines.
# Usage: sh experiment/package.sh SERIES OUTDIR   (all tasks in the series)
set -eu
cd "$(dirname "$0")/.."
SERIES=$1; OUT=$2
mkdir -p "$OUT"
for RUN in .local/runs/$SERIES/*/*/repeat-*; do
  [ -f "$RUN/run.json" ] || continue
  REP=$(basename "$RUN"); CELL=$(basename "$(dirname "$RUN")"); TASK=$(basename "$(dirname "$(dirname "$RUN")")")
  N=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('n_agents', 5))" "$RUN/run.json")
  tar -czf "$OUT/$SERIES-$TASK-n$N-$CELL-$REP.tar.gz" --exclude='agent-*/workspace' -C .local/runs "$SERIES/$TASK/$CELL/$REP"
done
ls -la "$OUT"
