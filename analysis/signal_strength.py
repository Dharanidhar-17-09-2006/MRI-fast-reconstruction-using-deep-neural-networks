"""Signal strength of knee and brain scans (slides 14 and 15).

For every scan of a set, three numbers:
  rms_all    sqrt(mean |k|^2) over all k-space samples of all slices (by Parseval, also the image RMS)
  rms_centre the scan value used by our normalisation: the median over slices of the RMS of the central
             4% of k-space columns (marecon.data.slice_centre_rms; the same columns norm_setup uses)
  peak       the scan's maximum image magnitude (the "max" attribute, also the PSNR peak)
It prints the median of each over the scans of each set, the knee / brain ratios of the medians, and the
normalisation numbers: r_ref (median rms_centre of the 40 knee reference scans, exactly as
marecon.data.norm_setup picks them) and s = r_ref / rms_centre for brain.

Run from the project root:
    python -m analysis.signal_strength --data_root data_compact
Writes analysis/out/signal_strength.json and analysis/out/signal_strength.txt.
"""
import argparse
import json
import os

import h5py
import numpy as np

from marecon.data import _centre_cols, list_files, norm_setup


def scan_stats(path):
    sq_sum, n, centre = 0.0, 0, []
    with h5py.File(path, "r") as h:
        ks = h["kspace"]
        peak = float(h.attrs["max"])
        cols = _centre_cols(ks.shape[-1])
        for s in range(ks.shape[0]):
            k = ks[s]
            p = np.abs(k).astype(np.float64) ** 2
            sq_sum += p.sum()
            n += p.size
            centre.append(np.sqrt(p[:, cols].mean()))
    return {"rms_all": float(np.sqrt(sq_sum / n)), "rms_centre": float(np.median(centre)), "peak": peak,
            "slices": len(centre)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data_root", default="data_compact")
    p.add_argument("--out_dir", default=os.path.join("analysis", "out"))
    a = p.parse_args(argv)

    train = list_files(os.path.join(a.data_root, "knee_train"))
    ref40 = train[::max(1, len(train) // 40)][:40]                  # same pick as marecon.data.norm_setup
    sets = {"knee_train": train, "brain": list_files(os.path.join(a.data_root, "brain"))}
    per_scan = {}
    for name, files in sets.items():
        per_scan[name] = {}
        for i, f in enumerate(files, 1):
            per_scan[name][os.path.basename(f)] = scan_stats(f)
            if i % 25 == 0 or i == len(files):
                print(f"{name}: {i}/{len(files)} scans", flush=True)
    per_scan["knee_ref40"] = {os.path.basename(f): per_scan["knee_train"][os.path.basename(f)] for f in ref40}

    keys = ("rms_all", "rms_centre", "peak")
    med = {s: {k: float(np.median([v[k] for v in d.values()])) for k in keys} | {"scans": len(d)}
           for s, d in per_scan.items()}
    ratio = {base: {k: med[base][k] / med["brain"][k] for k in keys} for base in ("knee_train", "knee_ref40")}

    # normalisation numbers, computed the way the pipeline computes them
    r_ref, scan_rms = norm_setup(a.data_root, "scan", list_files(os.path.join(a.data_root, "brain")))
    s_brain = np.array([r_ref / v for v in scan_rms.values()])
    norm = {"r_ref": r_ref, "brain_median_r_scan": float(np.median(list(scan_rms.values()))),
            "brain_median_s": float(np.median(s_brain)), "brain_s_range": [float(s_brain.min()), float(s_brain.max())],
            "knee_train_s_range": [float(r_ref / max(v["rms_centre"] for v in per_scan["knee_train"].values())),
                                   float(r_ref / min(v["rms_centre"] for v in per_scan["knee_train"].values()))]}

    out = {"median": med, "knee_over_brain": ratio, "normalisation": norm, "per_scan": per_scan}
    os.makedirs(a.out_dir, exist_ok=True)
    with open(os.path.join(a.out_dir, "signal_strength.json"), "w") as f:
        json.dump(out, f, indent=1)

    lines = ["Median over scans (k-space values are in the units of the compact files)",
             f"{'set':<12}{'scans':>6}{'rms_all':>12}{'rms_centre':>12}{'peak':>12}"]
    for s in ("knee_train", "knee_ref40", "brain"):
        lines.append(f"{s:<12}{med[s]['scans']:>6}{med[s]['rms_all']:>12.3e}{med[s]['rms_centre']:>12.3e}"
                     f"{med[s]['peak']:>12.3e}")
    for base in ("knee_train", "knee_ref40"):
        lines.append(f"{base} / brain:  all k-space {ratio[base]['rms_all']:.2f}x   central 4% "
                     f"{ratio[base]['rms_centre']:.2f}x   image peak {ratio[base]['peak']:.2f}x")
    lines.append(f"normalisation: r_ref = {r_ref:.4e}; brain median r_scan = {norm['brain_median_r_scan']:.3e}; "
                 f"brain median s = {norm['brain_median_s']:.2f} (range {norm['brain_s_range'][0]:.2f} to "
                 f"{norm['brain_s_range'][1]:.2f}); knee-train s range {norm['knee_train_s_range'][0]:.2f} to "
                 f"{norm['knee_train_s_range'][1]:.2f}")
    with open(os.path.join(a.out_dir, "signal_strength.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
