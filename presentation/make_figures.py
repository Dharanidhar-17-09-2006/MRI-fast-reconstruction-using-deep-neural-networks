"""Image panels for the presentation, made from the project's own data and checkpoints.

Run from the SP folder:  .venv/Scripts/python presentation/make_figures.py
Writes PNGs to presentation/fig/ (one image per panel; labels are added on the slides), and the PSNR values
the slides quote for these panels to presentation/fig/figure_numbers.json.
"""
import json
import os

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

from marecon.data import (SliceDataset, ifft2c, knee_val_test_split, list_files, make_mask, norm_setup,
                          to_image, to_log)
from marecon.metrics import reconstruct
from marecon.train import build_model

OUT = os.path.join("presentation", "fig")
os.makedirs(OUT, exist_ok=True)
DATA = "data_compact"
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def save_img(name, img, vmax=None):
    vmax = vmax if vmax is not None else np.percentile(img, 99.5)
    plt.imsave(os.path.join(OUT, name), np.clip(img / vmax, 0, 1), cmap="gray", vmin=0, vmax=1)


def save_kspace(name, k):
    mag = np.log(np.abs(k) + 1e-12)
    lo, hi = np.percentile(mag[np.abs(k) > 0], [55, 99.99])
    disp = np.clip((mag - lo) / (hi - lo), 0, 1)
    disp[np.abs(k) == 0] = 0
    plt.imsave(os.path.join(OUT, name), disp, cmap="gray", vmin=0, vmax=1)


def image_of(k):
    return ifft2c(torch.from_numpy(k)).abs().numpy()


def psnr(gt, pred, maxval):
    return 20 * np.log10(maxval) - 10 * np.log10(np.mean((gt - pred) ** 2))


NUM = {}

# ---------------- knee: k-space, frequencies, masks, aliasing ----------------
_, test = knee_val_test_split(os.path.join(DATA, "knee_val"))
knee_file = test[2]                              # a proton-density (CORPD_FBK) scan
with h5py.File(knee_file) as h:
    kk = h["kspace"][:]
    kmax = float(h.attrs["max"])
s = kk.shape[0] // 2
k = kk[s]
img = image_of(k)
vmax = np.percentile(img, 99.5)
save_img("knee_image.png", img, vmax)
save_kspace("knee_kspace.png", k)

H, W = k.shape
low = np.zeros_like(k)
c = 16                                              # central 32 x 32 block = lowest frequencies
low[H // 2 - c:H // 2 + c, W // 2 - c:W // 2 + c] = k[H // 2 - c:H // 2 + c, W // 2 - c:W // 2 + c]
save_img("knee_lowfreq.png", image_of(low), vmax)
high = k - low
hi_img = image_of(high)
save_img("knee_highfreq.png", hi_img, np.percentile(hi_img, 99.5))

rng = np.random.RandomState(7)
masks = {"equi_R4": make_mask(W, "offset_equispaced", 0.08, 4, rng),
         "rand_R4": make_mask(W, "random", 0.08, 4, rng),
         "equi_R8": make_mask(W, "offset_equispaced", 0.04, 8, rng)}
for name, m in masks.items():
    strip = np.tile(m, (H, 1))
    plt.imsave(os.path.join(OUT, f"mask_{name}.png"), strip, cmap="gray", vmin=0, vmax=1)
    ku = k * m
    save_kspace(f"knee_kspace_{name}.png", ku)
    zf = image_of(ku)
    save_img(f"knee_zf_{name}.png", zf, vmax)
    print(f"knee zero-filled {name}: PSNR {psnr(img, zf, kmax):.2f} dB, lines kept {int(m.sum())}/{W}")
    NUM.setdefault("knee_zero_filled", {})[name] = {"psnr": round(float(psnr(img, zf, kmax)), 2),
                                                    "lines": int(m.sum())}

# knee reconstruction by MA-RECON (Q3 model), equispaced R=4
ds = SliceDataset([knee_file], "offset_equispaced", 4, 0.08)
b = ds[s]
ck = torch.load("runs/marecon/best.pt", map_location=dev, weights_only=False)
ma = build_model(ck["args"]["model"]).to(dev).eval()
ma.load_state_dict(ck["model"])
with torch.no_grad():
    out = reconstruct(ma, b["image"][None].to(dev), b["mask"][None].to(dev), [b["fname"]])
rec = to_image(out)[0].cpu().numpy()
zf = to_image(b["image"][None])[0].numpy()
gt = to_image(b["target"][None])[0].numpy()
save_img("knee_recon_ma_R4.png", rec, vmax)
save_img("knee_zf_eval_R4.png", zf, vmax)
print(f"knee slice R4 equispaced: ZF {psnr(gt, zf, kmax):.2f} dB, MA-RECON {psnr(gt, rec, kmax):.2f} dB")
NUM["knee_slice"] = {"file": os.path.basename(knee_file), "slice": int(s), "psnr_zf": round(float(psnr(gt, zf, kmax)), 2),
                     "psnr_marecon_q3": round(float(psnr(gt, rec, kmax)), 2)}

# ---------------- brain example: Q3 models vs retrained models ----------------
brain_file = os.path.join(DATA, "brain", "file_brain_AXT2_200_6002208.h5")
bds = SliceDataset([brain_file], "offset_equispaced", 4, 0.08)
bs = len(bds) // 2
bb = bds[bs]
x, m = bb["image"][None].to(dev), bb["mask"][None].to(dev)
bmax = bb["max_value"]
gt = to_image(bb["target"][None])[0].numpy()
zf = to_image(bb["image"][None])[0].numpy()
bv = np.percentile(gt, 99.5)
save_img("brain_full.png", gt, bv)
save_img("brain_zf.png", zf, bv)
scores = {"zf": psnr(gt, zf, bmax)}
for run, norm, dc in (("baseline", "none", False), ("marecon", "none", False),
                      ("baseline_nd", "scan", True), ("marecon_nd", "scan", True)):
    ck = torch.load(f"runs/{run}/best.pt", map_location=dev, weights_only=False)
    net = build_model(ck["args"]["model"]).to(dev).eval()
    net.load_state_dict(ck["model"])
    scale_ref, scan_rms = norm_setup(DATA, norm, [brain_file])
    with torch.no_grad():
        out = reconstruct(net, x, m, [bb["fname"]], False, scale_ref, scan_rms, dc)
    rec = to_image(out)[0].cpu().numpy()
    save_img(f"brain_{run}.png", rec, bv)
    scores[run] = psnr(gt, rec, bmax)
print("brain slice PSNR:", {k: round(v, 2) for k, v in scores.items()})
NUM["brain_slice"] = {"file": os.path.basename(brain_file), "slice": int(bs), "mask": "offset_equispaced R=4, seed = index",
                      "psnr": {k: round(float(v), 2) for k, v in scores.items()}}
with open(os.path.join(OUT, "figure_numbers.json"), "w") as f:
    json.dump(NUM, f, indent=1)
