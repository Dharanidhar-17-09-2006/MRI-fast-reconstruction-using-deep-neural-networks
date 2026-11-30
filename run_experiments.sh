#!/usr/bin/env bash
# Trains the paper's 3 models and evaluates them like the paper's Tables 1 (knee) and 2 (knee -> brain).
#   Fixed    = U-Net on k-space, trained with one fixed equispaced mask
#   Baseline = U-Net on k-space, trained with equispaced masks with varying offset (mask augmentation)
#   MA-RECON = same as Baseline + the mask as a 3rd input channel
# All trained at R=4 (8% centre). Loss: image-domain L1 (the paper's k-space L1 collapses to zero-filled
# in our budget; see marecon/train.py). Safe to re-run: training resumes, finished runs are skipped.
# Usage (Git Bash, from the SP folder):  bash run_experiments.sh [data_root] [python]
set -eo pipefail
cd "$(dirname "$0")"
DATA=${1:-data_compact}
PY=${2:-.venv/Scripts/python}
EPOCHS=10
COMMON="--data_root $DATA --loss l1_image --epochs $EPOCHS --lr 1e-3 --lr_step 8 --batch_size 4 --amp --val_volumes 40"

train() {  # name, model, train mask
  if [ -f "runs/$1/history.csv" ] && [ "$(($(wc -l < "runs/$1/history.csv") - 1))" -ge "$EPOCHS" ]; then
    echo "== $1 already trained"; return; fi
  echo "== training $1 ($(date '+%H:%M'))"
  $PY -m marecon.train --out "runs/$1" --model "$2" --train_mask "$3" $COMMON 2>&1 | grep --line-buffered -v -i warning
}
train fixed    resnet      fixed_equispaced
train baseline resnet      offset_equispaced
train marecon  mask_resnet offset_equispaced

echo "== evaluating ($(date '+%H:%M'))"
for run in fixed baseline marecon; do
  rm -f "runs/$run/results.csv"
  for R in 4 8; do
    CF=$([ "$R" = 4 ] && echo 0.08 || echo 0.04)          # paper: 8% centre at R=4, 4% at R=8
    $PY -m marecon.evaluate --data_root "$DATA" --ckpt "runs/$run/best.pt" --set knee_test --mask random --accel $R --center_fraction $CF 2>&1 | grep --line-buffered -E "PSNR|on knee"
    $PY -m marecon.evaluate --data_root "$DATA" --ckpt "runs/$run/best.pt" --set knee_test --mask offset_equispaced --accel $R --center_fraction $CF 2>&1 | grep --line-buffered -E "PSNR|on knee"
    $PY -m marecon.evaluate --data_root "$DATA" --ckpt "runs/$run/best.pt" --set brain --mask offset_equispaced --accel $R --center_fraction $CF 2>&1 | grep --line-buffered -E "PSNR|on brain"
    $PY -m marecon.evaluate --data_root "$DATA" --ckpt "runs/$run/best.pt" --set brain --mask random --accel $R --center_fraction $CF 2>&1 | grep --line-buffered -E "PSNR|on brain"
  done
done
echo "== ALL DONE ($(date '+%H:%M')). Results: runs/*/results.csv"
