"""fastMRI-style evaluation: per-scan NMSE / PSNR / SSIM, then averaged over scans.

Follows PD_Recon's MriModule (and fastMRI's): per scan, MSE and target energy are averaged over slices,
PSNR = 20 log10(max) - 10 log10(MSE) with max = the scan's max magnitude, SSIM is skimage's
structural_similarity per slice with data_range = max, averaged over slices.
"""
from collections import defaultdict

import numpy as np
import torch
from skimage.metrics import structural_similarity

from .data import centre_rms, from_log, to_image, to_log


def scan_metrics(gt: np.ndarray, pred: np.ndarray, maxval: float) -> dict:
    """gt, pred: (slices, H, W) magnitude images of one scan."""
    mse = np.mean([np.mean((g - p) ** 2) for g, p in zip(gt, pred)])
    energy = np.mean([np.mean(g ** 2) for g in gt])
    ssim = np.mean([structural_similarity(g, p, data_range=maxval) for g, p in zip(gt, pred)])
    return {"nmse": mse / energy, "psnr": 20 * np.log10(maxval) - 10 * np.log10(mse), "ssim": ssim}


def reconstruct(model, image, mask, fnames, amp=False, scale_ref=None, scan_rms=None, dc=False):
    """Network output (float32 log-k-space) with the optional fixes, used for both training and evaluation.

    scale_ref (intensity normalisation): multiply the k-space by s = scale_ref / rms before the network and
    divide by s after it; rms is this slice's centre RMS (centre_rms) or, if scan_rms {fname: value} is
    given, this scan's. dc (data consistency): put the measured lines back, so the network only fills the
    missing ones. The log transform is element-wise, so doing this on log-k-space equals doing it on k-space.
    """
    net_in, s = image, None
    if scale_ref:
        rms = (torch.tensor([scan_rms[f] for f in fnames], device=image.device, dtype=torch.float32) if scan_rms
               else centre_rms(image))
        s = (scale_ref / rms.clamp_min(1e-12)).view(-1, 1, 1, 1)
        net_in = to_log(from_log(image) * s)
    with torch.autocast(device_type=image.device.type, enabled=amp):
        out = model(net_in, mask)
    out = out.float()
    if s is not None:
        out = to_log(from_log(out) / s)
    if dc:
        out = image * mask + out * (1 - mask)
    return out


@torch.no_grad()
def evaluate(model, loader, device, amp=False, with_zero_filled=True, dc=False, scale_ref=None, scan_rms=None):
    """Run model over a loader that yields slices in scan order (shuffle=False).

    dc, scale_ref, scan_rms: the optional fixes, see reconstruct.

    Returns (per_scan, summary): per_scan is a list of dicts (fname, slices, l1, and metrics for the
    model and for the zero-filled input); summary averages them over scans.
    """
    if model is not None:
        model.eval()
    per_scan, l1_sum, l1_n = [], 0.0, 0
    cur, buf = None, defaultdict(list)

    def flush():
        if cur is None:
            return
        gt = np.stack(buf["gt"])
        row = {"fname": cur, "slices": len(gt)}
        if buf["pred"]:
            row.update(scan_metrics(gt, np.stack(buf["pred"]), buf["max"][0]))
        if buf["zf"]:
            row.update({f"zf_{k}": v for k, v in scan_metrics(gt, np.stack(buf["zf"]), buf["max"][0]).items()})
        per_scan.append(row)

    for batch in loader:
        image, mask, target = (batch[k].to(device) for k in ("image", "mask", "target"))
        if model is not None:
            out = reconstruct(model, image, mask, batch["fname"], amp, scale_ref, scan_rms, dc)
            l1_sum += torch.nn.functional.l1_loss(out, target, reduction="sum").item()
            l1_n += out.numel()
            pred = to_image(out).cpu().numpy()
        gt = to_image(target).cpu().numpy()
        zf = to_image(image).cpu().numpy() if with_zero_filled else None
        for i, fname in enumerate(batch["fname"]):
            if fname != cur:
                flush()
                cur, buf = fname, defaultdict(list)
            buf["gt"].append(gt[i])
            buf["max"].append(float(batch["max_value"][i]))
            if model is not None:
                buf["pred"].append(pred[i])
            if zf is not None:
                buf["zf"].append(zf[i])
    flush()

    summary = {"scans": len(per_scan), "slices": int(sum(r["slices"] for r in per_scan))}
    if l1_n:
        summary["l1"] = l1_sum / l1_n
    for key in ("nmse", "psnr", "ssim", "zf_nmse", "zf_psnr", "zf_ssim"):
        vals = [r[key] for r in per_scan if key in r]
        if vals:
            summary[key] = float(np.mean(vals))
    return per_scan, summary
