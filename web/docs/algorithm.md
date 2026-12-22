# Algorithm — RPM Dynamic Harmonic Notch (B3) & Hybrid

Tài liệu đồng bộ trực tiếp với mã nguồn `src/algorithm/rpm_b3/core.py`, `src/algorithm/rpm_b3/hybrid.py` và cấu hình `configs/algorithm/hybrid_rpm.json`.

## 1. Cấu hình triển khai chính (Hybrid)

- **Stage 1 (`core.py` — B3):** Bộ lọc IIR dynamic notch nhân quả theo từng động cơ (4 motor × 3 bậc hài = 12 khâu nối tiếp), hệ số dạng **tan-bilinear** thực hiện theo cấu trúc **Direct Form I**, áp dụng đồng thời trên cả 6 trục (3 gyro + 3 acc).
  - `Q = 30`, `H = 3` (tạm thời trên `artifacts/rpm_b3/common_q_comparison/provisional_config.json`, đóng băng cho Hybrid trong `configs/algorithm/hybrid_rpm.json`).
  - Khi tần số hài `f0 <= 0` hoặc `f0 >= fs/2`, khâu notch bỏ qua (pass-through) và reset trạng thái về mẫu hiện tại (`x1 = x2 = y1 = y2 = xi`) để tránh quá độ.
  - Khởi tạo trạng thái ổn định `x1 = x2 = y1 = y2 = y[0]` giúp khử step transient (đặc biệt trục Z của gia tốc kế có trọng trường).
- **Stage 2 (`hybrid.py` — Hybrid):** Nối tiếp bộ lọc thông thấp **Butterworth bậc 2** nhân quả ở tần số cắt `fc = 110 Hz` (dạng SOS, khởi tạo `sosfilt_zi(sos) * y[0]`) trên cả 6 trục.
- **Biến thể A1 phụ (`src/algorithm/filters/dynamic_notch.py`):** Cài đặt pole-radius `r = exp(-πf0/(Qfs))`, cấu trúc Direct Form II Transposed (DF2T), chỉ xử lý 3 trục gyro — **không** phải bản dùng trong đánh giá chính thức.

## 2. Phương trình toán học (`core.py`)

Tần số trung tâm hài thứ `k ∈ {1,2,3}` của động cơ `m ∈ {1..4}`:

\[
f_{k,m}[n] = k \cdot \frac{\omega_m[n]}{2\pi}, \qquad 0 < f_{k,m}[n] < \frac{f_s}{2}
\]

Hệ số notch tan-bilinear và phương trình sai phân Direct Form I:

\[
g = \frac{1}{1 + \tan(\pi f_0 / (Q f_s))}, \quad b_1 = -2g\cos\!\left(\frac{2\pi f_0}{f_s}\right), \quad a_2 = 2g - 1
\]

\[
y[n] = g\,(x[n]+x[n-2]) + b_1(x[n-1]-y[n-1]) - a_2 y[n-2]
\]

## 3. Lệnh chạy từ thư mục gốc repo

```bash
# Stage 1 (B3, cấu hình tạm Q=30, H=3)
python -m src.algorithm.rpm_b3.core --data data/baseline --out submissions/1B-b3 --config artifacts/rpm_b3/common_q_comparison/provisional_config.json

# Stage 2 (Hybrid: Q=30, H=3, LPF 110 Hz order 2)
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B --config configs/algorithm/hybrid_rpm.json
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B-degraded --config configs/algorithm/hybrid_rpm.json --method Hybrid_degraded
```

## 4. Kết quả kiểm chứng chính (`artifacts/rpm_b3/` & `artifacts/advanced19/`)

- **COMMON Q comparison (`rpm_b3/common_q_comparison/comparison_summary_displayed.csv`):**
  - `B0`: M1 = 0.086289, M2 max = 0.0 ms, M3 = 0.0 dB (0/4 pass)
  - `B1`: M1 = 0.194080, M2 max = 2.254656 ms, M3 = −9.220374 dB (4/4 pass)
  - `B3_Q10`: M1 = 0.102058, M2 max = 0.838131 ms, M3 = −32.882725 dB (4/4 pass)
  - `B3_Q20`: M1 = 0.080143, M2 max = 0.430104 ms, M3 = −29.487480 dB (4/4 pass)
  - `B3_Q30`: M1 = 0.074303, M2 max = 0.294279 ms, M3 = −27.519515 dB (4/4 pass)
- **Cross-test LPF sweep (`rpm_b3/exploratory/Cross_Test_Hybrid_LPF_Summary.csv`, n=20):**
  - `B3` (không LPF): 4/20 pass (chỉ `ringdown`)
  - `B3_LP110`: 20/20 pass, M1 = 1.4251, M2 max = 2.549 ms, M3 = −21.40 dB
  - `B3_degraded_LP110`: 20/20 pass, M1 = 1.4268, M2 max = 2.551 ms, M3 = −21.33 dB
- **Advanced19 (`advanced19/Team1B_Advanced19_Gyro_Summary.csv`, 19 cases, internal validation):**
  - Gate pass: `B1` 19/19, `Hybrid` 19/19, `Hybrid_degraded` 19/19
  - `Hybrid`: mean M1 = 0.5782 °/s, max defined M2 = 2.416 ms (16/19), mean M3 = −30.78 dB
  - `Hybrid_degraded`: mean M1 = 0.5866 °/s, max defined M2 = 2.361 ms, mean M3 = −28.26 dB
