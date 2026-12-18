# Interface specification

## 1. Problem definition

Remove motor vibration from UAV gyroscope and accelerometer signals **in real time** (causal: only the current and past samples may be used), preserving the low-frequency vehicle motion with low delay. This document specifies the data format produced by the common data generator.

## 2. Input data: `data/baseline/<name>_input.npz`

| Field | Type/shape | Unit | Description |
|---|---|---|---|
| `t` | float64 (N,) | s | time, uniform step 1/fs = 0.5 ms, starting at 0 |
| `gyro_meas` | float64 (N,3) | rad/s | measured angular rate, body frame FLU (x forward, y left, z up) |
| `acc_meas` | float64 (N,3) | m/s² | measured specific force including gravity (≈ [0, 0, +9.81] at rest) |
| `motor_speed` | float64 (N,4) | rad/s | rotor speed of the 4 motors (1 front-left, 2 front-right, 3 rear-right, 4 rear-left), exact values |
| `meta` | str (JSON) | | `version`, `fs`, `seed`, `name`, `frame`, `units`, `trajectory`, `common`, `summary` |

The IMU is located at the vehicle's centre of mass, with its axes aligned with the body frame.

## 3. Ground truth: `data/baseline/<name>_truth.npz`

| Field | Shape | Description |
|---|---|---|
| `t` | (N,) | same as the input file |
| `gyro_true`, `acc_true` | (N,3) | clean signals (ground truth) |
| `gyro_vib`, `acc_vib` | (N,3) | noise 1: added motor vibration |
| `gyro_noise`, `acc_noise` | (N,3) | noise 2: added white noise |
| `p`, `v` | (N,3) | vehicle position and velocity (world frame) |
| `q` | (N,4) | attitude, unit quaternion [w, x, y, z] (body → world) |
| `p_ref`, `yaw_ref` | (N,3), (N,) | reference trajectory |
| `seg_id`, `seg_names` | (N,), (S,) | trajectory segment of each sample |
| `meta` | str (JSON) | same as the input file |

Always true: `gyro_meas = gyro_true + gyro_vib + gyro_noise`, and likewise for the accelerometer.

**Filtering algorithms may read only the input file**, never the truth file.

## 4. Program entry points

```text
python3 -m src.data_generator.generate --config <trajectory.yaml> [--seed N] [--out <prefix>]
python3 -m src.data_generator.plot_signals --data <prefix> [--out <folder>] [--zoom <t0>]
python3 -m src.data_generator.tests.test_physics
python3 -m src.viewer.server [--host 0.0.0.0] [--port 8050]
```

Example: `--config configs/traj/line.yaml` writes `data/baseline/line_input.npz` and `data/baseline/line_truth.npz`.

## 5. Versioning and compatibility

- Version: `version` in `configs/common.yaml` (currently 1.0.0), recorded in `meta.version` of every file.
- A change of parameters or equations that changes the data bumps the major or minor number. Documentation or fixes that do not change the data bump the patch number.
- Same version + same trajectory file + same seed gives an identical dataset.
