"""Signal-processing panels for the SP-focused deck (build_deck_sp.py), made from the project's own data.

Run from the SP folder:  PYTHONPATH=. .venv/Scripts/python presentation/make_sp_figures.py
Writes PNGs to presentation/fig/ and every number the deck quotes from them to presentation/fig/sp_numbers.json.
These are illustrations computed on one knee slice and one brain slice; they are not new experiments.
"""
import json
import os

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from matplotlib.colors import LinearSegmentedColormap

from marecon.data import _centre_cols, from_log, ifft2c, knee_val_test_split, make_mask, norm_setup, to_log
from marecon.metrics import reconstruct
from marecon.train import build_model

OUT = os.path.join("presentation", "fig")
os.makedirs(OUT, exist_ok=True)
DATA = "data_compact"
dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
NUM = {}
NAVY, ORANGE, BLUE = "#1B2A4A", "#C8640A", "#1F5FBF"
DIV = LinearSegmentedColormap.from_list("orange_white_navy", [ORANGE, "#FFFFFF", NAVY])
WAVE = LinearSegmentedColormap.from_list("white_navy", ["#FFFFFF", NAVY])


def save(name, arr, cmap="gray", vmin=0.0, vmax=1.0):
    plt.imsave(os.path.join(OUT, name), arr, cmap=cmap, vmin=vmin, vmax=vmax)


def save_img(name, img, vmax):
    save(name, np.clip(img / vmax, 0, 1))


def save_kspace(name, k):
    mag = np.log(np.abs(k) + 1e-12)
    lo, hi = np.percentile(mag[np.abs(k) > 0], [55, 99.99])
    disp = np.clip((mag - lo) / (hi - lo), 0, 1)
    disp[np.abs(k) == 0] = 0
    save(name, disp)


def save_signed(name, a, t):
    """Real or imaginary part: signed log compression, orange < 0 < navy, white = 0."""
    d = np.sign(a) * np.log1p(np.abs(a) / t)
    m = np.percentile(np.abs(d[a != 0]), 99.5)
    save(name, np.sign(d) * np.clip(np.abs(d) / m, 0, 1) ** 0.5, cmap=DIV, vmin=-1, vmax=1)


def save_mask(name, m, h=960, centre=None):
    """Mask as an image: measured columns navy (centre block blue), skipped columns white."""
    rgb = np.ones((h, len(m), 3))
    for j, v in enumerate(m):
        if v:
            col = BLUE if centre is not None and centre[j] else NAVY
            rgb[:, j] = [int(col[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    plt.imsave(os.path.join(OUT, name), np.repeat(rgb, 3, axis=1))


def image_of(k):
    return ifft2c(torch.from_numpy(np.ascontiguousarray(k))).numpy()


def psnr(gt, pred, maxval):
    return float(20 * np.log10(maxval) - 10 * np.log10(np.mean((gt - pred) ** 2)))


def energy_curve(k):
    """Share of k-space energy inside the central f of columns, for f = 1/W ... 1."""
    W = k.shape[-1]
    col_e = np.sum(np.abs(k) ** 2, axis=0)
    order = np.argsort(np.abs(np.arange(W) - W // 2), kind="stable")
    return np.cumsum(col_e[order]) / col_e.sum(), col_e


def centre_share(k, frac):
    W = k.shape[-1]
    n = int(np.round(W * frac))
    c0 = (W - n + 1) // 2
    col_e = np.sum(np.abs(k) ** 2, axis=0)
    return float(col_e[c0:c0 + n].sum() / col_e.sum())


# ---------------------------------------------------------------- knee example slice (same as make_figures.py)
_, test = knee_val_test_split(os.path.join(DATA, "knee_val"))
knee_file = test[2]
with h5py.File(knee_file) as h:
    kk = h["kspace"][:]
    kmax = float(h.attrs["max"])
s = kk.shape[0] // 2
k = kk[s]
H, W = k.shape
x = image_of(k)                                   # complex image
img = np.abs(x)
vmax = float(np.percentile(img, 99.5))
NUM["knee"] = {"file": os.path.basename(knee_file), "slice": int(s), "H": H, "W": W,
               "parseval_ratio": float(np.sum(np.abs(k) ** 2) / np.sum(np.abs(x) ** 2))}

# complex k-space: real and imaginary parts
t = float(np.percentile(np.abs(k.real), 50))
save_signed("knee_k_real.png", k.real, t)
save_signed("knee_k_imag.png", k.imag, t)
save_kspace("knee_kspace.png", k)
save_img("knee_image.png", img, vmax)

# energy concentration in the centre of k-space
cum, _ = energy_curve(k)
NUM["knee"]["energy_curve"] = [[round(100 * (i + 1) / W, 2), round(100 * float(cum[i]), 2)] for i in range(0, W, 2)]
NUM["knee"]["energy_centre4"] = centre_share(k, 0.04)
NUM["knee"]["energy_centre8"] = centre_share(k, 0.08)

# plane-wave patterns: what one k-space point looks like in the image
n = 160
yy, xx = np.mgrid[0:n, 0:n] / n
for name, (u, v) in {"wave_low": (1, 2), "wave_mid": (4, 7), "wave_high": (14, 22)}.items():
    save(name + ".png", 0.5 + 0.5 * np.cos(2 * np.pi * (u * xx + v * yy)), cmap=WAVE)

# ---------------------------------------------------------------- masks, zero-filling, aliasing, PSFs
rng = np.random.RandomState(7)                     # same draw order as make_figures.py
masks = {"offset_R4": make_mask(W, "offset_equispaced", 0.08, 4, rng),
         "random_R4": make_mask(W, "random", 0.08, 4, rng),
         "offset_R8": make_mask(W, "offset_equispaced", 0.04, 8, rng),
         "fixed_R4": make_mask(W, "fixed_equispaced", 0.08, 4, rng)}
comb = np.zeros(W, dtype=np.float32)
comb[W // 2 % 4::4] = 1                            # demonstration only: every 4th line, no centre block
masks["comb_R4"] = comb
NUM["masks"] = {}
for name, m in masks.items():
    cf = 0.08 if name.endswith("R4") else 0.04
    nl = int(np.round(W * cf))
    c0 = (W - nl + 1) // 2
    centre = np.zeros(W, bool)
    if name != "comb_R4":
        centre[c0:c0 + nl] = True
    save_mask(f"mask320_{name}.png", m, h=320, centre=centre)
    ku = k * m
    save_kspace(f"knee_kspace_{name}.png", ku)
    zf = np.abs(image_of(ku))
    save_img(f"knee_zf_{name}.png", zf, vmax)
    err = np.abs(img - zf)
    save_img(f"knee_err_{name}.png", err, vmax / 3)
    psf = np.abs(np.fft.fftshift(np.fft.ifft(np.fft.ifftshift(m))))
    psf = psf / psf.max()
    NUM["masks"][name] = {"lines": int(m.sum()), "R_eff": round(W / float(m.sum()), 2),
                          "psnr_zf": round(psnr(img, zf, kmax), 2),
                          "psf": [round(float(v), 4) for v in psf],
                          "psf_peak_side": round(float(np.max(psf[np.abs(np.arange(W) - W // 2) > 3])), 3)}
    print(f"{name}: {int(m.sum())}/{W} lines, ZF PSNR {NUM['masks'][name]['psnr_zf']:.2f} dB, "
          f"largest side lobe {NUM['masks'][name]['psf_peak_side']:.2f}")

# network input channels (MA-RECON): real, imaginary of the undersampled k-space, and the mask
m4 = masks["offset_R4"]
ku = k * m4
save_signed("knee_in_real.png", ku.real, t)
save_signed("knee_in_imag.png", ku.imag, t)
save_mask("mask_channel.png", m4, h=3 * W)

# ---------------------------------------------------------------- full pipeline with the retrained MA-RECON (norm + dc)
target = to_log(torch.from_numpy(np.stack([k.real, k.imag]).astype(np.float32)))
mask_t = torch.from_numpy(m4).view(1, 1, -1)
inp = (target * mask_t + 0.0)[None].to(dev)
scale_ref, scan_rms = norm_setup(DATA, "scan", [knee_file])
ck = torch.load("runs/marecon_nd/best.pt", map_location=dev, weights_only=False)
net = build_model(ck["args"]["model"]).to(dev).eval()
net.load_state_dict(ck["model"])
with torch.no_grad():
    out = reconstruct(net, inp, mask_t[None].to(dev), [os.path.basename(knee_file)], False, scale_ref, scan_rms, True)
ko = from_log(out[0].float()).cpu().numpy()
k_out = ko[0] + 1j * ko[1]
save_kspace("knee_kspace_recon_nd.png", k_out)
rec = np.abs(image_of(k_out.astype(np.complex64)))
save_img("knee_recon_nd.png", rec, vmax)
kept = m4.astype(bool)
NUM["pipeline"] = {"psnr_zf": NUM["masks"]["offset_R4"]["psnr_zf"], "psnr_marecon_nd": round(psnr(img, rec, kmax), 2),
                   "measured_lines_unchanged": bool(np.allclose(k_out[:, kept], k[:, kept], rtol=1e-4, atol=1e-9))}
print("pipeline:", NUM["pipeline"])

# ---------------------------------------------------------------- brightness: one brain scan vs the knee reference
brain_file = os.path.join(DATA, "brain", "file_brain_AXT2_200_6002208.h5")
scale_ref, scan_rms = norm_setup(DATA, "scan", [brain_file, knee_file])
r_b, r_k = scan_rms[os.path.basename(brain_file)], scan_rms[os.path.basename(knee_file)]
with h5py.File(brain_file) as h:
    bk = h["kspace"][h["kspace"].shape[0] // 2]
bimg = np.abs(image_of(bk))
# one shared display scale for all four panels: the brighter of the two normalised images
disp = max(np.percentile(img * scale_ref / r_k, 99.5), np.percentile(bimg * scale_ref / r_b, 99.5))
save_img("bright_knee_before.png", img, disp)
save_img("bright_brain_before.png", bimg, disp)
save_img("bright_knee_after.png", img * scale_ref / r_k, disp)
save_img("bright_brain_after.png", bimg * scale_ref / r_b, disp)
NUM["norm"] = {"r_ref": scale_ref, "r_brain": r_b, "s_brain": scale_ref / r_b, "r_knee": r_k,
               "s_knee": scale_ref / r_k, "brain_file": os.path.basename(brain_file),
               "brain_energy_centre4": centre_share(bk, 0.04),
               "brain_peak_over_knee_peak": float(np.percentile(bimg, 99.5) / vmax)}
_, scan_all = norm_setup(DATA, "scan", [os.path.join(DATA, "brain", f) for f in
                                        sorted(os.listdir(os.path.join(DATA, "brain"))) if f.endswith(".h5")])
NUM["norm"]["median_r_brain"] = float(np.median(list(scan_all.values())))
NUM["norm"]["median_s_brain"] = scale_ref / NUM["norm"]["median_r_brain"]
print("norm:", {k_: (round(v, 7) if isinstance(v, float) else v) for k_, v in NUM["norm"].items()})

with open(os.path.join(OUT, "sp_numbers.json"), "w") as f:
    json.dump(NUM, f, indent=1)
print("energy in central 4% / 8% of columns (knee):", round(NUM["knee"]["energy_centre4"], 3),
      round(NUM["knee"]["energy_centre8"], 3), " Parseval ratio:", NUM["knee"]["parseval_ratio"])
