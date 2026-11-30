# ===== Cell 2: make a compact copy of the data (run in the same session, right after Cell 1) =====
# Does PD_Recon's per-slice k-space preprocessing (KspaceUnetDataTransform) once, ahead of time:
#   k-space -> image (inverse FFT) -> centre-crop to the recon size (320x320)
#   -> [brain only: combine coils by geometric mean, as the paper does] -> back to k-space.
# Writes one small .h5 per scan to /kaggle/working/fastmri_compact:
#   "kspace": (slices, 320, 320) complex64,  attrs: max (of the cropped image), orig_max, acquisition
# ~15 GB instead of ~83 GB, so it fits Kaggle's 20 GB saved output and later notebooks can attach it.
import os, glob, shutil, time
import h5py
import numpy as np
from multiprocessing import Pool


def ifft2c(k):
    return np.fft.fftshift(np.fft.ifftn(np.fft.ifftshift(k, axes=(-2, -1)), axes=(-2, -1), norm="ortho"), axes=(-2, -1))


def fft2c(x):
    return np.fft.fftshift(np.fft.fftn(np.fft.ifftshift(x, axes=(-2, -1)), axes=(-2, -1), norm="ortho"), axes=(-2, -1))


def convert(job):
    """job = (source .h5, destination .h5). Returns (path, slices, error or None)."""
    src, dst = job
    if os.path.exists(dst):
        with h5py.File(dst, "r") as g:
            return dst, g["kspace"].shape[0], None
    try:
        with h5py.File(src, "r") as f:
            key = "reconstruction_esc" if "reconstruction_esc" in f else "reconstruction_rss"
            h, w = f[key].shape[-2:] if key in f else (320, 320)
            attrs = dict(f.attrs)
            ks = f["kspace"]
            W = ks.shape[-1]
            if W < w:                                    # FLAIR 203 case, same rule as PD_Recon
                h, w = W, W
            out, vmax = [], 0.0
            for s in range(ks.shape[0]):
                img = ifft2c(ks[s])                      # (H, W) single-coil or (coils, H, W) multi-coil
                H, Wd = img.shape[-2:]
                img = img[..., (H - h) // 2:(H - h) // 2 + h, (Wd - w) // 2:(Wd - w) // 2 + w]
                if img.ndim == 3:                        # brain: coil-combine by geometric mean
                    with np.errstate(divide="ignore", invalid="ignore"):
                        img = np.exp(np.mean(np.log(img), axis=0))
                    img = np.nan_to_num(img)
                vmax = max(vmax, float(np.abs(img).max()))
                out.append(fft2c(img).astype(np.complex64))
        tmp = dst + ".tmp"
        with h5py.File(tmp, "w") as g:
            g.create_dataset("kspace", data=np.stack(out))
            g.attrs["max"] = vmax
            if "max" in attrs:
                g.attrs["orig_max"] = attrs["max"]
            if "acquisition" in attrs:
                g.attrs["acquisition"] = attrs["acquisition"]
        os.replace(tmp, dst)
        return dst, len(out), None
    except Exception as e:
        return src, 0, repr(e)


if __name__ == "__main__":
    OUT = "/kaggle/working/fastmri_compact"
    SETS = {"knee_val": DATA["knee_singlecoil_val"],          # DATA and ROOT come from Cell 1
            "knee_train": DATA["knee_singlecoil_train"],
            "brain": DATA["brain_multicoil_val_batch_0"]}
    jobs = []
    for name, folder in SETS.items():
        os.makedirs(f"{OUT}/{name}", exist_ok=True)
        jobs += [(p, f"{OUT}/{name}/{os.path.basename(p)}") for p in sorted(glob.glob(f"{folder}/*.h5"))]

    t0, done, slices, errors = time.time(), 0, {}, []
    with Pool(os.cpu_count()) as pool:
        for path, n, err in pool.imap_unordered(convert, jobs):
            done += 1
            if err:
                errors.append((path, err))
            else:
                slices[path] = n
            if done % 50 == 0 or done == len(jobs):
                print(f"{(time.time() - t0) / 60:4.1f} min  {done}/{len(jobs)} scans", flush=True)

    ann = f"{OUT}/annotations"                                # fastMRI+ pathology boxes, for later
    shutil.copytree(f"{ROOT}/fastmri-plus/Annotations", ann, dirs_exist_ok=True)
    import csv                                                # scans with >= 1 real box (not just a study-level label)
    knee_ann = {r["file"] for r in csv.DictReader(open(f"{ann}/knee.csv")) if r["study_level"] == "No"}
    brain_ann = {r["file"] for r in csv.DictReader(open(f"{ann}/brain.csv")) if r["study_level"] == "No"}

    print()
    for name in SETS:
        files = sorted(glob.glob(f"{OUT}/{name}/*.h5"))
        n_sl = sum(slices.get(p, 0) for p in files)
        gb = sum(os.path.getsize(p) for p in files) / 1e9
        stems = {os.path.basename(p)[:-3] for p in files}
        annotated = len(stems & (brain_ann if name == "brain" else knee_ann))
        print(f"{name:10s}: {len(files)} scans, {n_sl} slices, {gb:.1f} GB, {annotated} scans with pathology boxes")
    total = sum(os.path.getsize(p) for p in glob.glob(f"{OUT}/**/*", recursive=True) if os.path.isfile(p)) / 1e9
    print(f"\nTotal output: {total:.1f} GB (Kaggle saves up to 20 GB).  Took {(time.time() - t0) / 60:.1f} min.")
    for path, err in errors:
        print("!! FAILED", os.path.basename(path), err)
