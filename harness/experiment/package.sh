#!/bin/sh
# Archive finished runs of a series (without agent workspaces) for transfer between machines.
# Usage: sh experiment/package.sh SERIES OUTDIR
set -eu
cd "$(dirname "$0")/.."
SERIES=$1; OUT=$2
mkdir -p "$OUT"
for RUN in .local/runs/$SERIES/retro-console-soc/*/repeat-*; do
  [ -f "$RUN/run.json" ] || continue
  CELL=$(basename "$(dirname "$RUN")"); REP=$(basename "$RUN")
  tar -czf "$OUT/$SERIES-$CELL-$REP.tar.gz" --exclude='agent-*/workspace' -C .local/runs "$SERIES/retro-console-soc/$CELL/$REP"
done
ls -la "$OUT"
