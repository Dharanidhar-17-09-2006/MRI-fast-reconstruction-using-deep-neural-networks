# Reproducing and Stress-Testing MA-RECON

### Mask-Aware Deep Learning for Fast MRI k-Space Interpolation

**Course:** AI31203 — Signal Processing Foundations for AI and ML
**Institution:** IIT Kharagpur
**Project:** Mini-project / paper reproduction and empirical analysis
**Repository:** <https://github.com/Dharanidhar-17-09-2006/MRI-fast-reconstruction-using-deep-neural-networks>

This project reproduces and stress-tests **MA-RECON**, a mask-aware deep-learning method for accelerated MRI k-space interpolation. We compare it with U-Net baselines and zero-filled reconstruction, then investigate why knee-trained models struggle on unseen brain MRI data.

> **Scope:** We simulate undersampling from existing fully sampled MRI data. We did not control an MRI scanner or acquire new scans.

> **What changed in this version:** reproducibility scripts for every number in the presentation (`analysis/`), the revised presentation (`presentation/`), corrected statements in this README (residual Baseline, signal-strength table, data-consistency details). See [CHANGES.md](CHANGES.md).

## Overview

MRI scanners acquire measurements in **k-space**, the spatial-frequency representation of an image. Acquiring all k-space lines takes time. Accelerated MRI measures only a subset of those lines, reducing acquisition time but producing aliasing artifacts in a zero-filled reconstruction.

MA-RECON supplies the undersampling mask as an additional input channel to a U-Net. The mask indicates which k-space locations were measured and which were omitted.

**Project goals:**

1. Reimplement Fixed, Baseline, and MA-RECON.
2. Evaluate them on knee data and unseen brain data.
3. Include zero-filled reconstruction as a no-network reference.
4. Investigate the cross-anatomy performance gap.
5. Test scan-level signal-strength normalisation and data consistency.
6. Retrain Baseline and MA-RECON with both modifications incorporated.

## Background: k-space and undersampling

Let $x$ be the fully sampled image, $\mathcal{F}$ the two-dimensional Fourier transform, $k = \mathcal{F}(x)$ the fully sampled k-space, and $M$ a binary sampling mask.

The simulated undersampling operation is:

$$
k_{us} = M \odot k
$$

Here, $M = 1$ denotes a measured location and $M = 0$ a missing location. The operator $\odot$ is element-wise multiplication.

Zero-filled reconstruction sets missing k-space locations to zero, applies the inverse Fourier transform, and takes the magnitude:

$$
x_{ZF} = \left| \mathcal{F}^{-1}\left(M \odot k\right) \right|
$$

The project evaluates acceleration factors $R = 4$ and $R = 8$.

## Reconstruction approaches

Zero-filled reconstruction is **not a neural network**; it is the no-network reference.

| Approach | Input / information | Description |
|---|---|---|
| **Zero-filled (ZF)** | Undersampled k-space and mask | Sets missing k-space values to zero, then applies inverse FFT. |
| **Fixed** | Real and imaginary k-space channels | Residual U-Net trained using one fixed equispaced sampling mask. |
| **Baseline** | Real and imaginary k-space channels | Residual U-Net trained using equispaced masks with changing random offsets. No mask channel is supplied. |
| **MA-RECON** | Real, imaginary, and mask channels | Residual U-Net that receives the sampling mask as a third input channel. |

Complex k-space is represented using separate real and imaginary channels, each log-scaled element-wise ($10^5 \cdot \log(1 + k)$, `marecon/data.py: to_log`).

All three networks are **residual**, exactly as in the authors' code: the U-Net output is added to its input (`marecon/pd_recon_models.py`, lines 181 and 254). Fixed and Baseline use the same network (`KspaceResUnet`):

$$
\hat{k} = k_{us} + f_\theta\left(\mathrm{Re}(k_{us}),\ \mathrm{Im}(k_{us})\right)
$$

MA-RECON (`KspaceMaskResUnet`) receives the additional mask channel:

$$
\hat{k} = k_{us} + f_\theta\left(\mathrm{Re}(k_{us}),\ \mathrm{Im}(k_{us}),\ M\right)
$$

The networks predict a correction in (log-scaled) k-space, not the final magnitude MRI image. (An earlier version of this README wrote the Baseline as non-residual; that was wrong.)

### Data consistency

A network prediction does not automatically guarantee that measured k-space values remain unchanged. Data consistency explicitly restores measured values:

$$
k_{DC} = M \odot k_{us} + (1 - M) \odot k_{pred}
$$

where $k_{pred}$ is the network's predicted k-space.

- At measured locations ($M = 1$), retain the original measured values.
- At missing locations ($M = 0$), use the network predictions.

Providing the mask as an MA-RECON input channel does not itself enforce data consistency.

In the authors' code (checked by `analysis/check_against_pd_recon.py`): the data-consistency call is commented out in `KspaceResUnet` (`marecon/pd_recon_models.py:178`), there is no data-consistency call in `KspaceMaskResUnet`, and `DataConsist` is not defined in that file. So the original Fixed, Baseline and MA-RECON networks all run without data consistency. Our pipeline adds it (`--dc`).

## Sampling masks

The experiments use:

- **Fixed equispaced mask:** one fixed equispaced pattern, used to train Fixed.
- **Equispaced mask with changing offset:** varying offsets, used to train Baseline and MA-RECON.
- **Random mask:** used as an evaluation sampling pattern.

Masks are one-dimensional along the column (phase-encode) direction. The reported mask settings use an 8% fully sampled centre for $R = 4$ and a 4% centre for $R = 8$. Our `make_mask` (`marecon/data.py`) gives exactly the authors' masks: 48,000 masks compared (4 k-space widths × 3 mask types × 2 accelerations × 2,000 seeds), all identical (`analysis/check_against_pd_recon.py`).

## Project pipeline

1. Start with fully sampled MRI data.
2. Prepare the image and corresponding fully sampled k-space (inverse FFT, centre-crop to 320 × 320, brain only: combine coils by geometric mean, FFT back; `cloud_make_compact.py`).
3. Generate an undersampling mask.
4. Apply the mask to simulate accelerated acquisition.
5. Compute the zero-filled reference.
6. Feed undersampled k-space to the selected U-Net approach.
7. In the modified experiments, the order inside `marecon/metrics.py: reconstruct` is:
   **× s (scan-level normalisation) → network → ÷ s (undo) → data consistency**.
   Data consistency is applied in the log-scaled representation; because the log is element-wise, the measured values are kept exactly.
8. Apply inverse FFT and magnitude conversion.
9. Evaluate using PSNR and SSIM.

These are simulated undersampling experiments using existing fully sampled data, not measurements collected by a scanner during this project.

## Dataset and experimental setup

The project uses the **fastMRI** dataset.

| Split | Data | Use |
|---|---|---|
| Knee training | 275 single-coil scans (9,770 slices) | Training |
| Knee validation | 40 scans | Checkpoint selection |
| Knee test | 58 scans (2,054 slices) | Evaluation |
| Brain test | 86 scans (1,366 slices) | Unseen-anatomy evaluation |

Brain data is not used for training. The brain test data comes from multi-coil MRI and is coil-combined by geometric mean, as in the paper (`cloud_make_compact.py`).

### Training configuration

- Architecture: the authors' U-Net-based reconstruction models (`marecon/pd_recon_models.py` is the authors' file, unchanged apart from a two-line header; checked line by line by `analysis/check_against_pd_recon.py`).
- Optimiser: RMSprop.
- Learning rate: $10^{-3}$, reduced by a factor of 10 after epoch 8.
- Epochs: 10.
- Batch size: 4.
- Precision: mixed precision.
- Hardware: NVIDIA RTX 3050 Laptop GPU; 62–91 minutes per model (sum of `epoch_min` in `runs/*/history.csv`).
- Checkpoint selection: best validation PSNR.

### Evaluation metrics

- **PSNR (dB):** peak signal-to-noise ratio; higher is better.
- **SSIM:** structural similarity; higher is better.

Metrics are computed per scan and then averaged over scans.

### Deviations from the original paper

This is a resource-constrained reproduction, not an exact replication.

| Setting | Original paper | This project |
|---|---|---|
| Training data | 973 knee scans (34,742 slices) | 275 scans (9,770 slices) |
| Training duration | 200 epochs | 10 epochs |
| Hardware | Two NVIDIA A100 GPUs | RTX 3050 Laptop GPU |
| Loss | L1 on log-k-space | L1 on magnitude image |
| Learning rate | 0.01, reduced after epoch 40 | 0.001, reduced after epoch 8 |

The original paper's k-space loss collapsed to copying the input under our limited training budget, so image-domain L1 was used. In short (1–2 epoch) runs on 20 validation scans, all three k-space L1 settings ended within 0.01 dB of zero-filling (28.77 dB), k-space MSE gained +0.41 dB and image L1 +0.78 dB (`analysis/loss_smoke_table.py`, from `runs_smoke/`). Absolute metric values should therefore not be expected to match the paper exactly.

## Our analysis and modifications

### 1. Zero-filled reference

The original paper does not report zero-filled values in the comparisons used here. We include zero-filled reconstruction as a no-network reference. In the original Q3 brain evaluation, none of the three neural models beats zero-filled reconstruction.

### 2. Scan-level signal-strength normalisation

Brain k-space is about **3× weaker** than the knee training data. Medians over all scans (`analysis/signal_strength.py`, values in the units of the compact files):

| Measure (median over scans) | Knee training (275 scans) | Brain (86 scans) | Knee ÷ brain |
|---|---|---|---|
| RMS of all k-space | $5.56 \times 10^{-5}$ | $1.71 \times 10^{-5}$ | 3.2× |
| RMS of the central 4% of columns | $2.58 \times 10^{-4}$ | $8.20 \times 10^{-5}$ | 3.1× |
| Image peak | $3.31 \times 10^{-4}$ | $9.40 \times 10^{-5}$ | 3.5× |

(An earlier version of this README and of `RESULTS.md` gave $3.5 \times 10^{-5}$ vs $1.7 \times 10^{-5}$ for the RMS, from a sample of 25 scans per set; the table above uses every scan.)

We estimate a scan-level scale factor from the always-sampled central 4% of k-space columns, using only measured data: $r_{scan}$ is the median over the scan's slices of the RMS of those columns, $r_{ref} = 3.56 \times 10^{-4}$ is the median over 40 knee training scans, and $s = r_{ref} / r_{scan}$. The input is multiplied by $s$ before the network and the output divided by $s$ after it. For brain the median $s$ is 4.3 (range 1.1–18); knee training scans vary too ($s$ = 0.29–4.8). Note that the 40 reference scans are brighter than the median knee training scan, so $r_{ref}$ is not the knee-training median.

### 3. Data consistency

Without data consistency, the network can modify k-space locations that were already measured. We apply data consistency so measured values are retained and network predictions are used at missing locations. `analysis/verify_dc.py` checks this on 4 knee test and 4 brain scans (equispaced R = 4 and random R = 8):

- With data consistency (retrained models), every measured value equals the scanner's value to float32 round-off: the change in the network's log-scaled representation is exactly 0, and the largest error of the complex k-space is at most $1.4 \times 10^{-7}$ of the slice's largest $|k|$ (404 slices per model).
- Without data consistency (the original Q3 models, as in the authors' code), the networks change the measured lines by 4–8% on knee and 16–52% on brain (median slice).

### 4. Retraining with both modifications

We first evaluated original checkpoints with the fixes applied at test time. We then retrained Baseline and MA-RECON with both normalisation and data consistency incorporated into the pipeline. This distinguishes applying fixes to existing checkpoints from training models under the modified pipeline.

### 5. Scale test

A scale test (`python -m marecon.scale_check`) used 12 knee test slices from 6 scans. Input k-space was multiplied by $s$ = 0.2, 0.4 and 2.5, and the change in each model's predicted correction was measured. The Baseline's correction changed by only 0.2–0.4%, while MA-RECON's changed by 68–188%, close to the 60–150% of exact proportional scaling (`analysis/out/scale_check.txt`). This supports the interpretation that InstanceNorm makes the Baseline's correction insensitive to input scale, while MA-RECON's correction follows the signal. It is a small diagnostic experiment, not a large-sample result.

## Results

All values below are recomputed from the per-scan CSVs in `runs/` by `analysis/results_tables.py` and `analysis/paired_stats.py`; the full tables are in [RESULTS.md](RESULTS.md) and `analysis/out/`.

### Original Q3 reproduction

- On knee, Fixed, Baseline, and MA-RECON are within 0.2 dB of each other in every setting.
- On unseen brain data, MA-RECON beats Baseline by approximately **2.4–3.0 dB PSNR** across the four evaluated settings.
- However, zero-filled reconstruction is better than all three original neural models on brain (Fixed and Baseline lose 2.7–4.9 dB to it, MA-RECON 0.0–2.5 dB).

Thus, MA-RECON's relative advantage over Baseline does not mean that the original MA-RECON reconstruction beats the no-network reference on brain.

### After test-time fixes

Signal-strength normalisation produces the largest improvement for the original Baseline on brain (+3.2 to +5.1 dB). Data consistency alone helps less (+0.4 to +1.9 dB across all models). Applying both fixes at test time substantially reduces the brain performance gap between MA-RECON and Baseline (mean over the four brain settings, PSNR minus zero-filling: Baseline −3.86 → +0.24 dB, MA-RECON −1.23 → +0.30 dB). These test-time changes can slightly reduce knee performance (by up to 0.55 dB) because the original models were trained without them.

### After retraining with both fixes

- Both retrained models beat zero-filled reconstruction in PSNR in all four brain settings (+0.17 to +0.59 dB).
- MA-RECON and Baseline are within approximately **0.04 dB** on brain.
- MA-RECON retains a small advantage on knee, approximately **0.02–0.14 dB** in the reported comparisons.
- Brain SSIM remains at or slightly below zero-filled in several settings.

**Main takeaway:** The results suggest that much of MA-RECON's observed cross-anatomy advantage in this experimental setup is associated with robustness to signal-strength differences. After signal-strength normalisation and data consistency are incorporated and the models are retrained, the Baseline performs nearly as well as MA-RECON on brain.

This is an interpretation supported by the experiments, not a universal claim that mask awareness is unnecessary.

## Limitations

- Most results use a single training run per model. Small differences may change across random seeds. The paired t-tests in `analysis/paired_stats.py` cover scan-to-scan variation only, not run-to-run variation.
- Training is limited to 10 epochs and 275 knee scans, compared with 200 epochs and 973 scans in the paper.
- The loss differs from the original paper: image-domain L1 instead of L1 on log-k-space.
- The brain test set differs from the paper's 1,000-slice brain evaluation.
- No pathology-region evaluation using fastMRI+ annotations was performed.
- The scale test uses only 12 slices from 6 scans; the data-consistency check uses 4 knee and 4 brain scans.
- No comparison with E2E VarNet or classical compressed-sensing methods was conducted.
- The related-work search was preliminary; novelty claims should be made cautiously.

## Repository structure

```text
.
├── marecon/                      # the method (package)
│   ├── data.py                   # data loading, masks (make_mask), log scaling, normalisation (norm_setup)
│   ├── train.py                  # training (--norm scan, --dc for the retrained models)
│   ├── evaluate.py               # evaluation, writes runs/<model>/eval_*.csv and results*.csv
│   ├── metrics.py                # reconstruct(): x s -> network -> / s -> DC; PSNR, SSIM
│   ├── pd_recon_models.py        # the authors' model file (PD_Recon), unchanged
│   └── scale_check.py            # input-scale diagnostic (scale test)
├── analysis/                     # NEW: reproducibility scripts for every number in the presentation
│   ├── results_tables.py         # PSNR / SSIM tables, Q4 stages, test-time fixes, training time
│   ├── paired_stats.py           # per-scan paired MA-RECON - Baseline tests (mean, SE, win share, p)
│   ├── signal_strength.py        # knee / brain signal strength, r_ref, s
│   ├── verify_dc.py              # data consistency keeps the measured lines
│   ├── check_against_pd_recon.py # model file, masks and DC status vs the authors' code
│   ├── loss_smoke_table.py       # loss comparison from runs_smoke/
│   └── out/                      # outputs of all of the above (.txt and .json), and scale_check.txt
├── presentation/
│   ├── MA-RECON_presentation_SP_v3.pptx / .pdf   # the presentation (final version)
│   ├── MA-RECON_presentation_SP_revised.pptx     # its input (the team's revised deck)
│   ├── revise_deck_v3.py         # builds v3 from the revised deck; every number read from analysis/out
│   ├── make_figures.py           # image panels + fig/figure_numbers.json (needs data + checkpoints)
│   ├── make_sp_figures.py        # signal-processing panels + fig/sp_numbers.json (needs data + checkpoints)
│   ├── build_deck.py, build_deck_sp.py           # earlier deck builders (kept for reference)
│   └── fig/                      # every picture used on the slides, and their numbers (.json)
├── runs/                         # per-model results: config.json, history.csv, eval_*.csv, results*.csv, logs
├── runs_smoke/                   # short test runs (loss comparison, DC smoke test)
├── cloud_get_data.py, cloud_make_compact.py, kaggle_cell_setup.py, make_kaggle_cell.py, get_local_sample.sh
├── run_experiments.sh            # Q3: train + evaluate Fixed, Baseline, MA-RECON
├── run_q4.sh                     # Q4: test-time fixes
├── run_q4_train.sh               # Q4: retrain with both fixes
├── RESULTS.md                    # full result tables and discussion
├── CHANGES.md                    # what changed in this version, and the slide-by-slide claim audit
├── requirements.txt
└── README.md
```

Not included: the fastMRI data (its licence forbids redistribution), the model checkpoints (`runs/*/best.pt`, `last.pt`; 30–60 MB each, recreated by the training scripts), and the authors' PD_Recon code (clone it, see below).

## Reproducing the experiments

All commands run from the repository root. Python 3.13 with the packages in `requirements.txt` (PyTorch with CUDA for training). On Windows, Git Bash runs the `.sh` scripts; they take `[data_root] [python]` arguments (defaults `data_compact` and `.venv/Scripts/python`).

### A. Without the data: recompute every table, test and slide number from the included results

These need only the CSV / JSON files in `runs/` and `runs_smoke/`:

```bash
python -m analysis.results_tables     # Q3 / Q4 / retrained tables, test-time fixes, training time
python -m analysis.paired_stats       # per-scan paired tests (slide 20)
python -m analysis.loss_smoke_table   # loss comparison (slide 12)
```

With a clone of the authors' code (no data needed):

```bash
git clone https://github.com/nitzanavidan/PD_Recon
python -m analysis.check_against_pd_recon --pd_recon PD_Recon
```

### B. With the data: the experiments

1. Obtain fastMRI through its official access process (knee single-coil train and val, brain multi-coil val batch 0). Put the signed download lines in a notebook secret / `links.txt`; never commit them.
2. Download and preprocess (Kaggle or Colab): run `cloud_get_data.py`, then `cloud_make_compact.py`. Copy the resulting compact files to `data_compact/` with the subfolders `knee_train/`, `knee_val/` and `brain/`.
3. Train and evaluate:

```bash
bash run_experiments.sh      # Q3: Fixed, Baseline, MA-RECON (about 1-1.5 h per model on an RTX 3050 Laptop)
bash run_q4.sh               # Q4: test-time fixes on the Q3 checkpoints
bash run_q4_train.sh         # Q4: retrain Baseline and MA-RECON with normalisation + DC
python -m marecon.scale_check --data_root data_compact
```

4. Analyses that need the data and checkpoints:

```bash
python -m analysis.signal_strength --data_root data_compact
python -m analysis.verify_dc --data_root data_compact
```

5. Figures and presentation:

```bash
PYTHONPATH=. python presentation/make_figures.py
PYTHONPATH=. python presentation/make_sp_figures.py
python presentation/revise_deck_v3.py presentation/MA-RECON_presentation_SP_revised.pptx presentation/MA-RECON_presentation_SP_v3.pptx
```

`revise_deck_v3.py` needs `python-pptx` (and `qrcode` only if `presentation/fig/qr_github.png` is missing). The PDF was exported from PowerPoint.

Training is not bit-for-bit deterministic on GPU, so retrained models can differ slightly from the included results; part A always reproduces the included numbers exactly.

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
| **Undersampling** | Measuring only a subset of available k-space locations or lines. |
| **Acceleration factor ($R$)** | Describes the reduction in acquired samples; this project evaluates $R = 4$ and $R = 8$. |
| **Sampling mask ($M$)** | Binary indicator of measured and missing k-space locations. |
| **Zero-filled reconstruction** | Reconstruction after setting unmeasured k-space values to zero. |
| **Data consistency (DC)** | Enforcing that measured k-space values remain unchanged. |
| **Signal strength ($r$), scale factor ($s$)** | RMS of a scan's k-space; $s = r_{ref} / r_{scan}$ brings a scan to the knee reference level. |
| **PSNR** | Peak signal-to-noise ratio, reported in decibels. |
| **SSIM** | Structural similarity index. |
| **Distribution shift** | Difference between training and test data; here, knee training data versus brain test data. |
| **Instance normalisation** | Feature-normalisation operation that can reduce sensitivity to overall feature scale. |

## Acknowledgements

This project reproduces and analyses the MA-RECON method by N. Avidan and M. Freiman. We acknowledge the fastMRI initiative and its contributors for providing the MRI data used in this research.
