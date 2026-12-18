import json
import numpy as np

from scipy.signal import butter, sosfilt, sosfilt_zi

from src.algorithm.filters.dynamic_notch import DynamicHarmonicNotch


def butterworth_filter(signal, fs, sensor):
    cutoff = 100.0 if sensor == "gyro" else 50.0

    sos = butter(
        2, cutoff,
        btype="lowpass",
        fs=fs,
        output="sos"
    )

    zi = sosfilt_zi(sos)[:, :, None] * signal[0][None, None, :]
    output, _ = sosfilt(sos, signal, axis=0, zi=zi)

    return output


def run_algorithm(
    gyro_meas,
    acc_meas,
    motor_speed,
    fs,
    method="A1",
    q=10
):
    if method == "B0":
        gyro_filt = gyro_meas.copy()
        acc_filt = acc_meas.copy()

    elif method == "B1":
        gyro_filt = butterworth_filter(gyro_meas, fs, "gyro")
        acc_filt = butterworth_filter(acc_meas, fs, "acc")

    elif method == "A1":
        gyro_filter = DynamicHarmonicNotch(
            fs=fs, q=q,
            num_motors=4,
            num_harmonics=3
        )

        acc_filter = DynamicHarmonicNotch(
            fs=fs, q=q,
            num_motors=4,
            num_harmonics=3
        )

        gyro_filt = gyro_filter.process(
            gyro_meas, motor_speed
        )

        acc_filt = acc_filter.process(
            acc_meas, motor_speed
        )

    else:
        raise ValueError(f"Unknown method: {method}")

    if gyro_filt.shape != gyro_meas.shape:
        raise ValueError("Invalid gyro output shape")

    if acc_filt.shape != acc_meas.shape:
        raise ValueError("Invalid acc output shape")

    if not np.isfinite(gyro_filt).all():
        raise ValueError("Gyro output contains NaN/Inf")

    if not np.isfinite(acc_filt).all():
        raise ValueError("Acc output contains NaN/Inf")

    metadata = {
        "team": "TBD",
        "method_name": method if method != "A1" else f"Dynamic_Harmonic_Notch_Q{q}",
        "uses_rpm": method == "A1",
        "interface_version": "0.2.3"
    }

    return {
        "gyro_filt": gyro_filt,
        "acc_filt": acc_filt,
        "meta": json.dumps(metadata)
    }