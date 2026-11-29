#!/bin/bash
# Render the whole Gothenburg shot list in four bands of rows, top first, eight processes at once.
# A marker docs/goteborg/logs/chunk-<k>.done is written after each band.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
for k in 1 2 3 4; do
  bash docs/goteborg/render_parts.sh "renderer/boundary/goteborg/goteborg-chunk-$k.json" 8 "chunk$k"
  date '+%H:%M:%S' > "docs/goteborg/logs/chunk-$k.done"
done
echo "all bands rendered $(date '+%H:%M:%S')"
