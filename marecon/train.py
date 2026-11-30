"""Train the paper's k-space U-Nets (baseline or MA-RECON) on the compact fastMRI data.

Run from the SP folder, e.g.
  python -m marecon.train --data_root data_compact --out runs/fixed    --model resnet      --train_mask fixed_equispaced
  python -m marecon.train --data_root data_compact --out runs/baseline --model resnet      --train_mask offset_equispaced
  python -m marecon.train --data_root data_compact --out runs/marecon  --model mask_resnet --train_mask offset_equispaced
Re-running the same command resumes from <out>/last.pt.
Training setup follows PD_Recon's ResUnetKspaceModule: L1 loss on log-k-space, RMSprop, StepLR.
Differences: best.pt is chosen by validation PSNR (the paper used validation loss), and --loss offers
mse / l1_image, because with the paper's L1 the network collapses to copying its input in our budget.
Our additions (Q4): --norm (intensity normalisation) and --dc (data consistency), see metrics.reconstruct.
"""
import argparse
import csv
import json
import os
import time

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader

from .data import LOG_SCALE, MASK_TYPES, SliceDataset, knee_val_test_split, list_files, norm_setup, to_image
from .metrics import evaluate, reconstruct
from .pd_recon_models import KspaceMaskResUnet, KspaceResUnet

MODELS = {"resnet": (KspaceResUnet, 2), "mask_resnet": (KspaceMaskResUnet, 3)}


def build_model(name, chans=32, pools=4, drop=0.0):
    cls, in_chans = MODELS[name]
    return cls(in_chans=in_chans, out_chans=2, chans=chans, num_pool_layers=pools, drop_prob=drop)


def compute_loss(out, target, kind):
    """l1 = the paper's loss (L1 on log-k-space). mse = squared error on log-k-space, which (since
    log(1+k)*1e5 ~ k*1e5 for |k| << 1) equals image-domain MSE by Parseval, i.e. it optimises PSNR.
    l1_image = L1 between magnitude images (the usual fastMRI image loss), scaled to k-space units."""
    if kind == "l1":
        return F.l1_loss(out, target)
    if kind == "mse":
        return F.mse_loss(out, target)
    if kind == "l1_image":
        return F.l1_loss(to_image(out), to_image(target)) * LOG_SCALE
    raise ValueError(kind)


def get_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data_root", required=True, help="folder with knee_train/, knee_val/, brain/")
    p.add_argument("--out", required=True, help="run folder for checkpoints and logs")
    p.add_argument("--model", choices=list(MODELS), default="mask_resnet",
                   help="resnet = U-Net baseline, mask_resnet = MA-RECON (mask as 3rd input channel)")
    p.add_argument("--train_mask", choices=MASK_TYPES, default="offset_equispaced")
    p.add_argument("--val_mask", choices=MASK_TYPES, default=None, help="default: same as --train_mask")
    p.add_argument("--mask_seed", choices=("index", "epoch"), default="index",
                   help="index = each slice keeps one mask (as PD_Recon); epoch = new mask every epoch")
    p.add_argument("--accel", type=float, default=4)
    p.add_argument("--center_fraction", type=float, default=0.08)
    p.add_argument("--loss", choices=("l1", "mse", "l1_image"), default="l1",
                   help="l1 = paper (L1 on log-k-space); mse / l1_image: see compute_loss")
    p.add_argument("--norm", choices=("none", "slice", "scan"), default="none",
                   help="intensity normalisation inside the model: scale each slice/scan to the typical knee "
                        "k-space level before the network, undo it after (see metrics.reconstruct)")
    p.add_argument("--dc", action="store_true",
                   help="data consistency inside the model: keep the measured lines, the network fills the rest")
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--batch_size", type=int, default=1)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--lr_step", type=int, default=40)
    p.add_argument("--lr_gamma", type=float, default=0.1)
    p.add_argument("--weight_decay", type=float, default=0.0)
    p.add_argument("--chans", type=int, default=32)
    p.add_argument("--pools", type=int, default=4)
    p.add_argument("--train_volumes", type=int, default=0, help="random subset of N training scans (0 = all 275)")
    p.add_argument("--val_volumes", type=int, default=0, help="validate on the first N val scans (0 = all)")
    p.add_argument("--val_slices", type=int, default=5054, help="size of the val part of the knee val/test split")
    p.add_argument("--num_workers", type=int, default=0 if os.name == "nt" else 2,
                   help="data loader workers (default 0 on Windows, where each worker takes ~20 s to start)")
    p.add_argument("--amp", action="store_true", help="mixed precision: ~2x faster on the GPU")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max_hours", type=float, default=0, help="stop cleanly before this many hours (0 = no limit)")
    p.add_argument("--log_every", type=int, default=500)
    return p.parse_args(argv)


def main(argv=None):
    a = get_args(argv)
    os.makedirs(a.out, exist_ok=True)
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_files = list_files(os.path.join(a.data_root, "knee_train"))
    if a.train_volumes:
        pick = np.random.RandomState(a.seed).permutation(len(train_files))[:a.train_volumes]
        train_files = sorted(train_files[i] for i in pick)
    val_files, test_files = knee_val_test_split(os.path.join(a.data_root, "knee_val"), a.val_slices)
    if a.val_volumes:
        val_files = val_files[:a.val_volumes]
    with open(os.path.join(a.out, "config.json"), "w") as f:
        json.dump({"args": vars(a), "train": [os.path.basename(x) for x in train_files],
                   "val": [os.path.basename(x) for x in val_files],
                   "test": [os.path.basename(x) for x in test_files]}, f, indent=1)

    scale_ref, scan_rms = norm_setup(a.data_root, a.norm, train_files + val_files)
    if scale_ref:
        print(f"normalising per {a.norm} to centre RMS {scale_ref:.3e}", flush=True)
    train_ds = SliceDataset(train_files, a.train_mask, a.accel, a.center_fraction, a.mask_seed)
    val_ds = SliceDataset(val_files, a.val_mask or a.train_mask, a.accel, a.center_fraction, "index")
    pin = dev.type == "cuda"
    train_dl = DataLoader(train_ds, batch_size=a.batch_size, shuffle=True, num_workers=a.num_workers,
                          pin_memory=pin, drop_last=True)
    val_dl = DataLoader(val_ds, batch_size=1, shuffle=False, num_workers=a.num_workers, pin_memory=pin)
    print(f"device {dev} | train {len(train_files)} scans / {len(train_ds)} slices | "
          f"val {len(val_files)} scans / {len(val_ds)} slices | model {a.model} | train mask {a.train_mask}",
          flush=True)

    model = build_model(a.model, a.chans, a.pools).to(dev)
    opt = torch.optim.RMSprop(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    sched = torch.optim.lr_scheduler.StepLR(opt, a.lr_step, a.lr_gamma)
    scaler = torch.amp.GradScaler(dev.type, enabled=a.amp)
    start_epoch, best = 0, float("-inf")          # best = highest val PSNR so far
    last_path, best_path = os.path.join(a.out, "last.pt"), os.path.join(a.out, "best.pt")
    if os.path.exists(last_path):
        ck = torch.load(last_path, map_location=dev, weights_only=False)
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["opt"])
        sched.load_state_dict(ck["sched"])
        scaler.load_state_dict(ck["scaler"])
        start_epoch, best = ck["epoch"], ck["best"]
        print(f"resumed from {last_path} at epoch {start_epoch}", flush=True)

    hist_path = os.path.join(a.out, "history.csv")
    t_run, epoch_time = time.time(), 0.0
    for epoch in range(start_epoch, a.epochs):
        if a.max_hours and (time.time() - t_run + epoch_time) / 3600 > a.max_hours:
            print(f"stopping before epoch {epoch}: another epoch would pass --max_hours {a.max_hours}", flush=True)
            break
        t0 = time.time()
        train_ds.set_epoch(epoch)
        model.train()
        loss_sum, n = 0.0, 0
        for step, b in enumerate(train_dl, 1):
            image, mask, target = (b[k].to(dev, non_blocking=True) for k in ("image", "mask", "target"))
            out = reconstruct(model, image, mask, b["fname"], a.amp, scale_ref, scan_rms, a.dc)
            loss = compute_loss(out, target, a.loss)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            loss_sum += loss.item()
            n += 1
            if step % a.log_every == 0:
                rate = step / (time.time() - t0)
                print(f"  epoch {epoch + 1} step {step}/{len(train_dl)}  {a.loss} {loss_sum / n:.3f}  "
                      f"{rate:.1f} it/s  ~{(len(train_dl) - step) / rate / 60:.0f} min left in epoch", flush=True)
        sched.step()
        train_min = (time.time() - t0) / 60

        _, val = evaluate(model, val_dl, dev, a.amp, dc=a.dc, scale_ref=scale_ref, scan_rms=scan_rms)
        epoch_time = time.time() - t0
        row = {"epoch": epoch + 1, "train_l1": loss_sum / max(n, 1), "val_l1": val["l1"],
               "val_psnr": val["psnr"], "val_ssim": val["ssim"], "val_nmse": val["nmse"],
               "zf_psnr": val["zf_psnr"], "zf_ssim": val["zf_ssim"], "lr": opt.param_groups[0]["lr"],
               "train_min": round(train_min, 2), "epoch_min": round(epoch_time / 60, 2)}
        new = not os.path.exists(hist_path)
        with open(hist_path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)
        print(f"epoch {epoch + 1}/{a.epochs}: train {a.loss} {row['train_l1']:.3f} | val l1 {val['l1']:.3f} "
              f"PSNR {val['psnr']:.2f} SSIM {val['ssim']:.4f} (zero-filled {val['zf_psnr']:.2f} / "
              f"{val['zf_ssim']:.4f}) | {epoch_time / 60:.1f} min", flush=True)

        if val["psnr"] > best:
            best = val["psnr"]
            torch.save({"model": model.state_dict(), "args": vars(a), "epoch": epoch + 1, "val": val}, best_path)
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "scaler": scaler.state_dict(), "epoch": epoch + 1, "best": best, "args": vars(a)}, last_path)
    print("done", flush=True)


if __name__ == "__main__":
    main()
