"""Per-scan paired comparison MA-RECON minus Baseline (slide 20, right table).

For each test setting the two models are evaluated on the same scans with the same masks, so the PSNR
difference is paired by scan. Reported: mean difference, its standard error (sample std / sqrt(n)),
the share of scans where MA-RECON is higher, and the two-sided paired t-test p-value (scipy ttest_rel).
"Original" = the Q3 models with no fix; "retrained" = the models trained with norm + DC.

The p-values cover scan-to-scan variation only: each model was trained once, so they say nothing about
how the difference would change with another training run.

Run from the project root (needs only the CSVs in runs/):
    python -m analysis.paired_stats
Writes analysis/out/paired_stats.txt and analysis/out/paired_stats.json.
"""
import argparse
import json
import os

import numpy as np
from scipy.stats import ttest_rel

from .results_tables import NAME, SETTINGS, load


def paired(base, ma):
    names = sorted(set(base) & set(ma))
    assert len(names) == len(base) == len(ma), "the two CSVs must cover the same scans"
    d = np.array([ma[n]["psnr"] - base[n]["psnr"] for n in names])
    return {"n": len(d), "mean": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(len(d))),
            "ma_wins": float(np.mean(d > 0)), "p": float(ttest_rel([ma[n]["psnr"] for n in names],
                                                                     [base[n]["psnr"] for n in names]).pvalue)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out_dir", default=os.path.join("analysis", "out"))
    a = p.parse_args(argv)
    res, lines = {}, ["MA-RECON minus Baseline, PSNR per scan: mean +- SE (share of scans MA-RECON wins), paired t-test p"]
    for st in sorted(SETTINGS, key=lambda x: x[0] != "brain"):
        key = f"{st[0]}_{st[1]}_R{st[2]}"
        old = paired(load("baseline", st), load("marecon", st))
        new = paired(load("baseline_nd", st, "_normscan_dc"), load("marecon_nd", st, "_normscan_dc"))
        res[key] = {"original": old, "retrained": new}
        fmt = lambda r: f"{r['mean']:+.2f} +- {r['se']:.2f} dB ({100 * r['ma_wins']:.0f}%), p={r['p']:.1g}"
        lines.append(f"{NAME[st[0]]:<6}{NAME[st[1]]:<11}R{st[2]} n={old['n']:<3} | original: {fmt(old):<38} | "
                     f"retrained: {fmt(new)}")
    os.makedirs(a.out_dir, exist_ok=True)
    with open(os.path.join(a.out_dir, "paired_stats.json"), "w") as f:
        json.dump(res, f, indent=1)
    with open(os.path.join(a.out_dir, "paired_stats.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
