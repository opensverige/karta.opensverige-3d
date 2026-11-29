#!/bin/bash
# Draw the same two windows with the draw scripts as they were and as they are to be, option off and on.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta"
T=docs/forskning-5x/e1/regionprov/optiontest
B=docs/forskning-5x/e1/regionprov
PY=.venv/Scripts/python.exe
echo "gpu before: $(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader)"
$PY -u $B/before/run_block.py $T/block-before > $T/block-before.log 2>&1; echo "block before: exit $?"
$PY -u $B/build/run_block.py $T/block-off > $T/block-off.log 2>&1; echo "block off: exit $?"
$PY -u $B/build/run_block.py $T/block-on --ground-noise > $T/block-on.log 2>&1; echo "block on: exit $?"
SIMCITY_GROUND_NOISE=1 $PY -u $B/build/run_block.py $T/block-env 0/1 > $T/block-env.log 2>&1; echo "block env: exit $?"
$PY -u $B/before/run_fix.py $T/fix-before > $T/fix-before.log 2>&1; echo "fix before: exit $?"
$PY -u $B/build/run_fix.py $T/fix-off > $T/fix-off.log 2>&1; echo "fix off: exit $?"
$PY -u $B/build/run_fix.py $T/fix-on --ground-noise > $T/fix-on.log 2>&1; echo "fix on: exit $?"
echo "all done"
