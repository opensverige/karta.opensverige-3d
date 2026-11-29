#!/bin/bash
# Band 1 of the Gothenburg render was started before this script: wait for its processes to end,
# then render bands 2 to 4. Started detached, so it does not hang on the session that started it.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
count() { powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | Where-Object { \$_.CommandLine -like '*render-shots*' } | Measure-Object).Count" | tr -d '\r '; }
while [ "$(count)" != "0" ]; do sleep 15; done
date '+%H:%M:%S' > docs/goteborg/logs/chunk-1.done
echo "band 1 done $(date '+%H:%M:%S')"
for k in 2 3 4; do
  bash docs/goteborg/render_parts.sh "renderer/boundary/goteborg/goteborg-chunk-$k.json" 8 "chunk$k"
  date '+%H:%M:%S' > "docs/goteborg/logs/chunk-$k.done"
done
echo "all bands rendered $(date '+%H:%M:%S')"
