"""Data pipeline for MA-RECON on the compact fastMRI files made by cloud_make_compact.py.

Each compact .h5 holds "kspace": (slices, H, W) complex64, already cropped to the recon size in the
image domain (and coil-combined for brain), so per slice this reproduces PD_Recon's
KspaceUnetDataTransform (kspace_data/kspace_transform.py) from the point after its crop:
    k-space -> 2 channels (real, imag) -> log transform log(1 + k) * 1e5
    -> undersampling mask on the phase-encode (column) axis -> network input
Differences from PD_Recon, all numerical only:
  * log1p / expm1 instead of log(k + 1) / exp(x) - 1: the same function, without float32 round-off.
  * The mask RNG is a local RandomState instead of np.random.seed(idx); the same draws, no global side effects.
"""
import glob
import json
import os

import h5py
import numpy as np
import torch
from torch.utils.data import Dataset

LOG_SCALE = 1e5
MASK_TYPES = ("fixed_equispaced", "offset_equispaced", "random")


def to_log(k: torch.Tensor) -> torch.Tensor:
    return torch.log1p(k) * LOG_SCALE


def from_log(x: torch.Tensor) -> torch.Tensor:
    return torch.expm1(x / LOG_SCALE)


def ifft2c(c: torch.Tensor) -> torch.Tensor:
    """Centred, orthonormal 2-D inverse FFT over the last two axes (same as PD_Recon / fastMRI)."""
    return torch.fft.fftshift(torch.fft.ifftn(torch.fft.ifftshift(c, dim=(-2, -1)), dim=(-2, -1), norm="ortho"),
                              dim=(-2, -1))


def to_image(x_log: torch.Tensor) -> torch.Tensor:
    """(..., 2, H, W) log-scaled k-space -> (..., H, W) magnitude image."""
    k = from_log(x_log.float())
    return ifft2c(torch.complex(k[..., 0, :, :], k[..., 1, :, :])).abs()


CENTRE_FRAC = 0.04   # the central 4 % of columns: always sampled, at R=4 (8 % centre) and at R=8 (4 % centre)


def _centre_cols(num_cols: int):
    n = int(np.round(num_cols * CENTRE_FRAC))
    c0 = (num_cols - n + 1) // 2                                  # same placement as make_mask's centre
    return slice(c0, c0 + n)


def centre_rms(x_log: torch.Tensor) -> torch.Tensor:
    """(B, 2, H, W) log-k-space -> (B,) RMS k-space magnitude over the always-sampled central columns.
    Uses only measured data, so it is available at test time."""
    k = from_log(x_log.float())[..., _centre_cols(x_log.shape[-1])]
    return k.pow(2).sum(dim=-3).mean(dim=(-2, -1)).sqrt()


def slice_centre_rms(path: str) -> np.ndarray:
    """centre_rms of every slice of a scan, read straight from the compact file."""
    with h5py.File(path, "r") as h:
        k = h["kspace"][:]
    c = k[..., _centre_cols(k.shape[-1])]
    return np.sqrt(np.mean(np.abs(c) ** 2, axis=(-2, -1)))


def centre_rms_table(files, cache_path=os.path.join("runs", "centre_rms_cache.json")):
    """{file: per-slice centre RMS array}, cached on disk so repeated runs don't re-read the data."""
    cache = {}
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            cache = json.load(f)
    key = lambda f: f"{os.path.basename(os.path.dirname(f))}/{os.path.basename(f)}"
    missing = [f for f in files if key(f) not in cache]
    for f in missing:
        cache[key(f)] = slice_centre_rms(f).tolist()
    if missing:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w") as f:
            json.dump(cache, f)
    return {f: np.array(cache[key(f)]) for f in files}


def norm_setup(data_root: str, mode: str, files):
    """(scale_ref, scan_rms) for intensity normalisation (see metrics.reconstruct).
    scale_ref: the typical centre RMS of 40 knee training scans spread over the sorted list (deterministic),
    per slice (mode "slice") or per scan (mode "scan"). scan_rms: {basename: median centre RMS} of `files`
    for mode "scan", else None. Mode "none" gives (None, None)."""
    if mode == "none":
        return None, None
    train = list_files(os.path.join(data_root, "knee_train"))
    ref = list(centre_rms_table(train[::max(1, len(train) // 40)][:40]).values())
    if mode == "slice":
        return float(np.median(np.concatenate(ref))), None
    return (float(np.median([np.median(r) for r in ref])),
            {os.path.basename(f): float(np.median(r)) for f, r in centre_rms_table(files).items()})


def make_mask(num_cols: int, mask_type: str, center_fraction: float, acceleration: float,
              rng: np.random.RandomState) -> np.ndarray:
    """1-D column mask with exactly the rules of PD_Recon's apply_mask()."""
    num_low = int(np.round(num_cols * center_fraction))
    mask = np.zeros(num_cols, dtype=np.float32)
    pad = (num_cols - num_low + 1) // 2
    mask[pad:pad + num_low] = 1                                   # fully sampled centre
    side = int((num_cols / acceleration - num_low) // 2)
    if mask_type in ("fixed_equispaced", "offset_equispaced"):
        offset = 0 if mask_type == "fixed_equispaced" else rng.randint(0, high=round(acceleration))
        left = np.linspace(offset, pad - 1, side, dtype="int")
        if side * 2 < (num_cols / acceleration - num_low):
            side += int(num_cols / acceleration - num_low) - side * 2
        right = np.linspace(offset + pad + num_low, num_cols - 1, side, dtype="int")
        mask[left] = 1
        mask[right] = 1
    elif mask_type == "random":
        mask[rng.choice(pad, size=side, replace=False)] = 1
        mask[rng.choice(np.arange(pad + num_low, num_cols), size=side, replace=False)] = 1
    else:
        raise ValueError(f"mask_type must be one of {MASK_TYPES}, got {mask_type}")
    return mask


def count_slices(path: str) -> int:
    with h5py.File(path, "r") as h:
        return h["kspace"].shape[0]


def list_files(folder: str):
    files = sorted(glob.glob(os.path.join(folder, "*.h5")))
    if not files:
        raise FileNotFoundError(f"no .h5 files in {folder}")
    return files


def knee_val_test_split(knee_val_dir: str, n_val_slices: int = 5054, seed: int = 0):
    """Split the 199 fastMRI knee-val scans by scan into val (~5,054 slices) and test (~2,081),
    the sizes the paper uses. Deterministic for a given seed."""
    files = list_files(knee_val_dir)
    rng = np.random.RandomState(seed)
    order = rng.permutation(len(files))
    val, test, n = [], [], 0
    for i in order:
        if n < n_val_slices:
            val.append(files[i])
            n += count_slices(files[i])
        else:
            test.append(files[i])
    return sorted(val), sorted(test)


class SliceDataset(Dataset):
    """One item per slice: dict(image, mask, target, fname, slice, max_value).

    image  : (2, H, W) masked log-k-space (network input)
    mask   : (1, 1, W) column mask
    target : (2, H, W) full log-k-space
    mask_seed="index" draws each slice's mask from its index, as PD_Recon does (so a slice keeps the same
    mask every epoch); "epoch" draws a fresh mask each epoch (call set_epoch).
    """

    def __init__(self, files, mask_type="offset_equispaced", acceleration=4.0, center_fraction=0.08,
                 mask_seed="index"):
        assert mask_type in MASK_TYPES and mask_seed in ("index", "epoch")
        self.mask_type, self.acceleration, self.center_fraction = mask_type, acceleration, center_fraction
        self.mask_seed, self.epoch = mask_seed, 0
        self.examples = []
        for f in files:
            with h5py.File(f, "r") as h:
                n, vmax = h["kspace"].shape[0], float(h.attrs["max"])
            self.examples += [(f, s, vmax) for s in range(n)]

    def set_epoch(self, epoch: int):
        self.epoch = epoch

    def __len__(self):
        return len(self.examples)

    def __getitem__(self, i):
        path, s, vmax = self.examples[i]
        with h5py.File(path, "r") as h:
            k = h["kspace"][s]
        target = to_log(torch.from_numpy(np.stack([k.real, k.imag]).astype(np.float32)))
        seed = i if self.mask_seed == "index" else (i * 1_000_003 + self.epoch * 7_919) % (2 ** 32)
        m = make_mask(k.shape[-1], self.mask_type, self.center_fraction, self.acceleration,
                      np.random.RandomState(seed))
        mask = torch.from_numpy(m).view(1, 1, -1)
        image = target * mask + 0.0                               # + 0.0 drops the sign of zeros, as in PD_Recon
        return {"image": image, "mask": mask, "target": target,
                "fname": os.path.basename(path), "slice": s, "max_value": vmax}
