"""The loss comparison on slide 12, read from the short training runs in runs_smoke/.

Each run trained MA-RECON (mask_resnet) on the 275 knee training scans for 1 or 2 epochs and was
validated on 20 knee validation scans. Validation PSNR and the zero-filled PSNR of the same scans are
taken from the run's history.csv (last epoch); the settings from its config.json.

Run from the project root (needs only runs_smoke/*/config.json and history.csv):
    python -m analysis.loss_smoke_table
Writes analysis/out/loss_smoke_table.txt.
"""
import csv
import json
import os

RUNS = [("learn_check", "k-space L1 (paper)"), ("lr01_bs4", "k-space L1"), ("lr01_bs1", "k-space L1"),
        ("mse", "k-space MSE"), ("l1img", "image L1 (used)")]


def main():
    lines = [f"{'run':<12}{'loss':<20}{'lr':>7}{'batch':>6}{'epochs':>7}{'val scans':>10}{'PSNR':>8}{'ZF':>8}"
             f"{'gain':>8}{'SSIM':>8}{'ZF SSIM':>8}"]
    for run, label in RUNS:
        with open(os.path.join("runs_smoke", run, "config.json")) as f:
            cfg = json.load(f)
        with open(os.path.join("runs_smoke", run, "history.csv"), newline="") as f:
            last = list(csv.DictReader(f))[-1]
        arg = cfg["args"]
        psnr, zf = float(last["val_psnr"]), float(last["zf_psnr"])
        lines.append(f"{run:<12}{label:<20}{arg['lr']:>7g}{arg['batch_size']:>6}{int(last['epoch']):>7}"
                     f"{len(cfg['val']):>10}{psnr:>8.2f}{zf:>8.2f}{psnr - zf:>+8.2f}{float(last['val_ssim']):>8.3f}"
                     f"{float(last['zf_ssim']):>8.3f}")
    os.makedirs(os.path.join("analysis", "out"), exist_ok=True)
    with open(os.path.join("analysis", "out", "loss_smoke_table.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
