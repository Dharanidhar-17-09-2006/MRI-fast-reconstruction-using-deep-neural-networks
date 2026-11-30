"""Evaluate a checkpoint (or only the zero-filled input) on the knee test set, knee val set, or brain,
with any mask type and acceleration. Writes a per-scan CSV and appends one summary row to results.csv.

Run from the SP folder, e.g.
  python -m marecon.evaluate --data_root data_compact --ckpt runs/marecon/best.pt --set knee_test --mask random --accel 8
  python -m marecon.evaluate --data_root data_compact --ckpt runs/marecon/best.pt --set brain
  python -m marecon.evaluate --data_root data_compact --set knee_test          # no --ckpt: zero-filled only
"""
import argparse
import csv
import os

import torch
from torch.utils.data import DataLoader

from .data import MASK_TYPES, SliceDataset, knee_val_test_split, list_files, norm_setup
from .metrics import evaluate
from .train import build_model


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data_root", required=True)
    p.add_argument("--ckpt", default=None, help="best.pt / last.pt from marecon.train (omit for zero-filled only)")
    p.add_argument("--set", choices=("knee_test", "knee_val", "brain"), default="knee_test")
    p.add_argument("--mask", choices=MASK_TYPES, default="offset_equispaced")
    p.add_argument("--accel", type=float, default=4)
    p.add_argument("--center_fraction", type=float, default=0.08)
    p.add_argument("--val_slices", type=int, default=5054)
    p.add_argument("--scans", type=int, default=0, help="only the first N scans (0 = all)")
    p.add_argument("--amp", action="store_true")
    p.add_argument("--dc", action="store_true",
                   help="data consistency: keep the measured k-space lines, use the network only for the missing "
                        "ones (results go to results_dc.csv)")
    p.add_argument("--norm", choices=("none", "slice", "scan"), default="none",
                   help="intensity normalisation: scale each slice (or each scan) so its k-space centre has the "
                        "typical knee-training level before the network, and undo it after")
    p.add_argument("--results_name", default=None, help="summary CSV name (default results.csv / results_dc.csv)")
    p.add_argument("--num_workers", type=int, default=0 if os.name == "nt" else 2)
    p.add_argument("--out_dir", default=None, help="default: the checkpoint's folder, else runs/zero_filled")
    a = p.parse_args(argv)

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if a.set == "brain":
        files = list_files(os.path.join(a.data_root, "brain"))
    else:
        val, test = knee_val_test_split(os.path.join(a.data_root, "knee_val"), a.val_slices)
        files = test if a.set == "knee_test" else val
    if a.scans:
        files = files[:a.scans]

    model, name = None, "zero_filled"
    if a.ckpt:
        ck = torch.load(a.ckpt, map_location=dev, weights_only=False)
        args = ck["args"]
        model = build_model(args["model"], args["chans"], args["pools"]).to(dev)
        model.load_state_dict(ck["model"])
        name = f"{os.path.basename(os.path.dirname(os.path.abspath(a.ckpt)))}/{os.path.basename(a.ckpt)}"
        if a.norm != "none":
            name += f"+norm_{a.norm}"
        if a.dc:
            name += "+dc"
    out_dir = a.out_dir or (os.path.dirname(os.path.abspath(a.ckpt)) if a.ckpt else os.path.join("runs", "zero_filled"))
    os.makedirs(out_dir, exist_ok=True)

    ds = SliceDataset(files, a.mask, a.accel, a.center_fraction, "index")
    dl = DataLoader(ds, batch_size=1, shuffle=False, num_workers=a.num_workers)   # batch 1: brain sizes vary
    print(f"{name} on {a.set} ({len(files)} scans, {len(ds)} slices), mask {a.mask}, R={a.accel:g}", flush=True)
    if a.ckpt and (args.get("norm", "none"), args.get("dc", False)) != (a.norm, a.dc):
        print(f"note: the model was trained with norm={args.get('norm', 'none')} dc={args.get('dc', False)}, "
              f"evaluating with norm={a.norm} dc={a.dc}", flush=True)
    scale_ref, scan_rms = norm_setup(a.data_root, a.norm, files)
    if scale_ref:
        print(f"normalising per {a.norm} to centre RMS {scale_ref:.3e}", flush=True)
    per_scan, s = evaluate(model, dl, dev, a.amp, dc=a.dc, scale_ref=scale_ref, scan_rms=scan_rms)

    tag = (f"{a.set}_{a.mask}_R{a.accel:g}" + (f"_norm{a.norm}" if a.norm != "none" else "")
           + ("_dc" if a.dc else ""))
    with open(os.path.join(out_dir, f"eval_{tag}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per_scan[0]))
        w.writeheader()
        w.writerows(per_scan)
    row = {"model": name, "set": a.set, "mask": a.mask, "accel": a.accel, "scans": s["scans"], "slices": s["slices"],
           "psnr": s.get("psnr", ""), "ssim": s.get("ssim", ""), "nmse": s.get("nmse", ""),
           "zf_psnr": s["zf_psnr"], "zf_ssim": s["zf_ssim"], "zf_nmse": s["zf_nmse"]}
    res = os.path.join(out_dir, a.results_name or ("results_dc.csv" if a.dc else "results.csv"))
    new = not os.path.exists(res)
    with open(res, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    if model is not None:
        print(f"model:       PSNR {s['psnr']:.2f}  SSIM {s['ssim']:.4f}  NMSE {s['nmse']:.4f}")
    print(f"zero-filled: PSNR {s['zf_psnr']:.2f}  SSIM {s['zf_ssim']:.4f}  NMSE {s['zf_nmse']:.4f}")
    print(f"saved {os.path.join(out_dir, f'eval_{tag}.csv')} and a row in {res}")


if __name__ == "__main__":
    main()
