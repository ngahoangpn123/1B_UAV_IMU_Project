# Work log — 2026-12-16

- Person: Phạm Minh Đức (202512829, wowie1012)
- Duration: 1 day (implementation, benchmark, and parameter sweep)
- Objective: Implement, benchmark, and parameter-sweep adaptive filtering candidates (`A4_Harmonic_LMS` and `A4_Harmonic_NLMS`) on the 5 shared custom trajectories (`seed = 5`, Interface `0.2.4`).

## What was tried

- Implemented causal `A4_Harmonic_LMS` and `A4_Harmonic_NLMS` in the team benchmark notebooks using `UAV-IMU-COMMON` (`c470593`) and Team-01's official scorer (`eb2f95a`, Interface `0.2.4`).
- Upgraded from initial raw-error / 2-harmonic versions (which suffered from low-frequency motion and gravity leakage into adaptive weights) to a joint 24-feature harmonic basis (`1x, 2x, 3x` rotor phase via causal integration `np.cumsum(motor, axis=0) / fs`) paired with a matched causal 2nd-order Butterworth high-pass filter (`fc_hp = 60 Hz`) on both `x` and `R` inside the weight-update loop.
- Subtracted estimated vibration directly from the original input (`y[n] = x[n] - R[n] @ W`) to preserve low-frequency motion with near-zero delay.
- Ran prefix causality checks, normal and degraded RPM (`2 ms` delay + `1%` Gaussian noise) evaluations, and a 26-configuration parameter sweep across step size `mu`, HPF cutoff `fc_hp` (including `no_HPF`), and harmonic counts (`H=1`, `H=1+2`, `H=1+2+3`).
- Pushed code, CSV results, plots, parameter sweep, and Vietnamese technical report to branch `a4-harmonic-lms-nlms` (commit `ccd0574`).

## Results

- Both algorithms passed shape, finiteness, and prefix causality checks across all 5 trajectories (`line_shake`, `line_yaw`, `circle_climb`, `aggressive_figure8`, `complex_maneuver`):
  - `A4_Harmonic_LMS` (`mu=0.014, fc_hp=60, H=1+2+3`): Gyro `M1_mean = 0.0706 °/s`, `M2_max = 0.000 ms`, `M3_mean = -27.50 dB` (`all_pass = True`). Degraded RPM: `M1 = 0.0767 °/s`, `M2 = 0.000 ms`, `M3 = -24.43 dB`.
  - `A4_Harmonic_NLMS` (`mu=0.18, fc_hp=60, H=1+2+3`): Gyro `M1_mean = 0.0708 °/s`, `M2_max = 0.000 ms`, `M3_mean = -27.87 dB` (`all_pass = True`). Degraded RPM: `M1 = 0.0769 °/s`, `M2 = 0.000 ms`, `M3 = -24.84 dB`.
- Parameter sweep confirmed:
  - Removing HPF (`no_HPF`) degrades `M1` to `1.77–1.91 °/s`.
  - Canceling only `H=1` fails the `M3 <= B1` gate (`-6.9 to -7.5 dB`); `H=1+2+3` reaches `-27.5 to -27.9 dB`.

## Problems or errors

- Adaptive harmonic cancelers depend strongly on `motor_speed` phase accuracy; unmodeled structural resonances or non-RPM vibration cannot be canceled by rotor-synchronous references alone.

## Next decision

- Share `A4_Harmonic_LMS` / `A4_Harmonic_NLMS` benchmark results with the team for candidate comparison and support integration/documentation of the selected final Hybrid RPM Dynamic Notch + LPF algorithm on `main`.
