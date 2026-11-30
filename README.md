# Reproducing and Stress-Testing MA-RECON

### Mask-Aware Deep Learning for Fast MRI k-Space Interpolation

**Course:** AI31203 --- Signal Processing Foundations for AI and ML\
**Institution:** IIT Kharagpur\
**Project:** Mini-project / paper reproduction and empirical analysis

This project reproduces and stress-tests **MA-RECON**, a mask-aware
deep-learning method for accelerated MRI k-space interpolation. We
compare it with U-Net baselines and zero-filled reconstruction, then
investigate why knee-trained models struggle on unseen brain MRI data.

> **Scope:** We simulate undersampling from existing fully sampled MRI
> data. We did not control an MRI scanner or acquire new scans.

## Overview

MRI scanners acquire measurements in **k-space**, the spatial-frequency
representation of an image. Acquiring all k-space lines takes time.
Accelerated MRI measures only a subset of those lines, reducing
acquisition time but producing aliasing artifacts in a zero-filled
reconstruction.

MA-RECON supplies the undersampling mask as an additional input channel
to a U-Net. The mask indicates which k-space locations were measured and
which were omitted.

Project goals:

1.  Reimplement Fixed, Baseline, and MA-RECON.
2.  Evaluate them on knee data and unseen brain data.
3.  Include zero-filled reconstruction as a no-network reference.
4.  Investigate the cross-anatomy performance gap.
5.  Test scan-level signal-strength normalisation and data consistency.
6.  Retrain Baseline and MA-RECON with both modifications incorporated.

## Background: k-space and undersampling

Let (x) be the fully sampled image, (`\mathcal{F}`{=tex}) the
two-dimensional Fourier transform, (k=`\mathcal{F}`{=tex}(x)) the fully
sampled k-space, and (M) a binary sampling mask.

The simulated undersampling operation is:

\[ k\_{us}=M`\odot `{=tex}k \]

Here, (M=1) denotes a measured location and (M=0) a missing location.
The operator (`\odot`{=tex}) is element-wise multiplication.

Zero-filled reconstruction sets missing k-space locations to zero,
applies the inverse Fourier transform, and takes the magnitude:

\[
x\_{ZF}=`\left`{=tex}\|`\mathcal{F}`{=tex}\^{-1}(M`\odot `{=tex}k)`\right`{=tex}\|
\]

The project evaluates acceleration factors (R=4) and (R=8).

## Reconstruction approaches

Zero-filled reconstruction is **not a neural network**; it is the
no-network reference.

  -----------------------------------------------------------------------
  Approach                Input / information     Description
  ----------------------- ----------------------- -----------------------
  **Zero-filled (ZF)**    Undersampled k-space    Sets missing k-space
                          and mask                values to zero, then
                                                  applies inverse FFT.

  **Fixed**               Real and imaginary      U-Net trained using one
                          k-space channels        fixed equispaced
                                                  sampling mask.

  **Baseline**            Real and imaginary      U-Net trained using
                          k-space channels        equispaced masks with
                                                  changing random
                                                  offsets. No mask
                                                  channel is supplied.

  **MA-RECON**            Real, imaginary, and    U-Net receives the
                          mask channels           sampling mask as a
                                                  third input channel and
                                                  predicts a residual
                                                  correction.
  -----------------------------------------------------------------------

Complex k-space is represented using separate real and imaginary
channels.

The Baseline predicts k-space from two channels:

\[
`\hat{k}`{=tex}=f\_{`\theta`{=tex}}(`\operatorname{Re}`{=tex}(k\_{us}),`\operatorname{Im}`{=tex}(k\_{us}))
\]

MA-RECON receives the additional mask channel and uses residual
learning:

\[
`\hat{k}`{=tex}=k\_{us}+f\_{`\theta`{=tex}}(`\operatorname{Re}`{=tex}(k\_{us}),`\operatorname{Im}`{=tex}(k\_{us}),M)
\]

The network predicts a residual correction, not the final magnitude MRI
image.

### Data consistency

A network prediction does not automatically guarantee that measured
k-space values remain unchanged. Data consistency explicitly restores
measured values:

\[ k\_{DC}=M`\odot `{=tex}k\_{us}+(1-M)`\odot `{=tex}k\_{pred} \]

-   At measured locations ((M=1)), retain the original measured values.
-   At missing locations ((M=0)), use the network predictions.

Providing the mask as an MA-RECON input channel does not itself enforce
data consistency.

## Sampling masks

The experiments use:

-   **Fixed equispaced mask:** one fixed equispaced pattern, used to
    train Fixed.
-   **Equispaced mask with changing offset:** varying offsets, used to
    train Baseline and MA-RECON.
-   **Random mask:** used as an evaluation sampling pattern.

Masks are one-dimensional along the column (phase-encode) direction. The
reported mask settings use an 8% fully sampled centre for (R=4) and a 4%
centre for (R=8).

## Project pipeline

1.  Start with fully sampled MRI data.
2.  Prepare the image and corresponding fully sampled k-space.
3.  Generate an undersampling mask.
4.  Apply the mask to simulate accelerated acquisition.
5.  Compute the zero-filled reference.
6.  Feed undersampled k-space to the selected U-Net approach.
7.  In the modified experiments, apply scan-level signal-strength
    normalisation and data consistency.
8.  Apply inverse FFT and magnitude conversion.
9.  Evaluate using PSNR and SSIM.

These are simulated undersampling experiments using existing fully
sampled data, not measurements collected by a scanner during this
project.

## Dataset and experimental setup

The project uses the **fastMRI** dataset.

  Split             Data                                   Use
  ----------------- -------------------------------------- ---------------------------
  Knee training     275 single-coil scans (9,770 slices)   Training
  Knee validation   40 scans                               Checkpoint selection
  Knee test         58 scans (2,054 slices)                Evaluation
  Brain test        86 scans (1,366 slices)                Unseen-anatomy evaluation

Brain data is not used for training. The brain test data comes from
multi-coil MRI and is coil-combined as described in the project
implementation/report.

### Training configuration

-   Architecture: U-Net-based reconstruction models.
-   Optimiser: RMSprop.
-   Learning rate: (10\^{-3}), reduced by a factor of 10 after epoch 8.
-   Epochs: 10.
-   Batch size: 4.
-   Precision: mixed precision.
-   Hardware: NVIDIA RTX 3050 Laptop GPU.
-   Checkpoint selection: best validation PSNR.

### Evaluation metrics

-   **PSNR (dB):** peak signal-to-noise ratio; higher is better.
-   **SSIM:** structural similarity; higher is better.

Metrics are computed per scan and then averaged over scans.

### Deviations from the original paper

This is a resource-constrained reproduction, not an exact replication.

  -----------------------------------------------------------------------
  Setting                 Original paper          This project
  ----------------------- ----------------------- -----------------------
  Training data           973 knee scans (34,742  275 scans (9,770
                          slices)                 slices)

  Training duration       200 epochs              10 epochs

  Hardware                Two NVIDIA A100 GPUs    RTX 3050 Laptop GPU

  Loss                    L1 on log-k-space       L1 on magnitude image

  Learning rate           0.01, reduced after     0.001, reduced after
                          epoch 40                epoch 8
  -----------------------------------------------------------------------

The original paper's k-space loss collapsed to copying the input under
our limited training budget, so image-domain L1 was used. Absolute
metric values should therefore not be expected to match the paper
exactly.

## Our analysis and modifications

### 1. Zero-filled reference

The original paper does not report zero-filled values in the comparisons
used here. We include zero-filled reconstruction as a no-network
reference. In the original Q3 brain evaluation, none of the three neural
models beats zero-filled reconstruction.

### 2. Scan-level signal-strength normalisation

Brain k-space has lower signal strength than the knee training data. The
median k-space RMS reported in the project is:

  Data                       Median k-space RMS
  --------------- -----------------------------
  Knee training     (3.5`\times10`{=tex}\^{-5})
  Brain             (1.7`\times10`{=tex}\^{-5})

We estimate a scan-level scale factor from the always-sampled central 4%
of k-space columns, using only measured data. The input is scaled to a
reference knee signal level before model inference, and the scaling is
undone after reconstruction.

### 3. Data consistency

The authors' released implementation has its data-consistency operation
commented out. Without this hard constraint, the network can modify
k-space locations that were already measured. We apply data consistency
so measured values are retained and network predictions are used at
missing locations.

### 4. Retraining with both modifications

We first evaluated original checkpoints with the fixes applied at test
time. We then retrained Baseline and MA-RECON with both normalisation
and data consistency incorporated into the pipeline. This distinguishes
applying fixes to existing checkpoints from training models under the
modified pipeline.

### 5. Scale test

A scale test used 12 knee test slices from 6 scans. Input k-space was
multiplied by different scale factors, and the change in each model's
predicted correction was measured. The test supports the interpretation
that the Baseline's correction is relatively insensitive to overall
input scale, while MA-RECON's correction changes more proportionally
with signal scale. This is a small diagnostic experiment, not a
large-sample result.

## Results

### Original Q3 reproduction

-   On knee, Fixed, Baseline, and MA-RECON are close in performance.
-   On unseen brain data, MA-RECON beats Baseline by approximately
    **2.4--3.0 dB PSNR** across the four evaluated settings.
-   However, zero-filled reconstruction is better than all three
    original neural models on brain.

Thus, MA-RECON's relative advantage over Baseline does not mean that the
original MA-RECON reconstruction beats the no-network reference on
brain.

### After test-time fixes

Signal-strength normalisation produces the largest improvement for the
original Baseline on brain. Data consistency alone helps less. Applying
both fixes at test time substantially reduces the brain performance gap
between MA-RECON and Baseline. These test-time changes can slightly
reduce knee performance because the original models were trained without
them.

### After retraining with both fixes

-   Both retrained models beat zero-filled reconstruction in PSNR in all
    four brain settings.
-   MA-RECON and Baseline are within approximately **0.04 dB** on brain.
-   MA-RECON retains a small advantage on knee, approximately
    **0.02--0.14 dB** in the reported comparisons.
-   Brain SSIM remains at or slightly below zero-filled in several
    settings.

**Main takeaway:** The results suggest that much of MA-RECON's observed
cross-anatomy advantage in this experimental setup is associated with
robustness to signal-strength differences. After signal-strength
normalisation and data consistency are incorporated and the models are
retrained, the Baseline performs nearly as well as MA-RECON on brain.

This is an interpretation supported by the experiments, not a universal
claim that mask awareness is unnecessary.

## Limitations

-   Most results use a single training run per model. Small differences
    may change across random seeds.
-   Training is limited to 10 epochs and 275 knee scans, compared with
    200 epochs and 973 scans in the paper.
-   The loss differs from the original paper: image-domain L1 instead of
    L1 on log-k-space.
-   The brain test set differs from the paper's 1,000-slice brain
    evaluation.
-   No pathology-region evaluation using fastMRI+ annotations was
    performed.
-   The scale test uses only 12 slices from 6 scans.
-   No comparison with E2E VarNet or classical compressed-sensing
    methods was conducted.
-   The related-work search was preliminary; novelty claims should be
    made cautiously.

## Repository structure

The project report identifies these implementation files and scripts:

``` text
.
├── marecon/
│   ├── data.py                 # Data preparation, masks and transforms
│   ├── train.py                # Model training
│   ├── evaluate.py             # Evaluation and test-time modifications
│   ├── metrics.py              # Evaluation metrics
│   ├── pd_recon_models.py      # Model definitions / MA-RECON implementation
│   └── scale_check.py          # Input-scale diagnostic experiment
├── run_experiments.sh          # Original Q3 experiments
├── run_q4.sh                   # Q4 test-time fixes
├── run_q4_train.sh             # Retraining with both fixes
├── RESULTS.md                  # Experiment results
└── README.md
```

This is the logical structure described in the project report. Verify
the actual checkout before assuming every listed file or output
directory is present.

## Reproducing the experiments

The project report records these entry-point scripts:

``` bash
# Original Q3 experiments
bash run_experiments.sh

# Q4 test-time fixes
bash run_q4.sh

# Retraining with normalisation and data consistency
bash run_q4_train.sh
```

The scripts depend on the project's data configuration, environment, and
locally available fastMRI data. Review their arguments and paths before
running them.

The report does not specify a complete pinned dependency list or one
universal data-download command. Therefore:

1.  Use dependency versions specified by the actual repository files, if
    provided.
2.  Configure paths expected by the data-loading scripts.
3.  Obtain fastMRI data through its official access process and follow
    its terms.
4.  Do not commit raw MRI data, signed download URLs, credentials, or
    private configuration files.
5.  Run experiment scripts from the repository root.

For exact command-line options, inspect the corresponding script's help
output or source code.

## Data usage and privacy

The fastMRI data is intended for research and educational use under its
applicable data-use terms.

-   Do not redistribute the dataset or private download links.
-   Do not commit signed URLs (including files such as `links.txt`),
    credentials, or raw MRI scans.
-   Keep patient data out of public repositories and logs.
-   Follow the dataset's terms and delete local copies when required by
    those terms.

Required fastMRI acknowledgement:

> Data used in the preparation of this article were obtained from the
> NYU fastMRI Initiative database (fastmri.med.nyu.edu). As such, NYU
> fastMRI investigators provided data but did not participate in
> analysis or writing of this report.

## References

1.  N. Avidan and M. Freiman, "MA-RECON: Mask-aware deep-neural-network
    for robust fast MRI k-space interpolation," *Computer Methods and
    Programs in Biomedicine*, vol. 244, 2024, article 107942. DOI:
    [10.1016/j.cmpb.2023.107942](https://doi.org/10.1016/j.cmpb.2023.107942).
    Authors' code: [PD_Recon](https://github.com/nitzanavidan/PD_Recon).
2.  J. Zbontar et al., "fastMRI: An open dataset and benchmarks for
    accelerated MRI," arXiv:1811.08839.
    <https://arxiv.org/abs/1811.08839>.
3.  F. Knoll et al., "fastMRI: A publicly available raw k-space and
    DICOM dataset of knee images for accelerated MR image reconstruction
    using machine learning," *Radiology: Artificial Intelligence*, 2020,
    2(1), e190007. DOI:
    [10.1148/ryai.2020190007](https://doi.org/10.1148/ryai.2020190007).
4.  R. Zhao et al., "fastMRI+: Clinical pathology annotations for knee
    and brain fully sampled multi-coil MRI data," arXiv:2109.03812.
    <https://arxiv.org/abs/2109.03812>.
5.  V. Antun et al., "On instabilities of deep learning in image
    reconstruction and the potential costs of AI," *Proceedings of the
    National Academy of Sciences*, vol. 117, 2020, pp. 30088--30095.
6.  A. Sriram et al., "End-to-end variational networks for accelerated
    MRI reconstruction," MICCAI, 2020.
7.  M. Z. Darestani, J. Liu, and R. Heckel, "Test-time training can
    close the natural distribution shift performance gap in deep
    learning based compressed sensing," ICML, 2022.
    <https://arxiv.org/abs/2204.07204>.

## Glossary

  -----------------------------------------------------------------------
  Term                                Meaning
  ----------------------------------- -----------------------------------
  **k-space**                         Two-dimensional spatial-frequency
                                      representation of an MRI image.

  **Undersampling**                   Measuring only a subset of
                                      available k-space locations or
                                      lines.

  **Acceleration factor (R)**         Describes the reduction in acquired
                                      samples; this project evaluates R=4
                                      and R=8.

  **Sampling mask (M)**               Binary indicator of measured and
                                      missing k-space locations.

  **Zero-filled reconstruction**      Reconstruction after setting
                                      unmeasured k-space values to zero.

  **Data consistency (DC)**           Enforcing that measured k-space
                                      values remain unchanged.

  **PSNR**                            Peak signal-to-noise ratio,
                                      reported in decibels.

  **SSIM**                            Structural similarity index.

  **Distribution shift**              Difference between training and
                                      test data; here, knee training data
                                      versus brain test data.

  **Instance normalisation**          Feature-normalisation operation
                                      that can reduce sensitivity to
                                      overall feature scale.
  -----------------------------------------------------------------------

## Acknowledgements

This project reproduces and analyses the MA-RECON method by N. Avidan
and M. Freiman. We acknowledge the fastMRI initiative and its
contributors for providing the MRI data used in this research.
