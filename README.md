# Reproducing and Stress-Testing MA-RECON

### Mask-Aware Deep Learning for Fast MRI k-Space Interpolation

**Course:** AI31203 — Signal Processing Foundations for AI and ML
**Institution:** IIT Kharagpur
**Project:** Mini-project: paper reproduction and empirical analysis

This project reproduces and stress-tests **MA-RECON**, a mask-aware deep-learning method for accelerated MRI k-space interpolation. We compare it with U-Net baselines and zero-filled reconstruction, then investigate why knee-trained models struggle on unseen brain MRI data, and test two signal-processing fixes: scan-level signal-strength normalisation and data consistency.

> **Scope:** We simulate undersampling from existing fully sampled fastMRI data. We did not control an MRI scanner or acquire new scans.

## Overview

MRI scanners acquire measurements in **k-space**, the spatial-frequency representation of an image. Acquiring all k-space lines takes time. Accelerated MRI measures only a subset of those lines, reducing acquisition time but producing aliasing artifacts in a zero-filled reconstruction.

MA-RECON supplies the undersampling mask as an additional input channel to a U-Net. The mask indicates which k-space locations were measured and which were omitted.

**Project goals:**

1. Reimplement Fixed, Baseline, and MA-RECON.
2. Evaluate them on knee data and unseen brain data.
3. Include zero-filled reconstruction as a no-network reference.
4. Investigate the cross-anatomy performance gap.
5. Test scan-level signal-strength normalisation and data consistency.
6. Retrain Baseline and MA-RECON with both modifications built in.

## Background: k-space and undersampling

Let $x$ be the fully sampled image, $\mathcal{F}$ the orthonormal two-dimensional Fourier transform, $k = \mathcal{F}(x)$ the fully sampled k-space, and $M$ a binary sampling mask. Then $x = \mathcal{F}^{-1}(k)$.

The simulated undersampling operation is:

$$
k_{us} = M \odot k
$$

Here $M = 1$ denotes a measured location and $M = 0$ a missing location. The operator $\odot$ is element-wise multiplication.

Zero-filled reconstruction sets missing k-space locations to zero, applies the inverse Fourier transform, and takes the magnitude:

$$
x_{ZF} = \left| \mathcal{F}^{-1}\left(M \odot k\right) \right|
$$

Because a product in k-space is a convolution in the image domain, $x_{ZF} \propto \mathcal{F}^{-1}(M) \circledast x$. Regular line gaps therefore create shifted ghost copies (aliasing), and missing outer lines create blur.

The project evaluates acceleration factors $R = 4$ and $R = 8$. Acceleration is $R = N / N_{\text{measured}}$. For $R = 4$ the mask keeps an 8% fully sampled centre (26 of 320 columns); for $R = 8$ it keeps a 4% centre (13 of 320 columns).

## Reconstruction approaches

Zero-filled reconstruction is **not a neural network**; it is the no-network reference.

| Approach | Input / information | Description |
|---|---|---|
| **Zero-filled (ZF)** | Undersampled k-space and mask | Sets missing k-space values to zero, then applies inverse FFT. |
| **Fixed** | Real and imaginary k-space channels | U-Net trained using one fixed equispaced sampling mask. |
| **Baseline** | Real and imaginary k-space channels | U-Net trained using equispaced masks with random offsets. No mask channel is supplied. |
| **MA-RECON** | Real, imaginary, and mask channels | U-Net receives the sampling mask as a third input channel and predicts a residual correction. |

Complex k-space is represented as two real channels, real and imaginary parts, with a signed log transform applied before the network.

The Baseline predicts k-space from two channels:

$$
\hat{k} = f_\theta\left(\mathrm{Re}(k_{us}),\ \mathrm{Im}(k_{us})\right)
$$

MA-RECON receives the additional mask channel and uses residual learning:

$$
\hat{k} = k_{us} + f_\theta\left(\mathrm{Re}(k_{us}),\ \mathrm{Im}(k_{us}),\ M\right)
$$

The final image is $\hat{x} = |\mathcal{F}^{-1}(\hat{k})|$, and quality is judged on this magnitude image.

### Data consistency

A network prediction does not automatically guarantee that measured k-space values remain unchanged. Data consistency explicitly restores measured values:

$$
k_{DC} = M \odot k_{us} + (1 - M) \odot k_{pred}
$$

where $k_{pred}$ is the network's predicted k-space.

- At measured locations ($M = 1$), retain the original measured values.
- At missing locations ($M = 0$), use the network predictions.

Providing the mask as an MA-RECON input channel does not itself enforce data consistency. The authors' released code has the DC call commented out (`pd_recon_models.py:178`).

### Parseval's theorem

Because $\mathcal{F}$ is orthonormal, $\|\hat{x} - x\|_2^2 = \|\hat{k} - k\|_2^2$. A squared error costs the same in k-space and in the image domain. This is why a k-space MSE loss optimises PSNR directly, while a k-space L1 loss does not (see the loss comparison below).

## Sampling masks

The experiments use:

- **Fixed equispaced mask:** one fixed equispaced pattern, used to train Fixed.
- **Equispaced mask with random offset:** varying offsets per slice, used to train Baseline and MA-RECON, and tested.
- **Random mask:** used as an unseen evaluation pattern only.

Masks are one-dimensional along the column (phase-encode) direction. All masks keep a fully sampled centre. The mask generator is `make_mask` in `marecon/data.py`, which follows the authors' rules.

Mask point-spread functions: the equispaced mask has coherent side lobes (largest 0.48 to 0.52, at about ±57 to ±59 pixels), which produce ghosts; the random mask has noise-like side lobes (at most 0.23). Zero-filled PSNR is almost the same for all three masks (31.0 to 31.3 dB on the example slice), so the mask changes the *structure* of the error, not its size. Networks trained on equispaced masks learn to undo coherent ghosts: on knee at R = 4 they gain +1.0 to +1.1 dB over zero-filling with equispaced test masks, but only +0.3 to +0.4 dB with random masks.

## Project pipeline

1. Start with fully sampled fastMRI data (knee: single-coil; brain: multi-coil).
2. Inverse FFT to the image, orthonormal and centred; centre-crop knee to 320 × 320.
3. Brain only: combine coils into one image by a geometric mean, as in the paper.
4. Forward FFT back to k-space and store as compact complex64 files.
5. Generate an undersampling mask.
6. Apply the mask: $k_{us} = M \odot k$.
7. Compute the zero-filled reference.
8. Feed undersampled k-space to the selected U-Net approach.
9. In the modified experiments, apply scan-level signal-strength normalisation before the network and undo it after; apply data consistency.
10. Apply inverse FFT and magnitude conversion.
11. Evaluate using PSNR and SSIM.

These are simulated undersampling experiments on existing fully sampled data, not scanner measurements collected by this project.

## Dataset and experimental setup

The project uses the **fastMRI** dataset (NYU fastMRI Initiative).

| Split | Data | Use |
|---|---|---|
| Knee training | 275 single-coil scans (9,770 slices) | Training |
| Knee validation | 40 scans | Checkpoint selection (best validation PSNR) |
| Knee test | 58 scans (2,054 slices) | Evaluation (held out) |
| Brain test | 86 multi-coil scans (1,366 slices), coils combined | Unseen-anatomy evaluation, never used for training |

### Training configuration

- Architecture: the authors' k-space residual U-Net (`fastMRI` U-Net), unchanged. Model names in code: `resnet` (Baseline, Fixed) and `mask_resnet` (MA-RECON).
- Loss: L1 on the magnitude image.
- Optimiser: RMSprop, learning rate $10^{-3}$, reduced by a factor of 10 after epoch 8.
- Epochs: 10. Batch size: 4. Precision: mixed (AMP).
- Hardware: NVIDIA RTX 3050 Laptop GPU (4 GB), about 65 minutes per model.
- Checkpoint selection: best validation PSNR on 40 validation scans.

Run commands and flags are in `run_experiments.sh`, `run_q4.sh` and `run_q4_train.sh`.

### Evaluation metrics

- **PSNR (dB):** peak signal-to-noise ratio of the magnitude image; higher is better.
- **SSIM:** structural similarity; higher is better.

Metrics are computed per scan and then averaged over scans (fastMRI style). Zero-filled PSNR is reported for every test, which the paper does not do.

### Deviations from the original paper

This is a resource-constrained reproduction, not an exact replication.

| Setting | Original paper | This project |
|---|---|---|
| Training data | 973 knee scans (34,742 slices) | 275 scans (9,770 slices) |
| Training duration | 200 epochs | 10 epochs |
| Hardware | Two NVIDIA A100 GPUs, about 48 h per model | RTX 3050 Laptop GPU, about 65 min per model |
| Loss | L1 on log-k-space | L1 on magnitude image |
| Optimiser | RMSprop, lr 0.01, reduced after epoch 40 | RMSprop, lr 0.001, reduced after epoch 8, batch 4 |
| Brain test | 1,000-slice brain evaluation | 1,366 slices from 86 scans |

The paper's k-space L1 loss did not train: the validation gain over zero-filling was 0.00 dB (the network copied its input). Image-domain L1 gave +0.78 dB in a 1 to 2 epoch check. Absolute metric values should not be expected to match the paper exactly.

## Results

All values below come from the per-scan CSVs in `runs/`. `analysis/results_tables.py` and `analysis/paired_stats.py` recompute them without the data; full tables are in `RESULTS.md` and `analysis/out/`. Model checkpoints (`*.pt`) are not in the repository.

### Q3: original reproduction

PSNR (dB, higher is better). Bold = best in the row.

| Test set | Mask | R | ZF | Fixed | Baseline | MA-RECON |
|---|---|---|---|---|---|---|
| Knee | random | 4 | 29.23 | **29.63** | 29.58 | 29.56 |
| Knee | equispaced | 4 | 29.29 | 30.26 | 30.39 | **30.42** |
| Knee | random | 8 | 26.53 | **26.62** | 26.44 | **26.62** |
| Knee | equispaced | 8 | 26.71 | 27.01 | **27.10** | 27.02 |
| Brain | equispaced | 4 | **28.38** | 24.09 | 25.69 | 28.36 |
| Brain | random | 4 | **28.27** | 24.29 | 23.37 | 25.75 |
| Brain | equispaced | 8 | **25.43** | 21.54 | 22.32 | 24.73 |
| Brain | random | 8 | **25.28** | 21.73 | 20.58 | 23.59 |

SSIM (higher is better):

| Test set | Mask | R | ZF | Fixed | Baseline | MA-RECON |
|---|---|---|---|---|---|---|
| Knee | random | 4 | 0.650 | 0.660 | 0.652 | **0.661** |
| Knee | equispaced | 4 | 0.650 | 0.680 | 0.683 | **0.684** |
| Knee | random | 8 | 0.543 | 0.554 | 0.543 | **0.563** |
| Knee | equispaced | 8 | 0.544 | 0.568 | **0.571** | **0.571** |
| Brain | equispaced | 4 | **0.746** | 0.529 | 0.607 | 0.716 |
| Brain | random | 4 | **0.747** | 0.535 | 0.485 | 0.680 |
| Brain | equispaced | 8 | **0.694** | 0.430 | 0.476 | 0.634 |
| Brain | random | 8 | **0.690** | 0.454 | 0.401 | 0.614 |

Findings:

1. **Knee: the three models are close.** At R = 4 all beat zero-filling by 0.3 to 1.1 dB. MA-RECON and Baseline are within 0.2 dB of each other in every knee setting (the paper reports a 0.15 dB gap). With one training run, that difference is not meaningful. Our knee numbers are 0.5 to 0.9 dB below the paper's.
2. **Brain: the paper's trend reproduces.** MA-RECON beats Baseline by **2.4 to 3.0 dB** in all four brain settings. The paper's gap at R = 4 is 6.6 dB; ours is 2.7 dB. Our Baseline on brain with a random mask at R = 4 (23.37 dB) is close to the paper's 23.35 dB.
3. **Brain: no model beats zero-filling.** Fixed and Baseline are 2.7 to 4.9 dB worse than no network; MA-RECON is 0.0 to 2.5 dB worse. The paper never reports zero-filled numbers, so this is not visible there.
4. **At R = 8 the gains on knee are small** (0.0 to 0.4 dB over zero-filling).

The paper's own numbers (PSNR, MA-RECON / Baseline / Fixed): knee random R = 4: 30.23 / 30.08 / 29.47; brain R = 4: 29.92 / 23.35 / 22.23.

### Q4: why brain fails (diagnosis)

**Signal strength.** Scan-level signal strength is $r = \sqrt{\tfrac{1}{N}\sum_{u,v}|k[u,v]|^2}$. By Parseval it is also the RMS of the image, so it measures overall brightness. Brain k-space is about **3× weaker** than the knee training data. Medians over all scans (`analysis/signal_strength.py`; values in the units of the compact files):

| Measure (median over scans) | Knee training (275 scans) | Brain (86 scans) | Knee ÷ brain |
|---|---|---|---|
| RMS of all k-space | 5.56e-5 | 1.71e-5 | 3.2× |
| RMS of the central 4% of columns | 2.58e-4 | 8.20e-5 | 3.1× |
| Image peak | 3.31e-4 | 9.40e-5 | 3.5× |

An earlier version of `RESULTS.md` gave 3.5e-5 vs 1.7e-5 for the RMS (about 2×) from a sample of 25 scans per set; the table above uses every scan and supersedes it.

The normalisation reference is $r_{ref} = 3.56 \times 10^{-4}$, the median over 40 knee training scans (these 40 are brighter than the median knee training scan). For brain, the median scan factor is $s = r_{ref}/r_{scan} = 4.3$ (range 1.1 to 18); knee training scans have $s$ from 0.29 to 4.8. The networks never saw brain-level signal strength in training, so their correction is the wrong size for brain data.

**Scale test.** We took 12 knee test slices from 6 scans and multiplied their k-space by s. We measured how much each Q3 model's correction (output minus input) changed. Exact scaling would change it by |s − 1|.

| s | Baseline correction change | MA-RECON correction change | Exact scaling |
|---|---|---|---|
| 0.2 | 0.2% | 86% | 80% |
| 0.4 | 0.2% | 68% | 60% |
| 2.5 | 0.4% | 188% | 150% |

Interpretation: the Baseline's first layer is a convolution followed by instance normalisation, which divides out any global scale, so it adds a knee-sized correction to weaker brain data. MA-RECON's 0/1 mask channel does not scale with the data, which breaks that invariance, so its correction scales close to proportionally. This is a small diagnostic on 12 slices, not a large-sample result. Output: `analysis/out/scale_check.txt`.

### Data-consistency check

`analysis/verify_dc.py` checks data consistency on 4 knee test and 4 brain evaluation settings (404 slices per model):

- With DC (retrained models), every measured value equals the scanner's value to float32 round-off. The change in the log-scaled representation is exactly 0, and the largest error in complex k-space is at most $1.4 \times 10^{-7}$ of the slice's largest $|k|$.
- Without DC (the original Q3 models, as in the authors' code), the networks change the measured lines by 4 to 8% on knee and 16 to 52% on brain (median slice).

### Q4: test-time fixes

Two fixes, implemented in `marecon/metrics.py` and enabled with flags of `marecon.evaluate`:

- **`--dc` (data consistency):** after the network, put the measured k-space lines back unchanged.
- **`--norm scan` (brightness normalisation):** before the network, scale each scan so the RMS of its always-sampled central 4% of k-space columns matches the median of 40 knee training scans; undo the scaling after the network. This uses only measured data, so it is valid at test time. A per-slice version (`--norm slice`) gave similar numbers on a 10-scan check.

Brain PSNR (dB): no fix / dc / norm / norm + dc

| Mask | R | ZF | Fixed | Baseline | MA-RECON |
|---|---|---|---|---|---|
| equispaced | 4 | 28.38 | 24.09 / 25.01 / 28.53 / 28.61 | 25.69 / 26.54 / 28.93 / 28.95 | 28.36 / 28.88 / 28.96 / **29.07** |
| random | 4 | 28.27 | 24.29 / 24.94 / 28.28 / 28.35 | 23.37 / 24.39 / 28.43 / 28.56 | 25.75 / 27.69 / 28.32 / **28.65** |
| equispaced | 8 | 25.43 | 21.54 / 21.97 / 25.36 / 25.39 | 22.32 / 22.76 / 25.52 / **25.53** | 24.73 / 25.13 / 25.44 / **25.53** |
| random | 8 | 25.28 | 21.73 / 22.17 / 25.23 / 25.25 | 20.58 / 21.08 / 25.23 / 25.28 | 23.59 / 24.55 / 25.18 / **25.31** |

Knee test PSNR (dB) with the same fixes at test time: knee is slightly worse in most rows (up to −0.55 dB at R = 4 for Fixed and Baseline, −0.3 dB for MA-RECON), because these models were trained without the fixes. Full tables, including SSIM, are in `RESULTS.md`.

Findings:

1. **Brightness is the main cause of the brain failure.** Normalisation alone lifts brain PSNR by 3.2 to 5.1 dB for Baseline and 3.5 to 4.4 dB for Fixed. Data consistency alone helps less (0.4 to 1.0 dB for those two, 0.4 to 1.9 dB for MA-RECON).
2. **With both fixes, MA-RECON's brain advantage almost disappears** (0.00 to 0.12 dB). MA-RECON gains only 0.6 to 2.6 dB from normalisation, while Baseline gains 3.2 to 5.1 dB. Most of the cross-anatomy gain the paper credits to mask awareness is robustness to the brightness shift.
3. **Even with both fixes, the old models barely beat zero-filling on brain** (+0.1 to +0.7 dB at R = 4; −0.04 to +0.10 dB at R = 8).

### Q4 part 2: retraining with both fixes built in

Baseline and MA-RECON were retrained with `--norm scan --dc` inside the model (`run_q4_train.sh`), with otherwise identical settings. Old = Q3 model, no fix. Old + fixes = Q3 model with both fixes at test time only. Retrained = new model.

| Test set | Mask | R | ZF | Old Base / MA | Old + fixes Base / MA | Retrained Base / MA |
|---|---|---|---|---|---|---|
| Brain | equispaced | 4 | 28.38 | 25.69 / 28.36 | 28.95 / **29.07** | 28.97 / 28.94 |
| Brain | random | 4 | 28.27 | 23.37 / 25.75 | 28.56 / 28.65 | **28.81** / 28.77 |
| Brain | equispaced | 8 | 25.43 | 22.32 / 24.73 | 25.53 / 25.53 | 25.61 / **25.64** |
| Brain | random | 8 | 25.28 | 20.58 / 23.59 | 25.28 / 25.31 | 25.45 / **25.46** |
| Knee | equispaced | 4 | 29.29 | 30.39 / **30.42** | 29.84 / 30.13 | 30.22 / 30.29 |
| Knee | random | 4 | 29.23 | 29.58 / 29.56 | 29.39 / 29.64 | 29.89 / **29.91** |
| Knee | equispaced | 8 | 26.71 | 27.10 / 27.02 | 26.93 / 26.85 | 27.15 / **27.29** |
| Knee | random | 8 | 26.53 | 26.44 / 26.62 | 26.65 / 26.58 | 26.98 / **27.06** |

SSIM for the retrained models (Baseline / MA-RECON): brain equispaced R = 4 0.746 / 0.738; brain random R = 4 0.752 / 0.740; brain equispaced R = 8 0.683 / 0.675; brain random R = 8 0.681 / 0.671; knee equispaced R = 4 0.671 / 0.673; knee random R = 4 0.665 / 0.665; knee equispaced R = 8 0.567 / 0.570; knee random R = 8 0.562 / 0.564.

**Paired per-scan comparison, MA-RECON minus Baseline** (mean ± standard error; share of scans where MA-RECON wins; paired t-test p-value):

| Test set | Mask | R | Old models (no fix) | Retrained with fixes |
|---|---|---|---|---|
| Brain | equispaced | 4 | +2.67 ± 0.24 dB, 86%, p = 3e-18 | −0.04 ± 0.01 dB, 28%, p = 0.003 |
| Brain | random | 4 | +2.39 ± 0.20 dB, 85%, p = 8e-20 | −0.04 ± 0.01 dB, 27%, p = 1e-5 |
| Brain | equispaced | 8 | +2.41 ± 0.21 dB, 86%, p = 2e-18 | +0.03 ± 0.01 dB, 71%, p = 1e-4 |
| Brain | random | 8 | +3.02 ± 0.23 dB, 97%, p = 7e-22 | +0.01 ± 0.01 dB, 57%, p = 0.05 |
| Knee | equispaced | 4 | +0.04 ± 0.01 dB, 69%, p = 1e-6 | +0.08 ± 0.01 dB, 97%, p = 3e-15 |
| Knee | random | 4 | −0.03 ± 0.03 dB, 43%, p = 0.3 | +0.02 ± 0.01 dB, 72%, p = 2e-4 |
| Knee | equispaced | 8 | −0.08 ± 0.01 dB, 12%, p = 4e-13 | +0.14 ± 0.01 dB, 97%, p = 2e-20 |
| Knee | random | 8 | +0.18 ± 0.05 dB, 48%, p = 1e-4 | +0.09 ± 0.01 dB, 86%, p = 3e-13 |

The p-values show that differences are consistent across scans *for these trained networks*. Each model was trained once (one seed), so differences of about 0.1 dB could change with another training run.

Findings:

1. **Training with the fixes gives the best models overall.** On brain, both retrained models beat zero-filling in PSNR in all four conditions (+0.2 to +0.6 dB). The old Baseline was 2.7 to 4.9 dB below zero-filling. On knee, the retrained models gain 0.05 to 0.54 dB over the old models in the conditions they were not trained on, and lose 0.13 to 0.17 dB on the training condition (equispaced, R = 4).
2. **With the fixes built in, MA-RECON and Baseline are equal on brain** (within ±0.04 dB). MA-RECON keeps a small, consistent edge on knee (0.02 to 0.14 dB). The paper's large cross-anatomy gain is therefore explained almost entirely by brightness: an explicit normalisation step gives the plain U-Net the same robustness.
3. **SSIM on brain is still at or slightly below zero-filling** in three of four conditions. The networks reduce pixel error but do not improve structure on an anatomy they never saw.

**Interpretation:** the results suggest that much of MA-RECON's observed cross-anatomy advantage in this setup comes from robustness to signal-strength differences, rather than from better interpolation of missing k-space. This is an interpretation supported by these experiments, not a general claim that mask awareness is unnecessary.

### Loss-choice check (validation, MA-RECON, 1 to 2 epochs)

Zero-filling on 20 validation scans: 28.77 dB (SSIM 0.630).

| Loss | Gain over zero-filling |
|---|---|
| k-space L1, paper setting (lr 0.001, batch 4) | 0.00 dB |
| k-space L1 (lr 0.01, batch 4) | 0.00 dB |
| k-space L1 (lr 0.01, batch 1) | 0.00 dB |
| k-space MSE (lr 0.001) | +0.41 dB |
| **Image L1, used (lr 0.001)** | **+0.78 dB** (29.55 dB, SSIM 0.658) |

Reading: under Parseval an MSE loss in k-space equals the image MSE, so it optimises PSNR. L1 has no Parseval identity; per coefficient it is minimised by the median, which for an unknown sign is about zero, i.e. the network learns to copy its input. Image L1 couples all coefficients through the inverse FFT and matches the evaluation domain. The table is recomputed from `runs_smoke/` by `analysis/loss_smoke_table.py`, which needs no data.

## Where each number in the slides comes from

Scripts in `analysis/` and `presentation/` recompute the slide numbers; `CHANGES.md` gives the slide-by-slide audit. "Offline" means it needs only the files in `runs/` and `runs_smoke/`.

| Slide content | Script | Needs |
|---|---|---|
| Q3 table, test-time fixes, retrained table (slides 13, 17, 19) | `analysis/results_tables.py` | Offline |
| Paired MA-RECON − Baseline tests (slide 20) | `analysis/paired_stats.py` | Offline |
| Loss comparison (slide 12) | `analysis/loss_smoke_table.py` | Offline |
| Signal strength, $r_{ref}$, $s$ (slides 14, 15) | `analysis/signal_strength.py` | Data |
| Scale test (slide 14) | `python -m marecon.scale_check` | Data and checkpoints; output in `analysis/out/scale_check.txt` |
| Data consistency keeps measured lines (slide 16) | `analysis/verify_dc.py` | Data and checkpoints |
| Model file, masks and DC status vs the authors' code (slides 6, 9, 16) | `analysis/check_against_pd_recon.py` | A PD_Recon clone and PyTorch |
| Energy curve, Parseval ratio, aliasing demo, point-spread functions, example reconstructions (slides 3, 5, 7, 8, 17) | `presentation/make_sp_figures.py`, `presentation/make_figures.py` → `fig/*.json` | Data and checkpoints |

Reproduction status: the three offline scripts were re-run on a clean copy of the repository and gave output identical to the committed files in `analysis/out/`. The scripts that need data, checkpoints or the authors' code were not re-run; their committed outputs are in `analysis/out/` and `presentation/fig/`.

## Limitations

- Most results use a single training run per model. Differences of about 0.1 dB may change across random seeds. The paired t-tests cover scan-to-scan variation only, not run-to-run variation.
- Training is limited to 10 epochs and 275 knee scans, compared with 200 epochs and 973 scans in the paper.
- The loss differs from the original paper: image-domain L1 instead of L1 on log-k-space.
- The brain test set (86 scans) differs from the paper's brain evaluation.
- No pathology-region evaluation using fastMRI+ annotations was performed.
- The scale test uses only 12 slices from 6 scans; the data-consistency check uses 4 knee and 4 brain settings.
- No comparison with E2E VarNet or classical compressed-sensing methods was conducted.
- The related-work search was preliminary; novelty claims should be made cautiously.

## Repository structure

```text
.
├── marecon/                      # the method (package)
│   ├── data.py                   # data loading, masks (make_mask), log scaling, normalisation
│   ├── train.py                  # training (--norm scan, --dc for the retrained models)
│   ├── evaluate.py               # evaluation; writes runs/<model>/eval_*.csv and results*.csv
│   ├── metrics.py                # reconstruct(): x s -> network -> / s -> DC; PSNR, SSIM
│   ├── pd_recon_models.py        # the authors' model file (PD_Recon), unchanged
│   └── scale_check.py            # input-scale diagnostic
├── analysis/                     # reproducibility scripts for the slide numbers
│   ├── results_tables.py, paired_stats.py, loss_smoke_table.py     # offline
│   ├── signal_strength.py, verify_dc.py                            # need data (and checkpoints)
│   ├── check_against_pd_recon.py                                   # needs a PD_Recon clone
│   └── out/                      # outputs of all of the above (.txt and .json)
├── presentation/                 # v3 deck (.pptx / .pdf), builders, make_figures scripts, fig/
├── runs/, runs_smoke/            # per-scan CSVs, histories, configs, logs (no checkpoints)
├── cloud_get_data.py, cloud_make_compact.py, kaggle_cell_setup.py, make_kaggle_cell.py, get_local_sample.sh
├── run_experiments.sh            # Q3: train + evaluate Fixed, Baseline, MA-RECON
├── run_q4.sh                     # Q4: test-time fixes
├── run_q4_train.sh               # Q4 part 2: retrain with both fixes
├── RESULTS.md, CHANGES.md, requirements.txt, README.md
```

Not included: the fastMRI data (its licence forbids redistribution), the model checkpoints (`runs/*/best.pt`, `last.pt`; recreated by the training scripts) and the authors' PD_Recon code (clone it).

## Reproducing the experiments

All commands run from the repository root, with the packages in `requirements.txt` (PyTorch with CUDA for training).

**A. Without the data** (needs only `runs/` and `runs_smoke/`):

```bash
python -m analysis.results_tables
python -m analysis.paired_stats
python -m analysis.loss_smoke_table
# with a clone of the authors' code (and PyTorch):
git clone https://github.com/nitzanavidan/PD_Recon
python -m analysis.check_against_pd_recon --pd_recon PD_Recon
```

**B. With the data:**

1. Obtain fastMRI through its official access process (knee single-coil train and val, brain multi-coil val batch 0). Keep the signed download lines in a notebook secret or `links.txt`; never commit them.
2. Run `cloud_get_data.py`, then `cloud_make_compact.py`, and copy the compact files to `data_compact/` with subfolders `knee_train/`, `knee_val/`, `brain/`.
3. Train and evaluate:

```bash
bash run_experiments.sh      # Q3: Fixed, Baseline, MA-RECON
bash run_q4.sh               # Q4: test-time fixes on the Q3 checkpoints
bash run_q4_train.sh         # Q4 part 2: retrain with normalisation + DC
python -m marecon.scale_check --data_root data_compact
python -m analysis.signal_strength --data_root data_compact
python -m analysis.verify_dc --data_root data_compact
```

4. Figures and deck: `PYTHONPATH=. python presentation/make_figures.py`, `PYTHONPATH=. python presentation/make_sp_figures.py`, then `python presentation/revise_deck_v3.py <input.pptx> <output.pptx>`.

Training is not bit-for-bit deterministic on a GPU, so retrained models can differ slightly from the included results; part A reproduces the included numbers exactly.

## Data usage and privacy

The fastMRI data is intended for research and educational use under its applicable data-use terms.

- Do not redistribute the dataset or private download links.
- Do not commit signed URLs (including files such as `links.txt`), credentials, or raw MRI scans.
- Keep patient data out of public repositories and logs.
- Follow the dataset's terms and delete local copies when required by those terms.

**Required fastMRI acknowledgement:**

> Data used in the preparation of this article were obtained from the NYU fastMRI Initiative database (fastmri.med.nyu.edu). As such, NYU fastMRI investigators provided data but did not participate in analysis or writing of this report.

## References

1. N. Avidan and M. Freiman, "MA-RECON: Mask-aware deep-neural-network for robust fast MRI k-space interpolation," *Computer Methods and Programs in Biomedicine*, vol. 244, 2024, article 107942. DOI: [10.1016/j.cmpb.2023.107942](https://doi.org/10.1016/j.cmpb.2023.107942). Authors' code: [PD_Recon](https://github.com/nitzanavidan/PD_Recon).
2. J. Zbontar et al., "fastMRI: An open dataset and benchmarks for accelerated MRI," arXiv:1811.08839. <https://arxiv.org/abs/1811.08839>
3. F. Knoll et al., "fastMRI: A publicly available raw k-space and DICOM dataset of knee images for accelerated MR image reconstruction using machine learning," *Radiology: Artificial Intelligence*, 2020, 2(1), e190007. DOI: [10.1148/ryai.2020190007](https://doi.org/10.1148/ryai.2020190007).
4. R. Zhao et al., "fastMRI+: Clinical pathology annotations for knee and brain fully sampled multi-coil MRI data," arXiv:2109.03812. <https://arxiv.org/abs/2109.03812>
5. V. Antun et al., "On instabilities of deep learning in image reconstruction and the potential costs of AI," *Proceedings of the National Academy of Sciences*, vol. 117, 2020, pp. 30088–30095.
6. A. Sriram et al., "End-to-end variational networks for accelerated MRI reconstruction," MICCAI, 2020.
7. M. Z. Darestani, J. Liu, and R. Heckel, "Test-time training can close the natural distribution shift performance gap in deep learning based compressed sensing," ICML, 2022. <https://arxiv.org/abs/2204.07204>

## Glossary

| Term | Meaning |
|---|---|
| **k-space** | Two-dimensional spatial-frequency representation of an MRI image. |
| **Undersampling** | Measuring only a subset of available k-space lines. |
| **Acceleration factor ($R$)** | Ratio of full to measured lines; this project evaluates $R = 4$ and $R = 8$. |
| **Sampling mask ($M$)** | Binary indicator of measured and missing k-space lines. |
| **Zero-filled reconstruction** | Reconstruction after setting unmeasured k-space values to zero. |
| **Aliasing** | Overlapping or shifted copies in the image caused by regular k-space gaps. |
| **Data consistency (DC)** | Enforcing that measured k-space values remain unchanged. |
| **PSNR** | Peak signal-to-noise ratio, in decibels. |
| **SSIM** | Structural similarity index. |
| **Parseval's theorem** | Energy is equal in k-space and image space for an orthonormal FFT. |
| **Distribution shift** | Difference between training and test data; here, knee training data versus brain test data. |
| **Instance normalisation** | Feature normalisation that removes overall feature scale, and so can make a network blind to global brightness. |

## Team contributions

| Team member and role | Experimental workstream and tasks | Primary contribution |
|---|---|---|
| **Kamarsu Srikar Prakash** (`24AI10029`)<br>*Reproduction & Baseline Evaluation* | • Audited MA-RECON paper & `PD_Recon` code<br>• Rewrote data, train & eval scripts (`marecon/`)<br>• Trained Fixed, Baseline & MA-RECON on knee splits<br>• Added zero-filled reference & exposed brain failure | Reproducible baseline showing MA-RECON's brain gain still trails plain zero-filling. |
| **Purna Sai Anumandla** (`24AI10017`)<br>*Failure Diagnosis & Test-Time Fixes* | • Measured knee vs. brain k-space RMS (n=25 scans)<br>• Identified commented-out `DataConsist` in released code<br>• Implemented `--norm scan` (central 4%) & `--dc`<br>• Ran 72-run test-time sweep without retraining | Input-scale diagnosis and measured-only test-time fixes shrinking brain gap to 0.00–0.12 dB. |
| **Sai Dharanidhar Ram Putha** (`24AI10004`)<br>*Retraining, Statistics & Scale Test* | • Retrained Baseline & MA-RECON with `--norm scan --dc`<br>• Analysed paired per-scan PSNR t-tests (`n=86`, `n=58`)<br>• Ran 12-slice (6-scan) input-scaling robustness experiment<br>• Investigated `InstanceNorm` vs. 0/1 mask mechanism | Demonstrating post-fix brain parity (≤ 0.04 dB) and testing the scale-anchoring mechanism. |

The 25-scan RMS measurement was the first diagnosis; `analysis/signal_strength.py` later recomputed it on all scans (275 knee, 86 brain), and those values are the ones reported above.

## Acknowledgements

This project reproduces and analyses the MA-RECON method by N. Avidan and M. Freiman. We acknowledge the fastMRI initiative and its contributors for providing the MRI data used in this research.
