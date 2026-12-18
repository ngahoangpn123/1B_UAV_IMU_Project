# Evaluator and validator — Team 1B

Interface 0.2.4 (0.2.3 submission metadata is also accepted).
This directory contains the local interface validator and a CLI adapter to the
**unchanged official Team-01 scorer**. It does not redefine the shared metrics.
Ground truth is read only for evaluation, never by the filtering algorithm.

## Metrics

Let e = filtered − true. LP80 is a fourth-order, zero-phase Butterworth
low-pass at 80 Hz, applied to the whole record for scoring only. Discard
the first and last 0.5 s.

| Metric | Definition | Unit | Preference |
| --- | --- | --- | --- |
| M0 | Mean of e per axis after trimming; no LP80. The scalar is the signed axis mean. | gyro °/s; accel m/s² | Near zero |
| M1 | Filter e with LP80, trim, remove each axis mean and take the RMS pooled over samples and three axes. | gyro °/s; accel m/s² | Lower |
| M2 | Delay minimizing the RMS difference between LP80(filtered)(t) and LP80(true)(t−τ) over 0–20 ms; parabolic refinement. | ms | Lower |
| M3 | 10 log10(P_filtered / P_measured), powers pooled across axes in 100 Hz to min(1000 Hz, 0.9 fs/2). | dB | More negative |

M2 is not applicable when trimmed, mean-removed LP80 truth RMS is below
0.5 °/s (gyro) or 0.02 m/s² (accel). A blank M2 must not be interpreted as
zero delay. A record must be long enough for LP80 and trimming; the relevant
frequency band must exist at the supplied sampling rate, with measurable
reference power. The official scorer determines metric validity and numerical
edge cases. The local validator checks the file contract, not metric validity.

**Shared gyro gate:** on each COMMON case, M3 <= B1 M3 and M2 <= 3 ms
where defined. Eligible methods are ranked by mean gyro M1 over the four COMMON
cases. Accelerometer and advanced data are reported separately, not officially
ranked. Degraded RPM is reported, not ranked. Do not treat an advanced case
as COMMON: label advanced cases using the agreed metadata and split.

References: shared-baseline dated 2026-12-16; [Team-01 scorer at the pinned revision](https://github.com/dkvippro2k5/uav-imu/tree/594a81c991d2c98b3048a2bc98f2747d5c3a8308/src/evaluator).

## Installation

From the Team 1B repository root (Python 3.10+; Git installed):

```bash
python -m pip install -r requirements.txt
python -m pip install pandas
git clone https://github.com/dkvippro2k5/uav-imu.git ../official-uav-scorer
git -C ../official-uav-scorer checkout 594a81c991d2c98b3048a2bc98f2747d5c3a8308
```

Keep the official scorer checkout clean. If it has its own requirements file,
install those dependencies as well. The evaluator checks the exact revision
and runs the upstream CLI in a separate Python process to avoid importing
Team 1B's local src package instead of the upstream src package.

## Run

Using a directory of already generated paired NPZ files:

```bash
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B-hybrid --config configs/algorithm/hybrid_rpm.json
python -m src.evaluator.validator --data data/baseline --submission submissions/1B-hybrid
python -m src.evaluator.evaluator --data data/baseline --submission submissions/1B-hybrid --scorer-root ../official-uav-scorer --out reports/hybrid_scores.csv
```

Change data and submission directories consistently for advanced data, B0,
B1, B3 or Hybrid_degraded. Keep separate submission and CSV directories per
method. Output names must match the input stems and meta.case directory
layout. The scorer reads fs from the input metadata, not a fixed 2000 Hz.

## Validity and error handling

The validator checks paired files, sample count, dimensions, real numeric
arrays, finite IMU/truth/filter output, uniform time grid, truth alignment
when supplied, the shared measurement decomposition, and submission metadata.
NaN in RPM telemetry can represent missing telemetry in advanced input; this
does not guarantee that the frozen filter supports it. Infinity is invalid.
The frozen Team 1B core requires finite RPM input.

Invalid data, missing files, a wrong scorer revision, subprocess failure or
official CSV error rows produce a nonzero exit code. The adapter checks that
the CSV contains one gyro and one accel row per case and writes the output
only after successful scoring. A valid score with eligible=no is a performance
failure, not a program error. Blank M2 and blank eligibility (e.g. accel) must
remain as reported. No scores are fabricated if the external scorer is absent.

## Example result (archived, not a new execution)

From artifacts/Team1B_Common_Hybrid_Validation.csv, COMMON circle, gyro:

| Method | M0 (°/s) | M1 (°/s) | M2 (ms) | M3 (dB) | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| Hybrid | -0.002082 | 0.083499 | 2.320210 | -43.283869 | yes |

See the [Algorithm report](../../docs/ALGORITHM_Hybrid_Report_Completed.md)
and [archived COMMON scores](../../artifacts/Team1B_Common_Hybrid_Validation.csv).

Run local tests: `python -m unittest discover -s tests -p test_local_evaluator.py -v`.
The adapter tests use a mock scorer CLI, not a replacement scientific metric.
