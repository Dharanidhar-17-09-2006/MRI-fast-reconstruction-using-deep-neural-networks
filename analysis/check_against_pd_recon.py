"""Check our code against the MA-RECON authors' code (PD_Recon), for slides 6, 9 and 16.

1. Model file: marecon/pd_recon_models.py must equal PD_Recon/models/single_coil_models.py, apart from
   the two header comment lines we added.
2. Data consistency: report where the authors' DataConsist call is commented out.
3. Masks: our make_mask (marecon/data.py) must give exactly the masks of the authors' apply_mask
   (PD_Recon/kspace_data/kspace_transform.py) for every mask type, acceleration and seed tested.
   apply_mask is taken out of the authors' file with `ast` and run on its own, so the fastmri package
   that file imports is not needed.

Run from the project root, with a PD_Recon checkout (git clone https://github.com/nitzanavidan/PD_Recon):
    python -m analysis.check_against_pd_recon --pd_recon PD_Recon
Writes analysis/out/check_against_pd_recon.txt.
"""
import argparse
import ast
import os
import subprocess
from typing import Optional, Sequence, Tuple

import numpy as np
import torch

from marecon.data import make_mask

OURS = os.path.join("marecon", "pd_recon_models.py")
HEADER = ("# Copied unchanged from PD_Recon", "# the MA-RECON authors' code")


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n").split("\n")


def load_apply_mask(path):
    """Compile only the authors' apply_mask function from their file."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "apply_mask")
    env = {"np": np, "torch": torch, "Optional": Optional, "Sequence": Sequence, "Tuple": Tuple,
           "MaskFunc": object}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), path, "exec"), env)
    return env["apply_mask"]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pd_recon", default="PD_Recon", help="path to a PD_Recon checkout")
    p.add_argument("--seeds", type=int, default=2000, help="mask seeds (dataset indices) per setting")
    p.add_argument("--out", default=os.path.join("analysis", "out", "check_against_pd_recon.txt"))
    a = p.parse_args(argv)
    lines = []

    def say(s=""):
        print(s)
        lines.append(s)

    try:
        commit = subprocess.run(["git", "-C", a.pd_recon, "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown (not a git checkout)"
    say(f"PD_Recon checkout: {a.pd_recon}  commit {commit}")

    # 1. model file
    theirs = read_lines(os.path.join(a.pd_recon, "models", "single_coil_models.py"))
    ours = read_lines(OURS)
    header = [l for l in ours[:len(HEADER)] if l.startswith(HEADER)]
    body = ours[len(header):]
    same = body == theirs
    say(f"\n[1] Model file {OURS} vs PD_Recon models/single_coil_models.py")
    say(f"    header comment lines we added: {len(header)}")
    say(f"    remaining {len(body)} lines identical to the authors' file: {'YES' if same else 'NO'}")
    if not same:
        diff = [i for i, (x, y) in enumerate(zip(body, theirs)) if x != y]
        say(f"    first differing line (authors' numbering): {diff[0] + 1 if diff else 'length differs'}")

    # 2. data consistency in each of the authors' network classes
    say("\n[2] Data consistency in the authors' networks (Baseline = KspaceResUnet, MA-RECON = KspaceMaskResUnet)")
    cls_of, cur = {}, None
    for i, l in enumerate(ours, 1):
        if l.startswith("class "):
            cur = l.split()[1].split("(")[0]
        cls_of[i] = cur
    for cls in ("KspaceResUnet", "KspaceMaskResUnet"):
        hits = [(i, l) for i, l in enumerate(ours, 1) if cls_of[i] == cls and "DataConsist(" in l]
        if not hits:
            say(f"    {cls}: no DataConsist call at all")
        for i, l in hits:
            state = "commented out" if l.strip().startswith("#") else "ACTIVE"
            say(f"    {cls}: {OURS}:{i} ({state})  {l.strip()}")
    defined = any(l.startswith(("def DataConsist", "class DataConsist")) for l in ours)
    say(f"    DataConsist defined in this file: {'yes' if defined else 'no'}")

    # 3. masks
    apply_mask = load_apply_mask(os.path.join(a.pd_recon, "kspace_data", "kspace_transform.py"))
    say(f"\n[3] make_mask vs the authors' apply_mask, seeds 0..{a.seeds - 1} per setting")
    total = bad = 0
    for width in (320, 260, 270, 384):              # every k-space width in our knee and brain data
        for mtype in ("fixed_equispaced", "offset_equispaced", "random"):
            for accel, cf in ((4, 0.08), (8, 0.04)):
                n_bad = 0
                data = torch.zeros(4, width, 2)
                for seed in range(a.seeds):
                    _, m_theirs = apply_mask(data, None, mtype, cf, accel, idx=seed)
                    m_ours = make_mask(width, mtype, cf, accel, np.random.RandomState(seed))
                    n_bad += int(not np.array_equal(m_theirs.numpy().reshape(-1), m_ours))
                total += a.seeds
                bad += n_bad
                if n_bad:
                    say(f"    MISMATCH width {width} {mtype} R={accel}: {n_bad}/{a.seeds}")
    say(f"    {total} masks compared (4 widths x 3 types x 2 accelerations x {a.seeds} seeds): "
        f"{total - bad} identical, {bad} different")

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
