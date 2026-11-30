#!/usr/bin/env bash
# Q4 part 2: retrain Baseline and MA-RECON with both fixes built in (per-scan intensity normalisation +
# data consistency inside the model), same settings as run_experiments.sh otherwise, then evaluate them
# like Q3 (with the same fixes at test time). Results: runs/{baseline_nd,marecon_nd}/results.csv
# Safe to re-run: training resumes, finished runs are skipped.
# Usage (Git Bash, from the SP folder):  bash run_q4_train.sh [data_root] [python]
set -eo pipefail
cd "$(dirname "$0")"
DATA=${1:-data_compact}
PY=${2:-.venv/Scripts/python}
EPOCHS=10
FIX="--norm scan --dc"
COMMON="--data_root $DATA --loss l1_image --epochs $EPOCHS --lr 1e-3 --lr_step 8 --batch_size 4 --amp --val_volumes 40 $FIX"

train() {  # name, model, train mask
  if [ -f "runs/$1/history.csv" ] && [ "$(($(wc -l < "runs/$1/history.csv") - 1))" -ge "$EPOCHS" ]; then
    echo "== $1 already trained"; return; fi
  echo "== training $1 ($(date '+%H:%M'))"
  $PY -m marecon.train --out "runs/$1" --model "$2" --train_mask "$3" $COMMON 2>&1 | grep --line-buffered -v -i warning
}
train baseline_nd resnet      offset_equispaced
train marecon_nd  mask_resnet offset_equispaced

echo "== evaluating ($(date '+%H:%M'))"
for run in baseline_nd marecon_nd; do
  rm -f "runs/$run/results.csv"
  for set in brain knee_test; do
    for R in 4 8; do
      CF=$([ "$R" = 4 ] && echo 0.08 || echo 0.04)
      for mask in offset_equispaced random; do
        $PY -m marecon.evaluate --data_root "$DATA" --ckpt "runs/$run/best.pt" --set $set --mask $mask \
          --accel $R --center_fraction $CF --amp --results_name results.csv $FIX 2>&1 \
          | grep --line-buffered -E "^model:| on (brain|knee)"
      done
    done
  done
done
echo "== ALL DONE ($(date '+%H:%M')). Results: runs/{baseline_nd,marecon_nd}/results.csv"
