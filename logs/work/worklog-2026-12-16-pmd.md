# Work log — 2026-12-16

- Person: Phạm Minh Đức
- Duration: ~4 hours
- Objective: Test `A4_Harmonic_LMS` and `A4_Harmonic_NLMS` on the 5 team scenarios (`seed = 5`).

## What was tried

- Ran initial LMS/NLMS on raw IMU input, then added a causal 60 Hz Butterworth high-pass filter on both `x` and the 1x/2x/3x rotor reference `R` in the weight update loop so flight motion and gravity do not distort weights.
- Tested both methods on normal and degraded RPM (2 ms delay + 1% noise) with prefix causality checks.
- Swept `mu`, `fc_hp` (including no HPF), and harmonics (`1`, `1+2`, `1+2+3`).
- Pushed code, CSVs, plots, and summary notes to branch `a4-harmonic-lms-nlms`.

## Results

- All 5 scenarios passed causality and Team-01 scorer (`0.2.4`):
  - `A4_Harmonic_LMS` (`mu=0.014`): gyro `M1 = 0.0706 °/s`, `M2 = 0.000 ms`, `M3 = -27.50 dB` (degraded: `M1 = 0.0767`, `M3 = -24.43 dB`).
  - `A4_Harmonic_NLMS` (`mu=0.18`): gyro `M1 = 0.0708 °/s`, `M2 = 0.000 ms`, `M3 = -27.87 dB` (degraded: `M1 = 0.0769`, `M3 = -24.84 dB`).
- Removing HPF increased `M1` to `~1.8 °/s`; using only 1st harmonic failed `M3 <= B1`.

## Problems or errors

- Both methods rely on `motor_speed` phase accuracy and cannot remove vibration unrelated to rotor RPM.

## Next decision

- Share results for team comparison and help wrap up repo docs on `main`.
