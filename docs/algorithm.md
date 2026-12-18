# Algorithm — RPM Dynamic Notch

> **Tài liệu khung.** Tham số mặc định của thuật toán được để trống theo yêu cầu. Sandbox trong website là mô phỏng nguyên lý notch biquad, chưa phải implementation chính thức đã được đánh giá.

## Mục tiêu

Thiết kế bộ lọc **Causal RPM-Guided Dynamic Notch Filter** để giảm các thành phần rung cơ khí có cấu trúc hài theo tốc độ động cơ, hạn chế suy giảm chuyển động hữu ích và giữ độ trễ trong giới hạn đánh giá.

## Ánh xạ tần số hài

Với tốc độ góc của động cơ thứ `m` tại mẫu `n`:

\[
f_{k,m}[n] = k\frac{\omega_m[n]}{2\pi}
\]

Trong đó `k` là bậc hài và `m` là chỉ số động cơ.

## Notch biquad

Với tần số trung tâm `f0`, sampling rate `fs`, quality factor `Q`:

\[
\omega_0=2\pi\frac{f_0}{f_s},\qquad \alpha=\frac{\sin(\omega_0)}{2Q}
\]

Các hệ số tử/mẫu được chuẩn hóa theo `a0`. Website hiển thị công thức dạng notch chuẩn và cấu trúc Direct Form II Transposed.

## DF2T

\[
\begin{aligned}
y[n]&=b_0x[n]+s_1[n-1]\\
s_1[n]&=b_1x[n]-a_1y[n]+s_2[n-1]\\
s_2[n]&=b_2x[n]-a_2y[n]
\end{aligned}
\]

Cần chốt cách khởi tạo trạng thái để giảm quá độ ban đầu, đặc biệt khi đầu vào chứa thành phần trọng trường trên Accelerometer.

## Tham số cần nhóm bổ sung

| Tham số | Giá trị |
|---|---|
| `Q` mặc định | Chưa chốt |
| Số bậc hài `K` | Chưa chốt |
| Giới hạn tần số / Nyquist guard | Chưa chốt |
| Cách ghép notch giữa 4 motor | Chưa chốt |
| Khởi tạo trạng thái DF2T | Chưa chốt |
| Chiến lược cập nhật khi RPM mất / trễ | Chưa chốt |

## Nhân quả và đánh giá

- Output mẫu `n` chỉ sử dụng input đến `n`; không look-ahead hoặc `filtfilt`.
- Chỉ đọc `_input.npz` trong quá trình lọc.
- Đọc `fs` từ `meta["fs"]`.
- Nếu sử dụng `motor_speed`, khai báo `uses_rpm=true`.
- Với RPM-guided method, nộp thêm degraded-RPM run theo giao thức interface.

## Sandbox trên website

Sandbox dùng tín hiệu tổng hợp 2 kHz, nhận Q/K/omega người dùng nhập và vẽ đáp ứng tần số, time-domain và PSD. Giá trị đầu vào để trống khi tải trang. Cần thay thế sandbox bằng module thuật toán của nhóm khi các tham số và logic production được chốt.
