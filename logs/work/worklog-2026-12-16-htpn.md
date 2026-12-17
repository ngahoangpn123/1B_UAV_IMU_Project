# Work log — 2026-12-16
- Person: Hoang Thi Phuong Nga
- Duration: Multiple research and implementation sessions
- Objective: Characterize UAV IMU vibration signals and develop an initial Dynamic Harmonic Notch IIR filtering method.

## What was tried

- Completed signal characterization using Welch PSD, RPM analysis, STFT harmonic tracking, and motion-vibration spectral overlap analysis.
- Compared per-motor RPM tracking with average RPM tracking; investigated center-frequency and swept-frequency masks.
- Formulated the filtering problem and selected Dynamic Harmonic Notch IIR with 4 motors and 3 harmonics per motor.
- Defined experimental baselines (B0, B1) and candidate notch configurations (Q = 10, 20, 30).
- Implemented an initial second-order IIR notch biquad and conducted a fixed-frequency test.

## Results

- Per-motor RPM tracking performed better than average RPM tracking, particularly in the Demo scenario.
- Swept-frequency masks improved vibration coverage but significantly increased frequency-band coverage; therefore, center-frequency tracking was retained as the initial approach.
- Fixed-frequency notch test passed all 3 checks:
  - Motion gain at 30 Hz: 1.0111.
  - Vibration attenuation at 150 Hz: approximately 284.7 dB.
  - No NaN/Inf values.
- Initial implementation structure created under `team_baseline/filters/` and `team_baseline/experiments/`.

## Problems or errors

- Fixed-frequency testing does not represent real motor RPM variation.
- Dynamic IIR coefficient updates may introduce transient effects and require further validation.
- The current implementation has not yet been tested with real UAV input data or the official evaluation interface.

## Next decision

- Complete the dynamic notch test with a frequency sweep from 145 to 155 Hz.
- Evaluate motion preservation, residual vibration, and numerical stability.
- If the single dynamic notch performs correctly, proceed to cascade implementation for 4 motors and 3 harmonics, followed by interface integration and experiments with Q = 10, 20, 30.
