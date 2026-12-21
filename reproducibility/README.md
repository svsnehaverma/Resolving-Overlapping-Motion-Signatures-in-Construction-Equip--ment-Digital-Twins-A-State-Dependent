# Aquila | Reproduce the field-study results

Companion to **Resolving Overlapping Motion Signatures in Construction Equipment Digital Twins: A State-Dependent Hierarchical Inference Approach** (Sneha Verma, Xiang Xie, Wahib Saif, Kay Rogage and Mohamad Kassem).

- [Interactive dashboard (recorded field-data replay)](https://svsnehaverma.github.io/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/)
- [Versioned experimental dataset and documentation](https://github.com/svsnehaverma/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/releases/tag/data-v1.0.0)
- [Download dataset ZIP](https://github.com/svsnehaverma/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/releases/download/data-v1.0.0/Aquila_Public_Dataset.zip)
- [Reproduction script](reproduce.py) · [Verified numerical results](results/summary.json) · [Benchmarks](results/benchmark.csv)

## What this package reproduces

The code is a portable adaptation of the final publication-grade validation and supplementary causal-replay analyses, using the original-resolution public relative-time sensor exports. Round 1 calibrates the classifier; Round 2 is a separate evaluation session on the same Komatsu PC360LCi-11 excavator. The 30 s window and 15 s step were selected in an exploratory analysis, not in a nested independent tuning study.

| Method / evaluation | Windows (Round 2) | Accuracy | Balanced accuracy | Macro-F1 |
|---|---:|---:|---:|---:|
| Single-stage fusion K-Means, stable-state | 122 | 0.811 | 0.618 | 0.578 |
| Archived hierarchical classifier, stable-state | 122 | 0.877 | 0.909 | 0.861 |
| Gated random forest, stable-state | 122 | 0.869 | 0.903 | 0.854 |
| Archived hierarchy, causal replay | 124 | 0.863 | 0.898 | 0.851 |

The final hierarchy's stable-state F1 scores are 0.811 (off), 0.845 (idle) and 0.927 (working). The working-time ratio is estimated as 58.0% rather than 48.6% (+9.4 percentage points); the causal replay estimates 55.9% rather than 48.6% (+7.3 percentage points). The different eligibility rules mean the stable and causal cohorts are not identical.

## Run the analysis

Tested with Python 3.12.16 and the exact dependencies listed in [requirements.txt](requirements.txt).

```bash
git clone https://github.com/svsnehaverma/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites.git
cd AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/reproducibility
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

# Quick check from archived window features (no external download needed):
python reproduce.py --output results_feature

# Full reproduction from original-resolution sensor exports:
# Download the ZIP above and extract it. Point to the directory containing
# reference_intervals.csv and the ten recording folders.
python reproduce.py --data-dir /path/to/Aquila_Public_Dataset --output results_full --bootstrap
```

On Windows, activate the virtual environment with `.venv\Scripts\activate` instead.

The full run regenerates the sensor features, predictions, metrics, benchmark comparison, threshold sensitivity, duration estimates, nearest-timestamp synchronisation statistics, and optional stratified and within-episode moving-block bootstrap confidence intervals (2,000 resamples each). It verifies the archived window identities, both stable prediction sequences, the threshold, and all 124 eligible causal predictions, not just rounded aggregate scores. The reference tables serve as regression-test targets; the held-out labels do not train the classifier. Running without the dataset verifies the stable classifier and benchmarks from the included features, not raw-sensor preprocessing or causal replay.

## Method and data provenance

1. Use the complete Round-1 and recovered Round-2 recordings listed in the public dataset manifest. Relative time is anchored to the first reference interval to preserve the archived resampling-grid phase. World-frame acceleration and angular velocity are retained at their original recorded resolution.
2. Stable-state evaluation: remove duplicate timestamps, resample at 10 Hz, interpolate short gaps (up to five bins in each direction), calculate vector magnitudes, and perform fourth-order 0.2–3 Hz zero-phase Butterworth bandpass filtering **within annotated intervals**. Extract 30 s windows sampled every 15 s. Each modality has seven filtered magnitude statistics; the off gate uses the unfiltered gyroscope median.
3. Calibration: use Round-1 data to fit a standard scaler and a three-centroid K-Means model. Assign clusters to states using the Round-1 contingency table and Hungarian assignment. Choose the raw gyroscope threshold by maximising off-versus-idle balanced accuracy on Round 1. The archived threshold is 0.345921768209247 rad/s.
4. Inference: apply the frozen off gate first. For non-off predictions, use the three-centroid fusion mapping; if that mapping yields off, use the cluster's calibrated idle/working fallback. This is the archived B7 model, not the separate two-centroid K-Means benchmark (B5).
5. Continuous causal replay: construct windows without cutting sensor signals at reference boundaries, carry only past samples forward for short gaps, apply causal second-order-section filtering, and make decisions every 15 s after a 30 s window. Score against the majority reference state only after prediction; travel and unlabelled windows are excluded from the three-class metrics.

## Files

- `reproduce.py`: complete portable analysis entry point; no absolute field timestamps, exact GPS or local paths required.
- `reference/round1_features.csv`: 140 archived calibration windows.
- `reference/round2_predictions.csv`: 122 archived stable validation windows with baseline and hierarchy predictions.
- `reference/round2_causal_eligible.csv`: 124 archived eligible causal predictions.
- `results/`: concise verified outputs; all times in the reference files are relative milliseconds. In `duration_estimates.csv`, state durations are minutes; the special `working_ratio` row is dimensionless (0–1).
- `requirements.txt`: pinned direct dependencies.
- [Dataset manifest and exporter](https://github.com/svsnehaverma/AQUILA-AI-Powered-Digital-Twin-for-Construction-Sites/releases/tag/data-v1.0.0): recording roles, access, anonymisation and exclusions.

The full-data verification produced maximum absolute feature differences of 2.32e-9 and 5.59e-10 from the archived Round-1 and Round-2 tables respectively (floating-point differences); every stable baseline/hierarchy and eligible causal prediction matched exactly. Timestamp matching reproduced 96,919 of 97,023 unique accelerometer timestamps (99.89%), median 0 ms, maximum 46 ms using the archived 100 ms nearest-match tolerance.

## Scope and limitations

Stable-state results intentionally use labelled intervals and offline zero-phase filtering; they are not a deployment latency or online-performance measurement. The causal replay is the complementary past-only analysis, but it is not a live hardware/cloud experiment. The held-out session is on one excavator, and the window choice was exploratory. The overlapping windows and small number of episodes limit uncertainty estimates and generalisation. Recorded GPS offsets and timestamps were de-identified; precise GPS, absolute sample timestamps, and unclassified recovery rows are not redistributed. This package reproduces the main classification, causal, benchmark and selected supplementary analyses, not every historical experiment, original smartphone/cloud application, exact GPS analysis or physical end-to-end latency measurement.

Please cite the accompanying manuscript and the versioned repository when using these materials. Publication citation and reuse licensing can be updated once agreed by the research team.
