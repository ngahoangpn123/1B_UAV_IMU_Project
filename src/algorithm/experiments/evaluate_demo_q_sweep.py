import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.algorithm.filters.dynamic_notch import DynamicHarmonicNotch


def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=float) ** 2)))


def load_meta(data):
    meta = data["meta"].item()
    if isinstance(meta, str):
        meta = json.loads(meta)
    return meta


def apply_a1(signal, motor_speed, fs, q):
    filt = DynamicHarmonicNotch(
        fs=fs,
        q=q,
        num_motors=4,
        num_harmonics=3
    )
    return filt.process(signal, motor_speed)


def metrics(filtered_meas, filtered_true, true, vib, noise, start):
    true_eval = true[start:]
    motion_error = filtered_true[start:] - true_eval
    total_error = filtered_meas[start:] - true_eval

    return {
        "motion_distortion_rms": rms(motion_error),
        "residual_vibration_rms": rms(vib[start:]),
        "noise_residual_rms": rms(noise[start:]),
        "total_error_rms": rms(total_error),
        "per_axis": {
            axis: {
                "motion_distortion_rms": rms(motion_error[:, i]),
                "residual_vibration_rms": rms(vib[start:, i]),
                "noise_residual_rms": rms(noise[start:, i]),
                "total_error_rms": rms(total_error[:, i])
            }
            for i, axis in enumerate(["X", "Y", "Z"])
        }
    }


def print_metrics(name, result):
    print(f"\n--- {name} ---")
    for key in [
        "motion_distortion_rms",
        "residual_vibration_rms",
        "noise_residual_rms",
        "total_error_rms"
    ]:
        print(f"{key:28s}: {result[key]:.8f}")

    print("Per-axis:")
    for axis, values in result["per_axis"].items():
        print(
            f"  {axis}: motion={values['motion_distortion_rms']:.8f}, "
            f"vibration={values['residual_vibration_rms']:.8f}, "
            f"noise={values['noise_residual_rms']:.8f}, "
            f"total={values['total_error_rms']:.8f}"
        )


def main():
    data_dir = PROJECT_ROOT / "data" / "tests" / "t11_test"
    result_dir = PROJECT_ROOT / "artifacts" / "experiments" / "r6_5"

    input_data = np.load(
        data_dir / "demo_input.npz", allow_pickle=True
    )
    truth_data = np.load(
        data_dir / "demo_truth.npz", allow_pickle=True
    )

    meta = load_meta(input_data)
    fs = float(meta.get("fs_hz", meta.get("fs")))

    gyro_meas = np.asarray(input_data["gyro_meas"], dtype=float)
    motor_speed = np.asarray(input_data["motor_speed"], dtype=float)
    gyro_true = np.asarray(truth_data["gyro_true"], dtype=float)
    gyro_vib = np.asarray(truth_data["gyro_vib"], dtype=float)
    gyro_noise = np.asarray(truth_data["gyro_noise"], dtype=float)

    n = len(gyro_meas)
    start = int(2.0 * fs)

    for name, arr in [
        ("gyro_true", gyro_true),
        ("gyro_vib", gyro_vib),
        ("gyro_noise", gyro_noise),
        ("motor_speed", motor_speed)
    ]:
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{name} contains NaN or Inf.")

    if gyro_meas.shape != (n, 3):
        raise ValueError("Invalid gyro_meas shape.")

    if motor_speed.shape != (n, 4):
        raise ValueError("Invalid motor_speed shape.")

    if any(x.shape != (n, 3) for x in [
        gyro_true, gyro_vib, gyro_noise
    ]):
        raise ValueError("Invalid truth component shape.")

    print("===== DEMO Q SWEEP EVALUATION =====")
    print(f"Sampling frequency : {fs:.1f} Hz")
    print(f"Samples             : {n}")
    print(f"Evaluation start    : {start} ({start/fs:.1f} s)")
    print(f"Evaluation samples  : {n-start}")

    # B0: no filtering
    b0 = metrics(
        gyro_meas,
        gyro_true,
        gyro_true,
        gyro_vib,
        gyro_noise,
        start
    )

    # B1: causal 2nd-order Butterworth low-pass, 100 Hz
    sos = butter(
        2, 100.0, btype="lowpass", fs=fs, output="sos"
    )

    b1_meas = sosfilt(sos, gyro_meas, axis=0)
    b1_true = sosfilt(sos, gyro_true, axis=0)
    b1_vib = sosfilt(sos, gyro_vib, axis=0)
    b1_noise = sosfilt(sos, gyro_noise, axis=0)

    b1 = metrics(
        b1_meas, b1_true, gyro_true, b1_vib, b1_noise, start
    )

    results = {"B0": b0, "B1": b1}

    print_metrics("B0", b0)
    print_metrics("B1", b1)

    for q in [10, 20, 30]:
        path = result_dir / f"demo_a1_q{q}.npz"

        if not path.exists():
            raise FileNotFoundError(path)

        saved = np.load(path, allow_pickle=True)
        gyro_saved = np.asarray(saved["gyro_filt"], dtype=float)

        if gyro_saved.shape != (n, 3):
            raise ValueError(f"Q{q}: invalid output shape.")

        if not np.all(np.isfinite(gyro_saved)):
            raise ValueError(f"Q{q}: output contains NaN or Inf.")

        # Apply exactly the same Q to each isolated component.
        q_true = apply_a1(gyro_true, motor_speed, fs, q)
        q_vib = apply_a1(gyro_vib, motor_speed, fs, q)
        q_noise = apply_a1(gyro_noise, motor_speed, fs, q)

        result = metrics(
            gyro_saved, q_true, gyro_true,
            q_vib, q_noise, start
        )

        # Reproducibility check: compare saved output with fresh run.
        rerun = apply_a1(gyro_meas, motor_speed, fs, q)
        result["reproducibility_max_abs_error"] = float(
            np.max(np.abs(gyro_saved - rerun))
        )

        results[f"Q{q}"] = result
        print_metrics(f"A1 Q{q}", result)
        print(
            "Reproducibility max abs error: "
            f"{result['reproducibility_max_abs_error']:.12e}"
        )

    baseline_vib = b0["residual_vibration_rms"]

    print("\n===== VIBRATION ATTENUATION =====")
    for name in ["B0", "B1", "Q10", "Q20", "Q30"]:
        residual = results[name]["residual_vibration_rms"]
        ratio = residual / max(baseline_vib, 1e-15)
        db = 20.0 * np.log10(max(ratio, 1e-15))
        print(
            f"{name:5s}: ratio={ratio:.8f}, "
            f"attenuation={db:.3f} dB"
        )

    output_path = result_dir / "demo_q_sweep_evaluation.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=4)

    print("\nSaved:", output_path)
    print("\n===== Q SWEEP EVALUATION COMPLETE =====")


if __name__ == "__main__":
    main()
