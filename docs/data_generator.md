# Data Generator — UAV-IMU

> **Bản nháp cho website.** Phần dữ liệu trong `assets/data/` là bộ dữ liệu tổng hợp phục vụ kiểm tra giao diện, không phải dữ liệu sinh chính thức từ UAV hoặc generator thật.

## Cấu hình hiển thị

- Interface mục tiêu: `0.2.4`
- Data format: `UAV-IMU-COMMON 1.0.0`
- Generator extension được mô tả trong phụ lục: `1B-advanced-motor-v1.0`
- Tần số mô phỏng: `fs = 2000 Hz`
- Hệ tọa độ: `FLU`
- Thời gian hover ban đầu: tối thiểu `2.0 s`
- Dữ liệu mẫu: 5 kịch bản × 3 profile = 15 tổ hợp.

## Kịch bản bay

| Scenario | Group | Seed | Motion |
|---|---:|---:|---|
| `1b_line_shake` | tune | 101 | Tịnh tiến thẳng, dao động ngang 1 Hz |
| `1b_line_yaw` | tune | 102 | Tịnh tiến, leo cao, quay yaw |
| `1b_circle_climb` | tune | 103 | Quỹ đạo xoắn ốc leo cao |
| `1b_figure8` | test | 201 | Quỹ đạo số 8 thay đổi độ cao |
| `1b_complex` | test | 202 | Kết hợp tịnh tiến, yaw, vòng tròn và số 8 |

## Profile rung động

| Profile | Amplitude gain | Motor gain M1–M4 | Harmonic gain k=1,2,3 |
|---|---:|---|---|
| `nominal` | 1.0 | 1, 1, 1, 1 | 1, 1, 1 |
| `strong` | 1.6 | 1, 1, 1, 1 | 1, 1, 1 |
| `uneven_harmonics` | 1.2 | 0.7, 1, 1.4, 0.9 | 1, 1.6, 2.0 |

## Mô hình tín hiệu minh họa

Các tín hiệu được tổng hợp theo quan hệ:

\[
\mathrm{meas}[n] = \mathrm{true}[n] + \mathrm{vib}[n] + \mathrm{noise}[n]
\]

Các thành phần rung được tạo từ ba bậc hài của tốc độ từng động cơ; biên độ được điều chỉnh theo profile, motor gain và harmonic gain. Nhiễu ngẫu nhiên dùng seed cố định để tái lập bộ dữ liệu minh họa.

## File và Data Contract

Mỗi dataset có hai file:

- `<dataset>_input.npz`: `t`, `gyro_meas (N,3)`, `acc_meas (N,3)`, `motor_speed (N,4)`, `meta`.
- `<dataset>_truth.npz`: `gyro_true`, `acc_true`, `gyro_vib`, `acc_vib`, `gyro_noise`, `acc_noise`, `p`, `p_ref (N,3)`, `yaw_ref (N,)`, `seg_id`.

`motor_speed` dùng rad/s trong NPZ; website đổi sang Hz theo `f = omega / (2*pi)` để hiển thị. `meta["fs"]` là nguồn xác định sampling rate.

## Các tệp website

- `assets/data/manifest.json`: ánh xạ dataset → scenario/group/profile/seed/tên tệp. Group được lấy từ manifest, không suy luận theo tên.
- `assets/data/generator_checks.csv`: bảng check mẫu. `status=DEMO` có chủ ý vì đây không phải CSV kiểm định thực của generator.
- `assets/data/demo_scenarios.json`: chuỗi thời gian downsample cho biểu đồ.
- `assets/data/npz/`: file NPZ tổng hợp để thử tải xuống.

## Tái tạo dữ liệu mẫu

Cài `numpy` và `scipy`, sau đó chạy từ thư mục website:

```bash
python tools/build_demo_data.py
```

Khi thay bằng output generator thật, cần xuất lại manifest, checks CSV, JSON preview và các file NPZ; giữ nguyên `status` từ CSV gốc. Không được chuyển `DEMO` thành `PASS` nếu chưa chạy quy trình kiểm định thật.

## Giới hạn

Mô hình trong bản demo không thay thế mô hình động lực học 6-DoF/RK4 hoặc generator chính thức. Các đường bay chỉ đủ đơn giản để kiểm tra tương tác đồ thị, bộ lọc dữ liệu và layout responsive.
