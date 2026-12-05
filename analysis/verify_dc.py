"""Check that data consistency keeps the measured k-space lines (slide 16).

The pipeline (marecon.metrics.reconstruct) does, in this order:
    x s (normalise)  ->  network  ->  / s (undo)  ->  DC: out = image * mask + out * (1 - mask)
on log-k-space (log(1 + k) * 1e5, element-wise). For the retrained models this script measures, at the
measured columns (mask = 1):
  (a) the largest |output - input| in the network's own (log-k-space) representation, with DC: should be 0;
  (b) the largest error of the output's complex k-space against the scanner's complex64 values,
      relative to the slice's largest |k|: only float32 round-off of the log / exp is expected;
  (c) for the original Q3 models (trained and run without normalisation and without DC, as in the authors'
      code): how much the network changes the measured lines, ||k_out - k|| / ||k|| over those lines.
      (For the retrained models (c) is not meaningful: DC replaced those lines during training, so the raw
      network output there was never trained.)
It also repeats (a)-(b) for the knee slice and mask shown on the slides (presentation/make_sp_figures.py).

Run from the project root:
    python -m analysis.verify_dc --data_root data_compact
Writes analysis/out/verify_dc.txt.
"""
import argparse
import json
import os

import h5py
import numpy as np
import torch

from marecon.data import SliceDataset, from_log, knee_val_test_split, list_files, make_mask, norm_setup, to_log
from marecon.metrics import reconstruct
from marecon.train import build_model


def check(net, image, mask, fname, k_scanner, scale_ref, scan_rms):
    with torch.no_grad():
        out_dc = reconstruct(net, image, mask, [fname], False, scale_ref, scan_rms, True)
        out_no = reconstruct(net, image, mask, [fname], False, scale_ref, scan_rms, False)
    cols = mask[0, 0, 0].bool()
    log_err = (out_dc - image)[..., cols].abs().max().item()
    k_dc = from_log(out_dc[0]).double().cpu().numpy()
    k_no = from_log(out_no[0]).double().cpu().numpy()
    k_dc = (k_dc[0] + 1j * k_dc[1])[:, cols.cpu().numpy()]
    k_no = (k_no[0] + 1j * k_no[1])[:, cols.cpu().numpy()]
    k_ref = k_scanner[:, cols.cpu().numpy()].astype(np.complex128)
    scale = np.abs(k_scanner).max()
    return {"lines": int(cols.sum()), "log_err": log_err, "rel_err": float(np.abs(k_dc - k_ref).max() / scale),
            "change_no_dc": float(np.linalg.norm(k_no - k_ref) / np.linalg.norm(k_ref))}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data_root", default="data_compact")
    p.add_argument("--scans", type=int, default=4, help="scans per test set (all their slices are checked)")
    p.add_argument("--out", default=os.path.join("analysis", "out", "verify_dc.txt"))
    a = p.parse_args(argv)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    _, knee_test = knee_val_test_split(os.path.join(a.data_root, "knee_val"))
    brain = list_files(os.path.join(a.data_root, "brain"))
    lines = ["Data consistency check, retrained models (norm scan + DC), batch 1, float32"]
    summary = {"with_dc": {"slices": 0, "measured_lines": 0, "max_log_change": 0.0, "max_rel_err": 0.0},
               "q3_no_dc_change_median": {}}

    nets = {}
    for run in ("baseline_nd", "marecon_nd", "baseline", "marecon"):
        ck = torch.load(os.path.join("runs", run, "best.pt"), map_location=dev, weights_only=False)
        nets[run] = build_model(ck["args"]["model"]).to(dev).eval()
        nets[run].load_state_dict(ck["model"])

    for set_name, files in (("knee test", knee_test[:a.scans]), ("brain", brain[:a.scans])):
        scale_ref, scan_rms = norm_setup(a.data_root, "scan", files)
        for mtype, accel, cf in (("offset_equispaced", 4, 0.08), ("random", 8, 0.04)):
            ds = SliceDataset(files, mtype, accel, cf, "index")
            for run, net in nets.items():
                q3 = not run.endswith("_nd")
                rows = []
                for i in range(len(ds)):
                    b = ds[i]
                    with h5py.File(os.path.join(a.data_root, "brain" if set_name == "brain" else "knee_val",
                                                b["fname"]), "r") as h:
                        k = h["kspace"][b["slice"]]
                    rows.append(check(net, b["image"][None].to(dev), b["mask"][None].to(dev), b["fname"], k,
                                      None if q3 else scale_ref, None if q3 else scan_rms))
                head = f"{set_name:<9} {mtype:<17} R={accel} {run:<11} {len(rows)} slices, "                        f"{sum(r['lines'] for r in rows)} measured lines | "
                if q3:
                    ch = np.array([r["change_no_dc"] for r in rows])
                    summary["q3_no_dc_change_median"][f"{set_name}|{mtype}|R{accel}|{run}"] = float(np.median(ch))
                    lines.append(head + f"(c) Q3 model, no DC: measured lines changed by {100 * np.median(ch):.1f}% "
                                        f"(median slice; range {100 * ch.min():.1f}% to {100 * ch.max():.1f}%)")
                else:
                    w = summary["with_dc"]
                    w["slices"] += len(rows)
                    w["measured_lines"] += sum(r["lines"] for r in rows)
                    w["max_log_change"] = max(w["max_log_change"], max(r["log_err"] for r in rows))
                    w["max_rel_err"] = max(w["max_rel_err"], max(r["rel_err"] for r in rows))
                    lines.append(head + f"(a) max log-domain change with DC: {max(r['log_err'] for r in rows):.1e} | "
                                        f"(b) max error vs scanner / max|k|: {max(r['rel_err'] for r in rows):.1e}")
                print(lines[-1], flush=True)

    # the knee slice and mask on the slides (make_sp_figures.py: test[2], middle slice, RandomState(7) draw)
    knee_file = knee_test[2]
    with h5py.File(knee_file, "r") as h:
        kk = h["kspace"][:]
    s = kk.shape[0] // 2
    k = kk[s]
    m = make_mask(k.shape[-1], "offset_equispaced", 0.08, 4, np.random.RandomState(7))
    image = (to_log(torch.from_numpy(np.stack([k.real, k.imag]).astype(np.float32)))
             * torch.from_numpy(m).view(1, 1, -1) + 0.0)[None].to(dev)
    mask = torch.from_numpy(m).view(1, 1, 1, -1).to(dev)
    scale_ref, scan_rms = norm_setup(a.data_root, "scan", [knee_file])
    r = r0 = check(nets["marecon_nd"], image, mask, os.path.basename(knee_file), k, scale_ref, scan_rms)
    lines.append(f"\nSlide example ({os.path.basename(knee_file)}, slice {s}, equispaced R=4, retrained MA-RECON): "
                 f"{r['lines']} measured lines; (a) max log-domain change with DC {r['log_err']:.1e}; "
                 f"(b) max error vs scanner / max|k| {r['rel_err']:.1e}")
    r = check(nets["marecon"], image, mask, os.path.basename(knee_file), k, None, None)
    lines.append(f"Same slice, original Q3 MA-RECON without DC (authors' setting): measured lines changed by "
                 f"{100 * r['change_no_dc']:.1f}%")
    print(lines[-1])
    summary["slide_example"] = {"file": os.path.basename(knee_file), "slice": int(s), "measured_lines": r0["lines"],
                                "max_log_change": r0["log_err"], "max_rel_err": r0["rel_err"]}
    with open(os.path.splitext(a.out)[0] + ".json", "w") as f:
        json.dump(summary, f, indent=1)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
