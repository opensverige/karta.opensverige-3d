#!/bin/bash
# When the dispatcher has ended with no window left: destroy the rented cards of this run (label malmo),
# then blend the map with the water mask of the last mask run. Log: docs/malmo/logs/finish.log
# If windows are left the cards stay and nothing is blended: that needs a look.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
PY=./.venv/Scripts/python.exe
until grep -q "dispatch end" diffusion/blocks/malmo-norr/dispatch.log; do sleep 20; done
line=$(grep "dispatch end" diffusion/blocks/malmo-norr/dispatch.log | tail -n 1)
echo "$(date '+%H:%M:%S') $line"
if echo "$line" | grep -q "dispatch end: 0 windows left"; then
  $PY scripts/vast/vast_cap_label.py malmo 0
  sleep 5
  $PY scripts/vast/vast_status.py | tail -n 3 | cut -c1-200
  echo "$(date '+%H:%M:%S') blend starts"
  $PY diffusion/blend_map.py malmo-norr renderer/boundary/malmo/malmo-shots-north.json tiles/malmo-norr.dzi --reuse-mask --workers 7 > docs/malmo/logs/blend.log 2>&1
  echo "$(date '+%H:%M:%S') blend ended with exit code $?"
  tail -n 4 docs/malmo/logs/blend.log | cut -c1-400
else
  echo "windows are left: the cards stay, nothing is blended"
fi
date '+%H:%M:%S' > docs/malmo/logs/finish.done
