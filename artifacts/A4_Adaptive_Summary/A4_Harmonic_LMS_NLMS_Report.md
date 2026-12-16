# A4 — Harmonic LMS & Harmonic NLMS (Adaptive Vibration Suppression)

Tóm tắt kết quả cho buổi tổng hợp nhóm ngày 17/12 (nhiệm vụ Người 4 — Phạm Minh Đức).

---

## 1. Nguyên lý hoạt động & Công thức toán học

### Ý tưởng cốt lõi (nói đơn giản)
Thay vì chặn cố định một tần số hay làm mờ cả dải tần cao, bộ lọc dùng **tín hiệu tốc độ quay 4 động cơ (`motor_speed`)** để tự tạo ra các sóng sin/cos mẫu đúng bằng nhịp rung của động cơ (bậc 1, 2, 3), tự học biên độ và pha của phần rung, rồi **trừ trực tiếp phần rung ước lượng** ra khỏi tín hiệu đo:

$$y[n] = x[n] - \hat{v}[n]$$

### Bước 1: Tích phân pha nhân quả & Tạo vector tham chiếu
Từ tốc độ góc 4 động cơ $\omega_m[n]$ (rad/s, $m \in \{1..4\}$), góc quay tức thời của từng cánh quạt được tính nhân quả:

$$\phi_m[n] = \sum_{i=0}^{n} \frac{\omega_m[i]}{f_s}$$

Với 3 bậc hài $h \in \{1, 2, 3\}$ và 4 động cơ, tại mỗi mẫu $n$ ta tạo vector tham chiếu $r[n] \in \mathbb{R}^{24}$ gồm 12 cặp $\cos(h\,\phi_m[n])$ và $\sin(h\,\phi_m[n])$.

### Bước 2: Lọc thông cao đồng pha (Matched HPF) cho vòng học trọng số
Nếu học trọng số trực tiếp trên tín hiệu gốc $x[n]$, phần chuyển động bay tần số thấp (0–20 Hz) và trọng lực ($9.81\text{ m/s}^2$ ở `acc_z`) sẽ làm lệch trọng số thích nghi. Vì vậy, cùng một bộ lọc thông cao Butterworth bậc 2 nhân quả ($f_c = 60\text{ Hz}$) được áp lên **cả** $x$ và $r$ trong nhánh cập nhật trọng số để giữ pha đồng bộ:

$$e_{\text{hp}}[n] = x_{\text{hp}}[n] - W[n-1]^T r_{\text{hp}}[n]$$

### Bước 3: Quy tắc cập nhật trọng số (LMS vs. NLMS)
- **Harmonic LMS** (bước học cố định $\mu = 0.014$, hệ số rò $\lambda = 10^{-6}$):
  $$W[n] = (1 - \lambda) W[n-1] + \mu \, r_{\text{hp}}[n] \, e_{\text{hp}}[n]^T$$
- **Harmonic NLMS** (chuẩn hóa bước học theo năng lượng tức thời $\mu = 0.18, \epsilon = 10^{-4}, \lambda = 10^{-6}$):
  $$W[n] = (1 - \lambda) W[n-1] + \frac{\mu}{\|r_{\text{hp}}[n]\|_2^2 + \epsilon} \, r_{\text{hp}}[n] \, e_{\text{hp}}[n]^T$$

### Bước 4: Khử rung trên tín hiệu gốc (gần như không trễ)
$$y[n] = x[n] - W[n]^T r[n]$$

Vì $y[n]$ trừ phần rung ước lượng trực tiếp khỏi $x[n]$ thay vì cho toàn bộ chuyển động bay đi qua bộ lọc IIR thông thấp, **chuyển động bay tần số thấp đi thẳng ra ngoài với độ trễ $M_2 = 0.000\text{ ms}$**.

---

## 2. Kết quả Benchmark trên 5 kịch bản chuẩn (`seed = 5`, Interface `0.2.4`)

Cả 2 thuật toán đều chạy qua kiểm tra nhân quả (prefix test), toàn vẹn dữ liệu (finite/shape) và đạt ngưỡng trên cả 5 quỹ đạo (`line_shake`, `line_yaw`, `circle_climb`, `aggressive_figure8`, `complex_maneuver`).

| Biến thể | Gyro `M1_mean` (°/s, ↓) | Gyro `M2_max` (ms, ≤ 3) | Gyro `M3_mean` (dB, ↓) | Đạt tất cả 5 quỹ đạo |
|---|---|---|---|---|
| `B0` (Raw) | `0.0833` | `0.000` | `0.00` | Không |
| `B1` (Butterworth 2nd LP) | `0.2089` | `2.253` | `-9.13` | Có |
| **`A4_Harmonic_LMS`** (`mu=0.014, fc_hp=60, H=1+2+3`) | **`0.0706`** | **`0.000`** | **`-27.50`** | **Có (`True`)** |
| `A4_Harmonic_LMS_degraded` (RPM trễ 2 ms + nhiễu 1%) | `0.0767` | `0.000` | `-24.43` | Có |
| **`A4_Harmonic_NLMS`** (`mu=0.18, fc_hp=60, H=1+2+3`) | **`0.0708`** | **`0.000`** | **`-27.87`** | **Có (`True`)** |
| `A4_Harmonic_NLMS_degraded` (RPM trễ 2 ms + nhiễu 1%) | `0.0769` | `0.000` | `-24.84` | Có |

- So với `B1`, `M1` (sai số chuyển động) giảm khoảng **3 lần** (`0.2089 → 0.0706 °/s`), độ trễ `M2` giảm từ `2.25 ms` xuống **`0.000 ms`**, và công suất rung dư `M3` cải thiện thêm hơn **18 dB** (`-9.13 → -27.87 dB`).
- Ngay cả khi `motor_speed` bị làm xấu (`_degraded`: trễ 2 ms + nhiễu 1%), cả hai vẫn giữ `M1 ≈ 0.077`, `M2 = 0.000 ms`, `M3 ≈ -24.4 đến -24.8 dB`.

---

## 3. Khảo sát tham số quan trọng (`param_sweep.csv` & `param_sweep.png`)

1. **Tầm quan trọng của lọc thông cao đồng pha (`fc_hp`):**
   - Không có HPF (`no_HPF`): `M1` tăng vọt lên `1.77 °/s` (LMS) và `1.91 °/s` (NLMS) vì trọng số hấp thụ nhầm chuyển động bay và trọng lực.
   - Bật Matched HPF (`20–80 Hz`): `M1` ổn định ở `0.067–0.071 °/s`. Chọn `fc_hp = 60 Hz` để tách an toàn khỏi băng chuyển động nhanh mà vẫn nằm dưới vùng rung động cơ (`> 140 Hz`).
2. **Số bậc hài (`harmonics`):**
   - Chỉ lọc hài 1 (`H=1`): `M3 = -6.9 dB` → **trượt** điều kiện `M3 ≤ B1 (-9.13 dB)`.
   - Lọc hài 1+2 (`H=1+2`): `M3 ≈ -13.5 dB`.
   - Lọc đủ hài 1+2+3 (`H=1+2+3`): `M3 ≈ -27.5 đến -27.9 dB` (giảm sâu gấp đôi ở dB).
3. **Bước học `mu`:**
   - `mu` nhỏ (`0.004` LMS / `0.05` NLMS): `M1` rất nhỏ (`0.0691`) nhưng bám thay đổi chậm hơn (`M3 ≈ -22 dB`).
   - `mu` lớn (`0.04` LMS / `0.50` NLMS): triệt rung rất mạnh (`-33.2 dB`) nhưng bắt đầu tăng nhẹ nhiễu dải chuyển động (`M1 ≈ 0.075`).
   - Điểm cân bằng đã chọn: **`LMS mu=0.014`**, **`NLMS mu=0.18`** (`M1 ≈ 0.0706–0.0708`, `M3 ≈ -27.5 đến -27.9 dB`).

---

## 4. Ưu điểm & Nhược điểm (cho phần hỏi đáp & chọn thuật toán final)

### Ưu điểm
- **Gần như không trễ ($M_2 = 0.000\text{ ms}$):** Tín hiệu bay tần số thấp không phải đi qua bộ lọc thông thấp nối tiếp.
- **Tự bám theo tốc độ quay động cơ:** Khi drone tăng ga/đổi hướng làm tần số rung dịch từ ~143 Hz lên ~169 Hz, sóng tham chiếu dịch theo tức thời.
- **Triệt đồng thời cả 3 bậc hài (1×, 2×, 3×)** trên cả Gyro và Accelerometer.

### Nhược điểm & Rủi ro khi test chéo
- **Phụ thuộc vào `motor_speed` (`USES_RPM = True`):** Nếu bộ dữ liệu challenge của nhóm khác không cung cấp `motor_speed` đáng tin cậy, hoặc làm nhiễu/mất đồng bộ pha `phi` nặng hơn mức `_degraded` (hoặc xuất hiện rung cấu trúc thân máy không tỉ lệ với RPM như cộng hưởng khung 140 Hz), bộ lọc chỉ trừ được phần rung đồng bộ với motor.
- **Ghi chú so sánh LMS vs. NLMS:** Trên bộ chuẩn 24 hàm lượng giác có biên độ gần hằng, LMS và NLMS cho kết quả gần như tương đương; NLMS bền vững hơn nếu tín hiệu tham chiếu thay đổi biên độ (do chuẩn hóa bước học theo năng lượng $\|r_{\text{hp}}\|_2^2$).
