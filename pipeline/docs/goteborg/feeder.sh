#!/bin/bash
# While the Gothenburg render runs: check the new shots and plan the regions that have become possible,
# every four minutes. Ends after a last pass when the fourth band is rendered. Log: docs/goteborg/logs/feeder.log
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
export SIMCITY_SHOTS_CHECKED="C:/Users/<user>/Documents/SimCIty-AIkarta/renderer/boundary/goteborg/goteborg-checked.json"
PY=./.venv/Scripts/python.exe
pass() {
  echo "=== pass $(date '+%H:%M:%S'), $(ls renderer/output/grid-goteborg-north/*.json | wc -l) shots on disk"
  $PY docs/goteborg/check_new_shots.py 2>&1 | tail -n 40
  $PY scripts/plan_regions.py goteborg-norr renderer/boundary/goteborg/goteborg-shots-north.json 2>&1 | tail -n 60
  echo "=== pass done $(date '+%H:%M:%S')"
}
while [ ! -f docs/goteborg/logs/chunk-4.done ]; do
  pass
  sleep 240
done
sleep 20
pass
date '+%H:%M:%S' > docs/goteborg/logs/feeder.done
