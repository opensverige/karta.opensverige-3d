#!/bin/bash
# Render row -7 a quarter shot lower, into a folder of its own (four processes).
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
export SIMCITY_GRID=goteborg-grid-north
for k in 0 1 2 3; do
  node --experimental-strip-types --experimental-detect-module renderer/render-shots.ts --list renderer/boundary/goteborg/goteborg-row-7-shift.json --part "$k/4" --out renderer/output/grid-goteborg-north-shift > "docs/goteborg/logs/shift-$k.log" 2>&1 &
done
wait
echo "shifted row rendered $(date '+%H:%M:%S'): $(ls renderer/output/grid-goteborg-north-shift/*.json | wc -l) shots"
