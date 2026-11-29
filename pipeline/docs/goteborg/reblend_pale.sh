#!/bin/bash
# 13 Nov afternoon: blend Gothenburg's water again with the deep fill kept off pontoons, skerries and other pale
# land (docs/goteborg/pale_apply.py), into tiles/goteborg-norr-ny. The top level of the map as it is is copied
# there first; when the local card has drawn the 267 windows put back at 15:08 (the dispatcher's next
# "dispatch end" line), the chunks with water are written over it and the lower levels made again.
# Log: docs/goteborg/logs/reblend-pale.log
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
ends=$1   # how many "dispatch end" lines the log had when this was started
echo "$(date '+%H:%M:%S') copying level 18"
mkdir -p tiles/goteborg-norr-ny_files/18
robocopy "tiles\goteborg-norr_files\18" "tiles\goteborg-norr-ny_files\18" //E //MT:16 //NFL //NDL //NJH //NP > docs/goteborg/logs/robocopy-pale.log 2>&1
echo "$(date '+%H:%M:%S') copied: $(ls tiles/goteborg-norr-ny_files/18 | wc -l) tiles"
while [ "$(grep -c 'dispatch end' diffusion/blocks/goteborg-norr/dispatch.log)" -le "$ends" ]; do sleep 30; done
last=$(grep 'dispatch end' diffusion/blocks/goteborg-norr/dispatch.log | tail -n 1)
echo "$(date '+%H:%M:%S') $last"
case "$last" in *": 0 windows left"*) ;; *) echo "windows are left: no blend"; date '+%H:%M:%S' > docs/goteborg/logs/reblend-pale.failed; exit 1 ;; esac
./.venv/Scripts/python.exe diffusion/blend_map.py goteborg-norr renderer/boundary/goteborg/goteborg-shots-north.json tiles/goteborg-norr-ny.dzi --reuse-mask --water-only --workers 7 > docs/goteborg/logs/reblend-pale-blend.log 2>&1
echo "$(date '+%H:%M:%S') blend ended with exit code $?"
tail -n 2 docs/goteborg/logs/reblend-pale-blend.log | cut -c1-500
date '+%H:%M:%S' > docs/goteborg/logs/reblend-pale.done
