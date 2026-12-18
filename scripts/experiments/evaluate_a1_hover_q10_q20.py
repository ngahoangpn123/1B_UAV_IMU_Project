import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.algorithm.filters.dynamic_notch import DynamicHarmonicNotch


def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=float) ** 2)))


def load_meta(data):
    meta = data["meta"].item()
    return json.loads(meta) if isinstance(meta, str) else meta


def apply_a1(signal, motor_speed, fs, q):
    filt = DynamicHarmonicNotch(
        fs=fs, q=q, num_motors=4, num_harmonics=3
    )
    return filt.process(signal, motor_speed)


def apply_b1(signal, sos):
    return sosfilt(sos, signal, axis=0)


def evaluate(measured, filtered_true, filtered_vib,
             filtered_noise, true_eval, start):
    measured_eval = measured[start:]
    true_filtered_eval = filtered_true[start:]
    vib_eval = filtered_vib[start:]
    noise_eval = filtered_noise[start:]

    return {
        "motion_distortion_rms": rms(true_filtered_eval - true_eval),
        "residual_vibration_rms": rms(vib_eval),
        "noise_residual_rms": rms(noise_eval),
        "total_error_rms": rms(measured_eval - true_eval),
    }


def main():
    data_dir = PROJECT_ROOT / "data" / "tests" / "t11_test"
    result_dir = PROJECT_ROOT / "artifacts" / "experiments" / "r6_5"

    input_data = np.load(data_dir / "hover_input.npz", allow_pickle=True)
    truth_data = np.load(data_dir / "hover_truth.npz", allow_pickle=True)

    meta = load_meta(input_data)
    fs = float(meta.get("fs_hz", meta.get("fs")))

    gyro_meas = np.asarray(input_data["gyro_meas"], dtype=float)
    motor_speed = np.asarray(input_data["motor_speed"], dtype=float)
    gyro_true = np.asarray(truth_data["gyro_true"], dtype=float)
    gyro_vib = np.asarray(truth_data["gyro_vib"], dtype=float)
    gyro_noise = np.asarray(truth_data["gyro_noise"], dtype=float)

    n = len(gyro_meas)
    arrays = {
        "gyro_meas": gyro_meas,
        "motor_speed": motor_speed,
        "gyro_true": gyro_true,
        "gyro_vib": gyro_vib,
        "gyro_noise": gyro_noise,
    }

    for name, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{name} contains NaN or Inf.")

    for name, arr in [
        ("gyro_true", gyro_true),
        ("gyro_vib", gyro_vib),
        ("gyro_noise", gyro_noise),
    ]:
        if arr.shape != (n, 3):
            raise ValueError(f"{name} shape invalid: {arr.shape}")

    outputs = {}
    for q in (10, 20):
        path = result_dir / f"hover_a1_q{q}.npz"
        if not path.exists():
            raise FileNotFoundError(path)

        data = np.load(path, allow_pickle=True)
        output = np.asarray(data["gyro_filt"], dtype=float)

        if output.shape != (n, 3):
            raise ValueError(f"Q{q} output shape invalid: {output.shape}")
        if not np.all(np.isfinite(output)):
            raise ValueError(f"Q{q} output contains NaN or Inf.")

        outputs[q] = output

        output_meta = load_meta(data)
        print(f"Q{q} metadata: {output_meta}")

    start = int(2.0 * fs)
    true_eval = gyro_true[start:]

    print("\n===== HOVER Q10 vs Q20 EVALUATION =====")
    print(f"Sampling frequency : {fs:.1f} Hz")
    print(f"Samples            : {n}")
    print(f"Evaluation start   : {start / fs:.2f} s")
    print(f"Evaluation samples : {n - start}")

    # B0: no filter
    b0 = evaluate(
        gyro_meas, gyro_true, gyro_vib, gyro_noise,
        true_eval, start
    )

    # B1: causal second-order Butterworth, 100 Hz
    sos = butter(2, 100.0, btype="lowpass", fs=fs, output="sos")
    b1_meas = apply_b1(gyro_meas, sos)
    b1_true = apply_b1(gyro_true, sos)
    b1_vib = apply_b1(gyro_vib, sos)
    b1_noise = apply_b1(gyro_noise, sos)

    b1 = evaluate(
        b1_meas, b1_true, b1_vib, b1_noise,
        true_eval, start
    )

    results = {"B0": b0, "B1": b1}
    checks = {}

    for q in (10, 20):
        filtered_true = apply_a1(gyro_true, motor_speed, fs, q)
        filtered_vib = apply_a1(gyro_vib, motor_speed, fs, q)
        filtered_noise = apply_a1(gyro_noise, motor_speed, fs, q)

        results[f"Q{q}"] = evaluate(
            outputs[q], filtered_true, filtered_vib,
            filtered_noise, true_eval, start
        )

        # Re-run measured input to verify reproducibility.
        rerun = apply_a1(gyro_meas, motor_speed, fs, q)
        reproducibility_error = float(
            np.max(np.abs(rerun - outputs[q]))
        )

        # Verify linear superposition with the same RPM schedule.
        reconstructed = filtered_true + filtered_vib + filtered_noise
        decomposition_error = float(
            np.max(np.abs(outputs[q] - reconstructed))
        )

        checks[f"Q{q}"] = {
            "reproducibility_max_abs_error": reproducibility_error,
            "decomposition_max_abs_error": decomposition_error,
        }

    # Source decomposition check.
    source_decomposition_error = float(np.max(np.abs(
        gyro_meas - (gyro_true + gyro_vib + gyro_noise)
    )))

    print("\n===== METHOD COMPARISON =====")
    for name, metrics in results.items():
        print(f"\n--- {name} ---")
        for metric, value in metrics.items():
            print(f"{metric:30s}: {value:.10f}")

    baseline_vib = results["B0"]["residual_vibration_rms"]

    print("\n===== VIBRATION ATTENUATION =====")
    for name in ("B0", "B1", "Q10", "Q20"):
        residual = results[name]["residual_vibration_rms"]
        ratio = residual / max(baseline_vib, 1e-15)
        attenuation_db = 20.0 * np.log10(max(ratio, 1e-15))
        print(
            f"{name}: residual ratio={ratio:.8f}, "
            f"attenuation={attenuation_db:.3f} dB"
        )

    print("\n===== Q10 / Q20 VALIDATION =====")
    for name, values in checks.items():
        print(name)
        print(
            "Reproducibility max abs error : "
            f"{values['reproducibility_max_abs_error']:.3e}"
        )
        print(
            "Decomposition max abs error   : "
            f"{values['decomposition_max_abs_error']:.3e}"
        )

    print(
        "\nSource decomposition max abs error: "
        f"{source_decomposition_error:.3e}"
    )

    true_rms = rms(true_eval)
    print(f"\nTrue gyro RMS: {true_rms:.10e} rad/s")
    if true_rms < 1e-6:
        print("Motion assessment: LOW TRUE ENERGY; do not rank motion preservation.")

    payload = {
        "sampling_frequency_hz": fs,
        "samples": n,
        "evaluation_start_seconds": start / fs,
        "methods": results,
        "checks": checks,
        "source_decomposition_max_abs_error": source_decomposition_error,
        "true_gyro_rms": true_rms,
    }

    output_path = result_dir / "hover_a1_q10_q20_evaluation.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4)

    print(f"\nSaved evaluation: {output_path}")


if __name__ == "__main__":
    main()
