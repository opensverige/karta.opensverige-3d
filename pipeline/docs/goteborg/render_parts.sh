#!/bin/bash
# Render a Gothenburg shot list with several processes at once.
# usage: bash docs/goteborg/render_parts.sh <list json> <processes> <log name> [--force]
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
LIST="$1"; N="$2"; NAME="$3"; FORCE="$4"
export SIMCITY_GRID=goteborg-grid-north
for k in $(seq 0 $((N - 1))); do
  node --experimental-strip-types --experimental-detect-module renderer/render-shots.ts --list "$LIST" --part "$k/$N" --out renderer/output/grid-goteborg-north $FORCE > "docs/goteborg/logs/$NAME-$k.log" 2>&1 &
done
wait
echo "render $NAME done $(date '+%H:%M:%S'): $(ls renderer/output/grid-goteborg-north/*.json | wc -l) shots on disk"
