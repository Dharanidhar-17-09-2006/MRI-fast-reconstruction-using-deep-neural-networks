"""Does a trained network's correction depend on input brightness? (report Section 5.1)

For a few knee test slices, scale the k-space by s and compare the network's correction
(output minus input, in log-k-space) with the correction at the original brightness.
A correction that scaled exactly with the signal would change by |s - 1|.

Run from the SP folder:  python -m marecon.scale_check --data_root data_compact
"""
import argparse

import numpy as np
import torch

from .data import SliceDataset, from_log, knee_val_test_split, to_log
from .train import build_model


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data_root", required=True)
    p.add_argument("--runs", nargs="+", default=["baseline", "marecon"])
    p.add_argument("--factors", nargs="+", type=float, default=[0.2, 0.4, 2.5])
    a = p.parse_args(argv)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    _, test = knee_val_test_split(f"{a.data_root}/knee_val")
    ds = SliceDataset(test[:6], "offset_equispaced", 4, 0.08)
    idx = list(range(10, len(ds), max(1, len(ds) // 12)))[:12]          # 12 slices from 6 test scans
    for run in a.runs:
        ck = torch.load(f"runs/{run}/best.pt", map_location=dev, weights_only=False)
        model = build_model(ck["args"]["model"]).to(dev).eval()
        model.load_state_dict(ck["model"])
        change = {s: [] for s in a.factors}
        with torch.no_grad():
            for i in idx:
                b = ds[i]
                x, mask = b["image"][None].to(dev), b["mask"][None].to(dev)
                r1 = model(x, mask) - x
                for s in a.factors:
                    xs = to_log(from_log(x) * s)
                    rs = model(xs, mask) - xs
                    change[s].append(((rs - r1).norm() / r1.norm()).item())
        print(run, " | ".join(f"s={s:g}: correction changes {100 * np.median(v):.1f}% "
                              f"(exact scaling {100 * abs(s - 1):.0f}%)" for s, v in change.items()))


if __name__ == "__main__":
    main()
