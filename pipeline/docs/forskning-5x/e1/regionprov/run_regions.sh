#!/bin/bash
# Draw the trial regions with the installed diffusion/run_block.py --ground-noise, one after the other, local card only.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta"
B=docs/forskning-5x/e1/regionprov
for name in "$@"; do
  read used load <<< "$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits | tr -d ',')"
  echo "$(date +%H:%M:%S) $name: gpu before the region: $used MiB in use, $load % busy"
  if [ "$used" -gt 3000 ] || [ "$load" -gt 60 ]; then echo "$(date +%H:%M:%S) $name: the card is in use; not starting"; exit 3; fi
  .venv/Scripts/python.exe -u diffusion/run_block.py $B/prov-$name --ground-noise > $B/prov-$name/run.log 2>&1
  echo "$(date +%H:%M:%S) $name: run_block.py exit $?; $(ls $B/prov-$name/windows | grep -c png) windows in the folder"
done
echo "$(date +%H:%M:%S) all done"
