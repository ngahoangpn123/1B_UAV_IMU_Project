# Team 1B: advanced dataset internal validation — 18 December 2026

Source: adv.zip, Google Drive ID 1Qqs52R8kqFDaqZH8joK5_oOATjALIWY5.
ZIP SHA-256: c8665b6735d403903257baac654863067bd7aa0e54df1875924ec430260ef92e.
38 NPZ files / 19 pairs; 1,966,152 samples, 983.0665 s combined, fs = 2000 Hz.
All three variants evaluated for each case (57 runs, 114 metric rows).

Frozen Team 1B Hybrid was used unchanged: Q=30, H=3, causal Butterworth order 2,
110 Hz on both sensors. Normal uses supplied motor speed; degraded uses the
existing 2 ms delay + 1% Gaussian perturbation (seed 0). B1 is the shared
reference (gyro 100 Hz and accel 50 Hz, order 2).
Algorithm source: archived 1B_UAV_IMU_Project-hybrid-final.zip.
core.py SHA-256: 8358a164ca6b259a207436f8b4f0424988604d4242f6ee959beee184c4eaf732
hybrid.py SHA-256: 101794a73eff0034c11d7fd47956f423eb17dc06c4099e80c17cd49da7805270

Official scorer commit 594a81c991d2c98b3048a2bc98f2747d5c3a8308, Interface 0.2.4.
Scoring uses the exact score.py and metrics.py retrieved from that commit's
GitHub file views; a minimal local project.yaml supplies interface_version
0.2.4. The upstream _score_one function was used directly to avoid incorrectly
aggregating these datasets as COMMON. No metric expression was changed.
score.py SHA-256: cdc1adb79e60c7a880f9053eb31ad6ae030f116012e0be093e587717e051e18d
metrics.py SHA-256: b90bbf2c0edec94d0b88a9bec2a373f1fa8d9b78bb014982191e4cc49506d1d1

All 19 pairs lack meta.case and meta.group. Report these as internal advanced
validation only, not formal COMMON ranking or blind cross-test. No parameters
were tuned on this run. For later official exchange, the generator owner should
supply the agreed metadata. Some names do not reflect actual duration or
challenge level: long_180s is 170 s, max_300s is 256.6665 s; use timestamps and
metadata as authoritative. The 90s case has challenge_level=mild; long_180s
has challenge_level=medium.

Gyro gate: B1 19/19, Hybrid 19/19, Hybrid_degraded 19/19. Undefined M2 is n/a,
not zero. Accelerometer results are reported separately, not ranked.
All output shapes, metadata and paired measurement identities were validated.

Files: detailed all-sensor M0–M3; wide gyro summary including B1 comparison;
data/output validation. CSV preserves full numeric precision.


## Figures
The figures/ directory contains 24 PNGs:
- 19 individual case dashboards: one-second gyro-x time series, full-record
  gyro-x PSD, zoomed comparison without raw, and the gyro M2/M3 gate.
- Four all-case metric comparisons (M0, M1, M2, M3).
- tradeoff_all_cases.png: M2 versus M3 relative to each case's B1 threshold.
  M2 not applicable is shown in a separate panel.

The gyro-x plots illustrate one channel only; the official gyro metrics use
all three axes. For visualization only, an additional B0 raw-gyro reference
was computed with the same upstream metric function and is stored separately.
The original 114 metric rows and their CSV files are unchanged. Missing or
undefined measurements are not interpreted as zero. No filter was rerun
or tuned to produce these figures. Filtered NPZ files are not included.
