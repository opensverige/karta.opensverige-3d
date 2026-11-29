#!/bin/bash
# Blend the chunks with water again, with the water rules of 09:25 on 13 Nov, into tiles/goteborg-norr-ny:
# the top level of the map as it is is copied there first, then the chunks with water are written over it
# and the lower levels made again. Log: docs/goteborg/logs/reblend.log
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
echo "$(date '+%H:%M:%S') copying level 18"
mkdir -p tiles/goteborg-norr-ny_files/18
robocopy "tiles\goteborg-norr_files\18" "tiles\goteborg-norr-ny_files\18" //E //MT:32 //NFL //NDL //NJH //NP > docs/goteborg/logs/robocopy.log 2>&1
echo "$(date '+%H:%M:%S') copied: $(ls tiles/goteborg-norr-ny_files/18 | wc -l) tiles"
./.venv/Scripts/python.exe diffusion/blend_map.py goteborg-norr renderer/boundary/goteborg/goteborg-shots-north.json tiles/goteborg-norr-ny.dzi --reuse-mask --water-only --workers 7 > docs/goteborg/logs/reblend-blend.log 2>&1
echo "$(date '+%H:%M:%S') blend ended with exit code $?"
tail -n 3 docs/goteborg/logs/reblend-blend.log | cut -c1-500
date '+%H:%M:%S' > docs/goteborg/logs/reblend.done
