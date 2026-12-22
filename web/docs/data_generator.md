# Data Generator — UAV-IMU (6-DOF)

Tài liệu đồng bộ trực tiếp với `src/data_generator/README.md`, mã nguồn `src/data_generator/`, `configs/common.yaml` và `configs/advanced/challenge_levels.yaml`.

## 1. Cấu hình cố định (`configs/common.yaml`, version `1.0.0`)

- Interface: `0.2.4`, tần số lấy mẫu: `fs = 2000 Hz`, hệ tọa độ: body FLU (`x` forward, `y` left, `z` up).
- Mô hình quadrotor X: `mass = 0.8 kg`, `g = 9.81 m/s²`, `arm = 0.12 m`, `I = [4e-3, 4e-3, 7e-3] kg·m²`, `f_hover = 150 Hz (9000 RPM)`, `T/W = 2.5`, `idle_thrust_frac = 0.05`, `tau_motor = 0.02 s`, `drag = 0.10 N/(m/s)`, `motor_spin = [1, -1, 1, -1]`.
- Giới hạn khả thi: `tilt_max_deg = 60°`, `thrust_margin = 0.85` (85% lực đẩy tối đa).
- Bộ điều khiển (`controller.py`): **Cascaded geometric controller** (position PD + accel feed-forward + drag compensation → Lee et al. attitude error + Mellinger & Kumar jerk feed-forward → body-rate P + gyroscopic term → mixer). Không sử dụng khâu tích phân (I).
- Nhiễu cơ bản (`imu.py`):
  - Rung động động cơ: `harmonics = [1.0, 0.5, 0.25]`, `gyro_amp = 0.12 rad/s`, `acc_amp = 1.5 m/s²`, `gyro_axis_gain = [1.0, 1.0, 0.5]`, `acc_axis_gain = [0.7, 0.7, 1.0]`.
  - Nhiễu trắng (BMI270-class): `gyro_density = 1.4e-4 rad/s/√Hz` (`σ ≈ 0.0044 rad/s`), `acc_density = 1.6e-3 m/s²/√Hz` (`σ ≈ 0.05 m/s²`).

## 2. Segment quỹ đạo

- **8 segment cơ bản (`trajectory.py`):** `hover`, `goto`, `waypoints`, `circle`, `figure8`, `yaw_spin`, `random`, `from_csv`.
- **2 segment mở rộng (`extensions/advanced/scenarios.py`):** `combo`, `zigzag`.

## 3. Mức nhiễu mở rộng (`configs/advanced/challenge_levels.yaml` & `challenge.py`)

| Level | `motor_mismatch` | `resonances` | `tones` | `broadband` (gyro / acc rms) | `rpm_sensor` |
|---|---:|---|---|---|---|
| `none` | — | — | — | — | Chính xác (`common.yaml`) |
| `mild` | `std_pct = 0.3%` | — | — | `0.005 / 0.08` (20–400 Hz) | 1000 Hz, delay 0.5 ms, noise 0.2 Hz, quant 0.5 Hz |
| `medium` | `std_pct = 1.0%` | `170 Hz (Q=10, gain=1.0)` | `410 Hz` | `0.015 / 0.25` (20–450 Hz) | 500 Hz, delay 2.0 ms, noise 0.8 Hz, quant 1.0 Hz, dropout |
| `hard` | `std_pct = 2.0%` | `170 Hz (Q=10, ×2.0)`, `340 Hz (Q=15, ×1.5)` | `210 Hz, 410 Hz` | `0.03 / 0.5` (20–450 Hz) | 250 Hz, delay 8.0 ms, noise 2.0 Hz, quant 2.5 Hz, dropout, glitch |

Ngoài ra `challenge.py` còn hỗ trợ `impulses` (`medium`, `hard`) và `noise_bursts` (`hard`). Dataset `motor_mismatch` được kiểm chứng độc lập trong `artifacts/advanced19/` và `artifacts/rpm_b3/exploratory/Team1B_DataGen_Validation.csv`.

## 4. Lệnh chạy

```bash
python3 -m src.data_generator.generate --config configs/traj/line.yaml
python3 -m src.data_generator.plot_signals --data data/baseline/line
python3 -m src.data_generator.tests.test_physics
python3 -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml
```
