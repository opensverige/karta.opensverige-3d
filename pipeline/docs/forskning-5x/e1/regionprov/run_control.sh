#!/bin/bash
# After the two regions: 16 windows of the first direction's region with run_block.py as it stands and the option OFF,
# so the map's way of starting (the same noise in every window) is seen with today's decode and KV cache.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta"
B=docs/forskning-5x/e1/regionprov
until grep -q "all done\|not starting" $B/run_regions.log; do sleep 20; done
read used load <<< "$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits | tr -d ',')"
echo "$(date +%H:%M:%S) control: gpu before: $used MiB in use, $load % busy"
if [ "$used" -gt 3000 ] || [ "$load" -gt 60 ]; then echo "$(date +%H:%M:%S) control: the card is in use; not starting"; exit 3; fi
.venv/Scripts/python.exe -u diffusion/run_block.py $B/prov-forsta-kontroll > $B/prov-forsta-kontroll/run.log 2>&1
echo "$(date +%H:%M:%S) control: run_block.py exit $?; $(ls $B/prov-forsta-kontroll/windows | grep -c png) windows; control done"
