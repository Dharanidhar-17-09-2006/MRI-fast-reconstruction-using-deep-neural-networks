#!/usr/bin/env bash
# Q4: two test-time fixes for the brain failure found in Q3 (no retraining; uses runs/*/best.pt).
#   dc        = data consistency: keep the measured k-space lines, the network only fills the missing ones
#               (the authors' code has this step commented out: marecon/pd_recon_models.py:178)
#   norm scan = scale each scan so its k-space centre has the typical knee-training level before the
#               network, undo it after (brain k-space is 2-3x weaker than knee)
# Evaluates every model x test condition of run_experiments.sh with: dc, norm scan, norm scan + dc.
# Results: runs/<model>/results_q4.csv. Brain first, because that is where the failure is.
# Usage (Git Bash, from the SP folder):  bash run_q4.sh [data_root] [python]
set -eo pipefail
cd "$(dirname "$0")"
DATA=${1:-data_compact}
PY=${2:-.venv/Scripts/python}
for run in fixed baseline marecon; do rm -f "runs/$run/results_q4.csv"; done

for set in brain knee_test; do
  for R in 4 8; do
    CF=$([ "$R" = 4 ] && echo 0.08 || echo 0.04)
    for mask in offset_equispaced random; do
      for run in fixed baseline marecon; do
        for variant in "--dc" "--norm scan" "--norm scan --dc"; do
          $PY -m marecon.evaluate --data_root "$DATA" --ckpt "runs/$run/best.pt" --set $set --mask $mask \
            --accel $R --center_fraction $CF --amp --results_name results_q4.csv $variant 2>&1 \
            | grep --line-buffered -E "^model:| on (brain|knee)"
        done
      done
    done
  done
done
echo "== Q4 DONE ($(date '+%H:%M')). Results: runs/*/results_q4.csv"
