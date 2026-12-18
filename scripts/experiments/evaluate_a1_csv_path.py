
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.algorithm.filters.dynamic_notch import (
    DynamicHarmonicNotch
)


def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x) ** 2)))


def load_meta(data):
    meta = data["meta"].item()

    if isinstance(meta, str):
        meta = json.loads(meta)

    return meta


def apply_a1(signal, motor_speed, fs, q=20.0):
    """Apply A1 with a fresh filter state."""

    filt = DynamicHarmonicNotch(
        fs=fs,
        q=q,
        num_motors=4,
        num_harmonics=3
    )

    return filt.process(signal, motor_speed)


def apply_b1(signal, sos):
    """Causal second-order Butterworth low-pass."""

    return sosfilt(sos, signal, axis=0)


def print_axis_metrics(name, values):
    print(f"\n{name}")

    for axis, axis_name in enumerate(["X", "Y", "Z"]):
        print(
            f"{axis_name}: "
            f"{rms(values[:, axis]):.8f}"
        )

    print(f"All-axis RMS: {rms(values):.8f}")


def main():

    input_path = (
        PROJECT_ROOT / "data" / "tests" / "t11_test" / "csv_path_input.npz"
    )

    truth_path = (
        PROJECT_ROOT / "data" / "tests" / "t11_test" / "csv_path_truth.npz"
    )

    a1_path = (
        PROJECT_ROOT
        / "artifacts" / "experiments"
        / "r6_5"
        / "csv_path_a1_q20.npz"
    )

    print("===== A1 HOVER EVALUATION =====")

    # --------------------------------------------------
    # Load input and truth
    # --------------------------------------------------

    input_data = np.load(input_path, allow_pickle=True)
    truth_data = np.load(truth_path, allow_pickle=True)
    a1_data = np.load(a1_path, allow_pickle=True)

    meta = load_meta(input_data)
    fs = float(meta.get("fs_hz", meta.get("fs")))

    gyro_meas = np.asarray(
        input_data["gyro_meas"], dtype=float
    )

    motor_speed = np.asarray(
        input_data["motor_speed"], dtype=float
    )

    gyro_true = np.asarray(
        truth_data["gyro_true"], dtype=float
    )

    gyro_vib = np.asarray(
        truth_data["gyro_vib"], dtype=float
    )

    gyro_noise = np.asarray(
        truth_data["gyro_noise"], dtype=float
    )

    gyro_a1 = np.asarray(
        a1_data["gyro_filt"], dtype=float
    )

    n = len(gyro_meas)

    for name, array in [
        ("gyro_true", gyro_true),
        ("gyro_vib", gyro_vib),
        ("gyro_noise", gyro_noise),
        ("gyro_a1", gyro_a1)
    ]:
        if array.shape != (n, 3):
            raise ValueError(
                f"{name} has invalid shape: {array.shape}"
            )

        if not np.all(np.isfinite(array)):
            raise ValueError(f"{name} contains NaN or Inf.")

    print(f"Sampling frequency: {fs:.1f} Hz")
    print(f"Samples           : {n}")

    # --------------------------------------------------
    # Evaluation interval: discard first 2 seconds
    # --------------------------------------------------

    start = int(2.0 * fs)

    meas_eval = gyro_meas[start:]
    true_eval = gyro_true[start:]
    vib_eval = gyro_vib[start:]
    noise_eval = gyro_noise[start:]

    # --------------------------------------------------
    # B0: No filter
    # --------------------------------------------------

    b0_meas = gyro_meas.copy()
    b0_true = gyro_true.copy()
    b0_vib = gyro_vib.copy()
    b0_noise = gyro_noise.copy()

    # --------------------------------------------------
    # B1: 2nd-order causal Butterworth LPF, 100 Hz
    # --------------------------------------------------

    sos = butter(
        2,
        100.0,
        btype="lowpass",
        fs=fs,
        output="sos"
    )

    b1_meas = apply_b1(gyro_meas, sos)
    b1_true = apply_b1(gyro_true, sos)
    b1_vib = apply_b1(gyro_vib, sos)
    b1_noise = apply_b1(gyro_noise, sos)

    # --------------------------------------------------
    # A1: Dynamic Harmonic Notch Q20
    # --------------------------------------------------

    b1 = None

    a1_true = apply_a1(
        gyro_true, motor_speed, fs, q=20.0
    )

    a1_vib = apply_a1(
        gyro_vib, motor_speed, fs, q=20.0
    )

    a1_noise = apply_a1(
        gyro_noise, motor_speed, fs, q=20.0
    )

    # Use the saved A1 output for total error.
    a1_meas = gyro_a1

    # --------------------------------------------------
    # Print input statistics
    # --------------------------------------------------

    print("\n===== INPUT COMPONENTS =====")

    print_axis_metrics("True gyro RMS", true_eval)
    print_axis_metrics("Vibration RMS", vib_eval)
    print_axis_metrics("Noise RMS", noise_eval)

    # --------------------------------------------------
    # Evaluate each method
    # --------------------------------------------------

    methods = {
        "B0": (
            b0_meas,
            b0_true,
            b0_vib,
            b0_noise
        ),
        "B1": (
            b1_meas,
            b1_true,
            b1_vib,
            b1_noise
        ),
        "A1": (
            a1_meas,
            a1_true,
            a1_vib,
            a1_noise
        )
    }

    results = {}

    print("\n===== METHOD COMPARISON =====")

    for method_name, (
        measured,
        filtered_true,
        filtered_vib,
        filtered_noise
    ) in methods.items():

        measured_eval = measured[start:]
        filtered_true_eval = filtered_true[start:]
        filtered_vib_eval = filtered_vib[start:]
        filtered_noise_eval = filtered_noise[start:]

        motion_error = (
            filtered_true_eval - true_eval
        )

        total_error = (
            measured_eval - true_eval
        )

        results[method_name] = {
            "motion_distortion_rms": rms(motion_error),
            "residual_vibration_rms": rms(filtered_vib_eval),
            "noise_residual_rms": rms(filtered_noise_eval),
            "total_error_rms": rms(total_error)
        }

        print(f"\n--- {method_name} ---")

        print(
            "Motion distortion RMS : "
            f"{results[method_name]['motion_distortion_rms']:.8f}"
        )

        print(
            "Residual vibration RMS: "
            f"{results[method_name]['residual_vibration_rms']:.8f}"
        )

        print(
            "Noise residual RMS    : "
            f"{results[method_name]['noise_residual_rms']:.8f}"
        )

        print(
            "Total error RMS       : "
            f"{results[method_name]['total_error_rms']:.8f}"
        )

    # --------------------------------------------------
    # Vibration attenuation relative to B0
    # --------------------------------------------------

    baseline_vib = results["B0"]["residual_vibration_rms"]

    print("\n===== VIBRATION ATTENUATION =====")

    for method_name in ["B0", "B1", "A1"]:

        residual = results[method_name][
            "residual_vibration_rms"
        ]

        ratio = residual / max(baseline_vib, 1e-15)

        attenuation_db = 20.0 * np.log10(
            max(ratio, 1e-15)
        )

        print(
            f"{method_name}: "
            f"residual ratio={ratio:.8f}, "
            f"attenuation={attenuation_db:.3f} dB"
        )

    # --------------------------------------------------
    # Hover motion validity
    # --------------------------------------------------

    true_rms = rms(true_eval)

    print("\n===== MOTION METRIC VALIDITY =====")
    print(f"True gyro RMS: {true_rms:.10f} rad/s")

    if true_rms < 1e-6:
        print(
            "Motion assessment: LOW TRUE ENERGY. "
            "Do not use csv_path to rank motion preservation."
        )
    else:
        print(
            "Motion assessment: sufficient true signal "
            "for preliminary evaluation."
        )

    # --------------------------------------------------
    # Save evaluation results
    # --------------------------------------------------

    output_dir = (
        PROJECT_ROOT
        / "artifacts" / "experiments"
        / "r6_5"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    output_json = output_dir / "csv_path_a1_evaluation.json"

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(
            results,
            f,
            indent=4
        )

    print("\nSaved:", output_json)
    print("\n===== EVALUATION COMPLETE =====")


if __name__ == "__main__":
    main()
