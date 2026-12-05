# MA-RECON reproduction: results (Q3)

Run finished 2026-11-23 04:40 on the laptop (RTX 3050 Laptop GPU). Code: `marecon/`, script: `run_experiments.sh`.
Raw numbers: `runs/{fixed,baseline,marecon}/results.csv` (per-scan CSVs next to them), training curves: `runs/*/history.csv`.

## Setup

| | Paper | Ours |
|---|---|---|
| Model | k-space residual U-Net (authors' code) | same file, unchanged |
| Training data | fastMRI single-coil knee train (973 scans) | 275 of those scans (9,770 slices) |
| Training mask | R=4, 8% centre | same |
| Loss | L1 on log-k-space | L1 on the magnitude image (the paper's loss collapsed to copying the input; see `runs_smoke/`) |
| Optimiser | RMSprop lr 0.01, x0.1 after 40 epochs, 200 epochs | RMSprop lr 1e-3, x0.1 after 8 epochs, 10 epochs, batch 4, mixed precision |
| Checkpoint | best validation loss | best validation PSNR (40 val scans) |
| Knee test | held-out part of knee val | 58 held-out scans, 2,054 slices |
| Brain test | fastMRI brain | 86 multi-coil brain scans (1,366 slices), coils combined; never seen in training |

The three models:
- **Fixed**: trained with one fixed equispaced mask.
- **Baseline**: equispaced masks with a random offset (mask augmentation).
- **MA-RECON**: the Baseline plus the mask as a 3rd input channel.

Evaluation settings:
- R=4 uses an 8% centre and R=8 a 4% centre.
- PSNR and SSIM are computed per scan, then averaged over scans (fastMRI style).
- **ZF** = zero-filled, i.e. no network.

## PSNR (dB, higher is better)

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

## SSIM (higher is better)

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

## The paper's numbers (PSNR, MA-RECON / Baseline / Fixed)

| Paper table | R=4 | R=8 |
|---|---|---|
| Table 1, knee, random mask | 30.23 / 30.08 / 29.47 | 27.49 / 27.42 / 27.07 |
| Table 2, brain | 29.92 / 23.35 / 22.23 | 26.64 / 23.53 / 22.48 |

The paper reports no zero-filled numbers.

## Findings

1. **Knee: the three models are close.**
   - At R=4 all three beat zero-filled, by 0.3 to 1.1 dB.
   - MA-RECON and the Baseline are within 0.1 dB of each other. With one seed, that difference is not meaningful.
   - The paper also shows only a small gap on knee (0.15 dB).
   - Our knee numbers are 0.5 to 0.9 dB below the paper's. We trained for 10 epochs instead of 200, on 28% of the training data.
2. **Brain: the paper's main claim reproduces.** On brain, which was never seen in training, MA-RECON wins in all 4 conditions:
   - It beats the Baseline by **2.4 to 3.0 dB**; the paper's gap is 3.1 to 6.6 dB.
   - It beats Fixed by **1.5 to 4.3 dB**.
   - Our Baseline on brain with a random mask at R=4 (23.37) is almost exactly the paper's 23.35.
3. **New finding: on brain, no model beats zero-filled.** The paper cannot show this, because it never reports zero-filled.
   - Fixed and Baseline are **2.7 to 4.9 dB worse than using no network**.
   - MA-RECON is 0.0 to 2.5 dB worse.
   - So on a new anatomy, MA-RECON's advantage is that it damages the image much less. It does not reconstruct better than doing nothing.
4. **At R=8, which no model saw in training, the gains are small.** On knee, the models add only 0.0 to 0.4 dB over zero-filled.
5. **The authors' code has its data-consistency step switched off** (`marecon/pd_recon_models.py:178` is commented out). Without it, the network is free to change the k-space lines that were actually measured. Q4 below tests this together with a second suspected cause, and finds that most of finding 3 comes from the second one: brightness.

# Q4: why the models fail on brain, and two test-time fixes

Run 2026-11-23, 04:55–06:05, with `run_q4.sh` (72 evaluations). It uses the same trained checkpoints as Q3, with no retraining. Raw numbers are in `runs/*/results_q4.csv`.

## Diagnosis

The k-space of the brain scans is **2 to 3 times weaker** than knee. Over 25 random scans per set, the median k-space RMS is:

| Set | Median k-space RMS | Range |
|---|---|---|
| Knee train | 3.5e-5 | 2.1e-5 to 2.7e-4 |
| Brain | 1.7e-5 | 4.4e-6 to 7.0e-5 |

> **Update (recomputed on all scans, `python -m analysis.signal_strength`):** median k-space RMS is 5.56e-5 for the 275 knee training scans and 1.71e-5 for the 86 brain scans, a ratio of 3.2 (central 4% of columns: 3.1; image peak: 3.5). So brain is about 3 times weaker; the 25-scan sample above underestimated the knee level. Details: `analysis/out/signal_strength.txt`.

The networks never saw brain-level signal strength in training. So the correction they add is the wrong size for brain data. On top of that, without data consistency they also change the lines that were actually measured.

## The two fixes (`marecon/metrics.py`, flags of `marecon.evaluate`)

- **dc (data consistency):** after the network, put the measured k-space lines back unchanged. The network then only fills in the missing lines.
- **norm scan (brightness normalisation):** before the network, scale each scan so that the RMS of its always-sampled central 4% of k-space columns matches the median of 40 knee training scans; undo the scaling after the network.
  - This uses only measured data, so it is fair at test time.
  - A per-slice version (`--norm slice`) gave similar numbers on a 10-scan check.

## Brain PSNR (dB): no fix / dc / norm / norm + dc

| Mask | R | ZF | Fixed | Baseline | MA-RECON |
|---|---|---|---|---|---|
| equispaced | 4 | 28.38 | 24.09 / 25.01 / 28.53 / 28.61 | 25.69 / 26.54 / 28.93 / 28.95 | 28.36 / 28.88 / 28.96 / **29.07** |
| random | 4 | 28.27 | 24.29 / 24.94 / 28.28 / 28.35 | 23.37 / 24.39 / 28.43 / 28.56 | 25.75 / 27.69 / 28.32 / **28.65** |
| equispaced | 8 | 25.43 | 21.54 / 21.97 / 25.36 / 25.39 | 22.32 / 22.76 / 25.52 / **25.53** | 24.73 / 25.13 / 25.44 / **25.53** |
| random | 8 | 25.28 | 21.73 / 22.17 / 25.23 / 25.25 | 20.58 / 21.08 / 25.23 / 25.28 | 23.59 / 24.55 / 25.18 / **25.31** |

## Brain SSIM: no fix / dc / norm / norm + dc

| Mask | R | ZF | Fixed | Baseline | MA-RECON |
|---|---|---|---|---|---|
| equispaced | 4 | 0.746 | 0.529 / 0.570 / 0.719 / 0.737 | 0.607 / 0.651 / 0.743 / **0.756** | 0.716 / 0.750 / 0.736 / **0.756** |
| random | 4 | **0.747** | 0.535 / 0.566 / 0.723 / 0.732 | 0.485 / 0.533 / 0.722 / 0.738 | 0.680 / 0.734 / 0.709 / 0.741 |
| equispaced | 8 | **0.694** | 0.430 / 0.453 / 0.656 / 0.666 | 0.476 / 0.500 / 0.674 / 0.683 | 0.634 / 0.676 / 0.658 / 0.676 |
| random | 8 | **0.690** | 0.454 / 0.477 / 0.660 / 0.667 | 0.401 / 0.424 / 0.652 / 0.661 | 0.614 / 0.664 / 0.647 / 0.670 |

## Knee test PSNR (dB): no fix / dc / norm / norm + dc

| Mask | R | ZF | Fixed | Baseline | MA-RECON |
|---|---|---|---|---|---|
| equispaced | 4 | 29.29 | 30.26 / 30.04 / 29.84 / 29.73 | **30.39** / 30.15 / 29.97 / 29.84 | **30.42** / 30.18 / 30.33 / 30.13 |
| random | 4 | 29.23 | **29.63** / 29.53 / 29.40 / 29.37 | 29.58 / 29.58 / 29.38 / 29.39 | 29.56 / **29.67** / 29.60 / 29.64 |
| equispaced | 8 | 26.71 | 27.01 / 26.88 / 26.92 / 26.84 | **27.10** / 26.96 / 27.01 / 26.93 | 27.02 / 26.87 / 26.94 / 26.85 |
| random | 8 | 26.53 | 26.62 / 26.58 / **26.68** / 26.63 | 26.44 / 26.48 / **26.68** / 26.65 | 26.62 / 26.58 / 26.65 / 26.58 |

## Q4 findings

1. **Brightness is the main cause of the brain failure.**
   - Normalisation alone lifts brain PSNR by 3.2 to 5.1 dB for the Baseline and 3.5 to 4.4 dB for Fixed.
   - Data consistency alone helps less: 0.4 to 1.0 dB for those two, and 0.4 to 1.9 dB for MA-RECON.
2. **With both fixes, MA-RECON's brain advantage almost disappears.**
   - Without fixes, MA-RECON beats the Baseline by 2.4 to 3.0 dB.
   - With both fixes, the gap is 0.00 to 0.12 dB.
   - So most of the generalisation gain the paper credits to mask-awareness is really robustness to the brightness shift: MA-RECON gains only 0.6 to 2.6 dB from normalisation, while the Baseline gains 3.2 to 5.1 dB.
   - The mask channel apparently makes the network less sensitive to input scale. It does not give much better interpolation of the missing k-space lines.
3. **Even with both fixes, the models barely beat zero-filled on brain.**
   - At R=4: +0.1 to +0.7 dB.
   - At R=8: −0.04 to +0.10 dB.
   - SSIM is above zero-filled in only one setting (equispaced, R=4).
   - A knee-trained k-space network adds little on brain once it stops doing harm.
4. **On knee, the test-time fixes cost a little:** up to −0.55 dB at R=4 for Fixed and Baseline, and −0.3 dB for MA-RECON.
   - The networks were trained without them. In particular, normalisation removes the brightness differences the network learned from knee (for example between contrast types).
   - MA-RECON is again the least affected.
   - The natural next experiment is to train with normalisation and data consistency built in, then re-test on knee and brain. Part 2 below does this.

# Q4 part 2: retraining with both fixes built in

Run 2026-11-24, 00:36–03:06, with `run_q4_train.sh`.
- Baseline and MA-RECON were retrained with `--norm scan --dc`: normalisation and data consistency inside the model, during training and at test time.
- All other settings are as in Q3 (10 epochs, image-L1, lr 1e-3, and so on).
- Results: `runs/{baseline_nd,marecon_nd}/results.csv`; training curves: `history.csv`.

## PSNR (dB)

Old = the Q3 models with no fix. Old + fixes = the same models with both fixes at test time only. Retrained = the new models.

| Test set | Mask | R | ZF | Old Base / MA | Old + fixes Base / MA | **Retrained Base / MA** |
|---|---|---|---|---|---|---|
| Brain | equispaced | 4 | 28.38 | 25.69 / 28.36 | 28.95 / **29.07** | 28.97 / 28.94 |
| Brain | random | 4 | 28.27 | 23.37 / 25.75 | 28.56 / 28.65 | **28.81** / 28.77 |
| Brain | equispaced | 8 | 25.43 | 22.32 / 24.73 | 25.53 / 25.53 | 25.61 / **25.64** |
| Brain | random | 8 | 25.28 | 20.58 / 23.59 | 25.28 / 25.31 | 25.45 / **25.46** |
| Knee | equispaced | 4 | 29.29 | 30.39 / **30.42** | 29.84 / 30.13 | 30.22 / 30.29 |
| Knee | random | 4 | 29.23 | 29.58 / 29.56 | 29.39 / 29.64 | 29.89 / **29.91** |
| Knee | equispaced | 8 | 26.71 | 27.10 / 27.02 | 26.93 / 26.85 | 27.15 / **27.29** |
| Knee | random | 8 | 26.53 | 26.44 / 26.62 | 26.65 / 26.58 | 26.98 / **27.06** |

## SSIM

| Test set | Mask | R | ZF | Old Base / MA | Old + fixes Base / MA | Retrained Base / MA |
|---|---|---|---|---|---|---|
| Brain | equispaced | 4 | 0.746 | 0.607 / 0.716 | **0.756** / **0.756** | 0.746 / 0.738 |
| Brain | random | 4 | 0.747 | 0.485 / 0.680 | 0.738 / 0.741 | **0.752** / 0.740 |
| Brain | equispaced | 8 | **0.694** | 0.476 / 0.634 | 0.683 / 0.676 | 0.683 / 0.675 |
| Brain | random | 8 | **0.690** | 0.401 / 0.614 | 0.661 / 0.670 | 0.681 / 0.671 |
| Knee | equispaced | 4 | 0.650 | 0.683 / **0.684** | 0.657 / 0.661 | 0.671 / 0.673 |
| Knee | random | 4 | 0.650 | 0.652 / 0.661 | 0.644 / 0.648 | **0.665** / **0.665** |
| Knee | equispaced | 8 | 0.544 | **0.571** / **0.571** | 0.548 / 0.542 | 0.567 / 0.570 |
| Knee | random | 8 | 0.543 | 0.543 / 0.563 | 0.542 / 0.538 | 0.562 / **0.564** |

## MA-RECON minus Baseline, per scan (paired PSNR difference)

The table gives the mean ± standard error, the share of scans where MA-RECON wins, and the p-value of a paired t-test.

| Test set | Mask | R | Old models (no fix) | Retrained with fixes |
|---|---|---|---|---|
| Brain | equispaced | 4 | +2.67 ± 0.24 dB, 86% of 86, p=3e-18 | −0.04 ± 0.01 dB, 28%, p=0.003 |
| Brain | random | 4 | +2.39 ± 0.20 dB, 85%, p=8e-20 | −0.04 ± 0.01 dB, 27%, p=1e-5 |
| Brain | equispaced | 8 | +2.41 ± 0.21 dB, 86%, p=2e-18 | +0.03 ± 0.01 dB, 71%, p=1e-4 |
| Brain | random | 8 | +3.02 ± 0.23 dB, 97%, p=7e-22 | +0.01 ± 0.01 dB, 57%, p=0.05 |
| Knee | equispaced | 4 | +0.04 ± 0.01 dB, 69% of 58, p=1e-6 | +0.08 ± 0.01 dB, 97%, p=3e-15 |
| Knee | random | 4 | −0.03 ± 0.03 dB, 43%, p=0.3 | +0.02 ± 0.01 dB, 72%, p=2e-4 |
| Knee | equispaced | 8 | −0.08 ± 0.01 dB, 12%, p=4e-13 | +0.14 ± 0.01 dB, 97%, p=2e-20 |
| Knee | random | 8 | +0.18 ± 0.05 dB, 48%, p=1e-4 | +0.09 ± 0.01 dB, 86%, p=3e-13 |

The p-values only show that the differences are consistent across scans *for these trained networks*. Each model was trained once (one seed), so differences of about 0.1 dB could change with another training run.

## Part 2 findings

1. **Training with the fixes gives the best models overall.**
   - On brain, both retrained models beat zero-filled in PSNR in all 4 conditions: +0.5 to +0.6 dB at R=4 and +0.2 dB at R=8. The old Baseline was 2.7 to 4.9 dB below zero-filled.
   - On knee they beat the old models in every condition the networks were not trained on (random masks, R=8), by 0.05 to 0.54 dB.
   - They lose only 0.13 to 0.17 dB on the training condition (equispaced, R=4).
   - Their knee random-mask R=4 scores (29.89 / 29.91) are the closest we get to the paper's 30.08 / 30.23.
2. **With the fixes built in, MA-RECON and the Baseline are equal.**
   - The mask channel's effect drops from +2.4 to +3.0 dB on brain to within ±0.04 dB.
   - On knee, MA-RECON keeps a small but consistent edge of 0.02 to 0.14 dB.
   - So the paper's large cross-anatomy gain is explained almost entirely by brightness: an explicit normalisation step gives the same gain to the plain U-Net.
3. **SSIM on brain is still at or slightly below zero-filled** in 3 of 4 conditions. The networks reduce the pixel error (PSNR) but do not yet improve structure on an anatomy they never saw.

# Why MA-RECON copes with brightness: the scale test

Run 2026-11-24 with `python -m marecon.scale_check --data_root data_compact`.
- We took 12 knee test slices and multiplied their k-space by s.
- We then measured how much each Q3 model's correction (output minus input) changed.
- A correction that scaled exactly with the signal would change by |s − 1|.

| s | Baseline | MA-RECON | Exact scaling |
|---|---|---|---|
| 0.2 | 0.2% | 86% | 80% |
| 0.4 | 0.2% | 68% | 60% |
| 2.5 | 0.4% | 188% | 150% |

What the test shows:
- **The Baseline's correction ignores brightness.** Its first layer is a convolution followed by instance normalisation, which divides out any overall scale. So on the 2–3x weaker brain data it adds a knee-sized correction.
- **MA-RECON's correction scales close to proportionally.** Its 0/1 mask channel does not scale with the data, which breaks that invariance.
- This explains its brain advantage, and why normalisation removes the advantage.
