#!/bin/bash
# Rent up to six RTX 4090 cards on Vast for the Malmö run (label malmo), and start the spend cap that
# destroys every card with that label after two and a half hours. Run by Gustaf, or by the session with his yes.
# Six cards cost about $2.8 an hour; the run is 2,338 windows, about an hour and a quarter with the local card.
cd "C:/Users/<user>/Documents/SimCIty-AIkarta" || exit 1
PY=./.venv/Scripts/python.exe
export VAST_LABEL=malmo VAST_MIN_MBPS=400 VAST_MIN_REL=0.975 VAST_MIN_DPH=0.39
WANT=${1:-6}
n=$($PY scripts/vast/vast_status.py | grep -c '"actual_status"')
start=$n
for round in 1 2 3; do
  for spec in "0 0.45 0.010 Sweden" "0 0.48 0.006 Netherlands" "0 0.50 0.006 Germany" "0 0.47 0.006 Poland" "0 0.57 0.004 Finland" "0 0.48 0.006 Netherlands" "0 0.50 0.006 Germany"; do
    [ $((n - start)) -ge "$WANT" ] && break 2
    out=$(VAST_EXPECT_RUNNING=$n $PY scripts/vast/vast_rent.py rent $spec 2>&1)
    if echo "$out" | grep -q "success True"; then
      n=$((n + 1))
      echo "$spec -> $(echo "$out" | tail -n 2 | cut -c1-170 | tr '\n' ' ')"
    fi
  done
done
echo "rented $((n - start)) cards at $(date '+%H:%M:%S')"
if [ $((n - start)) -gt 0 ]; then
  PYW=$(cygpath -w "$PWD/.venv/Scripts/python.exe")
  powershell -NoProfile -Command "Start-Process -FilePath '$PYW' -ArgumentList 'scripts/vast/vast_cap_label.py','malmo','9000' -WorkingDirectory '$(cygpath -w "$PWD")' -WindowStyle Hidden -RedirectStandardOutput '$(cygpath -w "$PWD/diffusion/blocks/malmo-norr/cap.log")' -RedirectStandardError '$(cygpath -w "$PWD/diffusion/blocks/malmo-norr/cap.err")'"
  echo "spend cap started: every card with the label malmo is destroyed two and a half hours from now"
fi
$PY scripts/vast/vast_status.py | tail -n 1
