#!/bin/bash
# Ends when something needs a look: the render is finished, a card is in trouble (more trouble lines in
# the dispatcher's log than the number given), shots are held back by the check and not approved, the
# dispatcher has ended, or the given number of minutes has passed.
# usage: bash docs/goteborg/wait_event.sh <trouble lines seen so far> <minutes>
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
SEEN="$1"; MINUTES="$2"; START=$SECONDS
HAD_RENDER=$([ -f docs/goteborg/logs/chunk-4.done ] && echo 1 || echo 0)
while true; do
  sleep 30
  n=$(grep -c "dropped\|stopping that job\|came back with\|could not fetch" diffusion/blocks/goteborg-norr/dispatch.log)
  if [ "$n" -gt "$SEEN" ]; then echo "card trouble ($n lines):"; grep "dropped\|stopping that job\|came back with\|could not fetch" diffusion/blocks/goteborg-norr/dispatch.log | tail -4; break; fi
  h=$(./.venv/Scripts/python.exe -c "
import json
c={tuple(s) for s in json.load(open('renderer/boundary/goteborg/goteborg-checked.json'))['shots']}
print(len([s for s in json.load(open('renderer/boundary/goteborg/goteborg-rerender.json'))['shots'] if tuple(s) not in c]))" 2>/dev/null)
  if [ "${h:-0}" -gt 0 ]; then echo "shots held back and not approved: $h"; break; fi
  if [ "$HAD_RENDER" = "0" ] && [ -f docs/goteborg/logs/chunk-4.done ]; then echo "the render is finished"; break; fi
  if grep -q "dispatch end" diffusion/blocks/goteborg-norr/dispatch.log; then echo "the dispatcher has ended"; break; fi
  if [ $((SECONDS - START)) -gt $((MINUTES * 60)) ]; then echo "$MINUTES minutes passed"; break; fi
done
echo "woke $(date '+%H:%M:%S'): shots $(ls renderer/output/grid-goteborg-north/*.json | wc -l), bands done $(ls docs/goteborg/logs/ | grep -c 'chunk-.*done')"
./.venv/Scripts/python.exe -c "
import json,glob,os
s=json.load(open('diffusion/blocks/goteborg-norr/dispatch-status.json'))
print('queue',s['queue'],'windows left',s['windowsLeft'])
for k,v in s['cards'].items(): print(' ',k,v.get('state'),v.get('region'),v.get('done'),v.get('of'))
draw=water=done=0
for b in glob.glob('diffusion/blocks/goteborg-norr/region-*/block.json'):
    j=json.load(open(b)); draw+=len(j['windows']); water+=len(j['waterWindows']); done+=len(glob.glob(os.path.join(os.path.dirname(b),'windows','w_*.png')))
print('planned: to draw',draw,'water windows',water,'fetched',done)"
