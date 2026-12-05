"""Every PSNR / SSIM number on the result slides (13, 17, 19, 20), recomputed from the per-scan CSVs.

marecon.evaluate writes one CSV per evaluation, with one row per scan (psnr, ssim, and zf_psnr, zf_ssim for
the zero-filled input). Here each table cell is the mean over scans, as in RESULTS.md.

Run from the project root (needs only the CSVs in runs/, not the data):
    python -m analysis.results_tables
Writes analysis/out/results_tables.txt and analysis/out/results_tables.json.
"""
import argparse
import csv
import json
import os

import numpy as np

SETTINGS = [(s, m, r) for s in ("knee_test", "brain") for m in ("offset_equispaced", "random") for r in (4, 8)]
FIXES = {"none": "", "dc": "_dc", "norm": "_normscan", "both": "_normscan_dc"}
NAME = {"offset_equispaced": "equispaced", "random": "random", "knee_test": "Knee", "brain": "Brain"}


def load(run, setting, suffix=""):
    s, m, r = setting
    path = os.path.join("runs", run, f"eval_{s}_{m}_R{r}{suffix}.csv")
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return {row["fname"]: {k: float(v) for k, v in row.items() if k not in ("fname",)} for row in rows}


def mean(rows, key):
    return float(np.mean([r[key] for r in rows.values()]))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out_dir", default=os.path.join("analysis", "out"))
    a = p.parse_args(argv)
    res, lines = {}, []

    # Q3 (slide 19) and the slide 13 chart
    lines.append("Q3: no fixes. PSNR (dB) and SSIM, mean over scans  [slides 13, 19]")
    lines.append(f"{'set':<6}{'mask':<12}{'R':>2} | {'ZF':>6}{'Fixed':>7}{'Base':>7}{'MA':>7} | "
                 f"{'ZF':>6}{'Fixed':>7}{'Base':>7}{'MA':>7} | PSNR minus ZF: Fixed / Base / MA")
    for st in SETTINGS:
        rows = {run: load(run, st) for run in ("fixed", "baseline", "marecon")}
        zf = mean(rows["marecon"], "zf_psnr")
        zfs = mean(rows["marecon"], "zf_ssim")
        ps = {r: mean(v, "psnr") for r, v in rows.items()}
        ss = {r: mean(v, "ssim") for r, v in rows.items()}
        key = f"{st[0]}_{st[1]}_R{st[2]}"
        res.setdefault("q3", {})[key] = {"zf_psnr": zf, "zf_ssim": zfs, "psnr": ps, "ssim": ss,
                                         "n_scans": len(rows["marecon"])}
        lines.append(f"{NAME[st[0]]:<6}{NAME[st[1]]:<12}{st[2]:>2} | {zf:6.2f}{ps['fixed']:7.2f}{ps['baseline']:7.2f}"
                     f"{ps['marecon']:7.2f} | {zfs:6.3f}{ss['fixed']:7.3f}{ss['baseline']:7.3f}{ss['marecon']:7.3f} | "
                     + " / ".join(f"{ps[r] - zf:+.2f}" for r in ("fixed", "baseline", "marecon")))

    # Q4: test-time fixes and retrained models, brain mean of 4 settings (slide 17)
    lines.append("\nQ4: brain, PSNR minus zero-filling, mean of the 4 brain settings  [slide 17 chart]")
    brain = [st for st in SETTINGS if st[0] == "brain"]
    stages = {}
    for run in ("baseline", "marecon"):
        for fix, suf in FIXES.items():
            d = [mean(load(run, st, suf), "psnr") - mean(load(run, st, suf), "zf_psnr") for st in brain]
            stages.setdefault(run, {})[fix] = float(np.mean(d))
        d = [mean(load(run + "_nd", st, "_normscan_dc"), "psnr") - mean(load(run + "_nd", st, "_normscan_dc"), "zf_psnr")
             for st in brain]
        stages[run]["retrained"] = float(np.mean(d))
        lines.append(f"{run:<9} original {stages[run]['none']:+.2f} | +DC {stages[run]['dc']:+.2f} | "
                     f"+norm {stages[run]['norm']:+.2f} | +both {stages[run]['both']:+.2f} | "
                     f"retrained with both {stages[run]['retrained']:+.2f}")
    res["q4_brain_stages"] = stages

    # Retrained models, every setting (slide 20 left)
    lines.append("\nRetrained with norm + DC: PSNR (dB) and SSIM  [slide 20; slide 17 stat cards]")
    for st in SETTINGS:
        b, m = load("baseline_nd", st, "_normscan_dc"), load("marecon_nd", st, "_normscan_dc")
        old_b, old_m = load("baseline", st), load("marecon", st)
        zf = mean(m, "zf_psnr")
        key = f"{st[0]}_{st[1]}_R{st[2]}"
        res.setdefault("retrained", {})[key] = {
            "zf_psnr": zf, "zf_ssim": mean(m, "zf_ssim"), "base_psnr": mean(b, "psnr"), "ma_psnr": mean(m, "psnr"),
            "base_ssim": mean(b, "ssim"), "ma_ssim": mean(m, "ssim"),
            "old_base_psnr": mean(old_b, "psnr"), "old_ma_psnr": mean(old_m, "psnr")}
        r = res["retrained"][key]
        lines.append(f"{NAME[st[0]]:<6}{NAME[st[1]]:<12}{st[2]:>2} | ZF {zf:6.2f} | Base {r['base_psnr']:6.2f} "
                     f"({r['base_psnr'] - zf:+.2f}) | MA {r['ma_psnr']:6.2f} ({r['ma_psnr'] - zf:+.2f}) | "
                     f"MA-Base {r['ma_psnr'] - r['base_psnr']:+.2f} | SSIM ZF {r['zf_ssim']:.3f} Base "
                     f"{r['base_ssim']:.3f} MA {r['ma_ssim']:.3f} | vs old: Base {r['base_psnr'] - r['old_base_psnr']:+.2f}"
                     f" MA {r['ma_psnr'] - r['old_ma_psnr']:+.2f}")

    # Test-time fixes on the Q3 models: gain of each fix alone on brain, cost of both on knee  [slides 15-17]
    lines.append("\nTest-time fixes on the Q3 models (PSNR change vs no fix, range over the 4 settings of a set)")
    knee = [st for st in SETTINGS if st[0] == "knee_test"]
    for run in ("fixed", "baseline", "marecon"):
        out = {}
        for fix in ("dc", "norm", "both"):
            for set_name, sts in (("brain", brain), ("knee", knee)):
                d = [mean(load(run, st, FIXES[fix]), "psnr") - mean(load(run, st), "psnr") for st in sts]
                out[f"{set_name}_{fix}"] = [float(min(d)), float(max(d))]
        res.setdefault("test_time_fixes", {})[run] = out
        lines.append(f"{run:<9} brain: DC alone {out['brain_dc'][0]:+.2f} to {out['brain_dc'][1]:+.2f}, norm alone "
                     f"{out['brain_norm'][0]:+.2f} to {out['brain_norm'][1]:+.2f} | knee: both fixes "
                     f"{out['knee_both'][0]:+.2f} to {out['knee_both'][1]:+.2f}")

    # Training time per model (history.csv)  [slide 11]
    lines.append("\nTraining time (sum of epoch_min in history.csv)")
    for run in ("fixed", "baseline", "marecon", "baseline_nd", "marecon_nd"):
        with open(os.path.join("runs", run, "history.csv"), newline="") as f:
            h = list(csv.DictReader(f))
        res.setdefault("training_minutes", {})[run] = sum(float(r["epoch_min"]) for r in h)
        lines.append(f"{run:<12}{len(h)} epochs, {res['training_minutes'][run]:.0f} min")

    os.makedirs(a.out_dir, exist_ok=True)
    with open(os.path.join(a.out_dir, "results_tables.json"), "w") as f:
        json.dump(res, f, indent=1)
    with open(os.path.join(a.out_dir, "results_tables.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
