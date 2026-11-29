#!/bin/bash
# Two replacement cards for the Malmö run (label malmo), on hosts other than the German one whose instances
# came up without a reachable ssh port. Part of the six cards Gustaf approved (at most $8 for the run).
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
PY=./.venv/Scripts/python.exe
export VAST_LABEL=malmo VAST_MIN_MBPS=400 VAST_MIN_REL=0.975 VAST_MIN_DPH=0.39
n=$($PY scripts/vast/vast_status.py | grep -c '"actual_status"')
start=$n
WANT=${1:-2}
for round in 1 2 3; do
  for spec in "0 0.57 0.004 Finland" "0 0.45 0.010 Sweden" "0 0.48 0.006 Netherlands" "0 0.47 0.006 Poland" "0 0.50 0.006 Denmark" "0 0.50 0.006 Norway"; do
    case " $SKIP " in *" ${spec##* } "*) continue ;; esac  # SKIP="Finland Germany": countries whose host has just failed
    [ $((n - start)) -ge "$WANT" ] && break 2
    out=$(VAST_EXPECT_RUNNING=$n $PY scripts/vast/vast_rent.py rent $spec 2>&1)
    if echo "$out" | grep -q "success True"; then
      n=$((n + 1))
      echo "$spec -> $(echo "$out" | tail -n 2 | cut -c1-170 | tr '\n' ' ')"
    fi
  done
done
echo "rented $((n - start)) replacement cards at $(date '+%H:%M:%S')"
