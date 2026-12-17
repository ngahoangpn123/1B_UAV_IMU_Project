from pathlib import Path
import json
import sys

import numpy as np
from scipy.signal import butter, sosfilt

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.algorithm.filters.dynamic_notch import DynamicHarmonicNotch


DATA_DIR = PROJECT_ROOT / "data" / "tests" / "t11_test"
RESULT_DIR = PROJECT_ROOT / "artifacts" / "experiments" / "r6_5"

SCENARIOS = ["line", "circle", "csv_path"]
Q_VALUES = [10, 20]


def rms(x):
    x = np.asarray(x, dtype=float)
    return float(np.sqrt(np.mean(x ** 2)))


def apply_a1(signal, motor_speed, fs, q):
    filt = DynamicHarmonicNotch(
        fs=fs,
        q=q,
        num_motors=4,
        num_harmonics=3
    )
    return filt.process(signal, motor_speed)


def calculate_metrics(
    filtered_meas,
    filtered_true,
    true,
    filtered_vib,
    filtered_noise,
    start
):
    motion_error = filtered_true[start:] - true[start:]
    total_error = filtered_meas[start:] - true[start:]

    vib_eval = filtered_vib[start:]
    noise_eval = filtered_noise[start:]

    return {
        "motion_distortion_rms": rms(motion_error),
        "residual_vibration_rms": rms(vib_eval),
        "noise_residual_rms": rms(noise_eval),
        "total_error_rms": rms(total_error),
        "per_axis": {
            axis: {
                "motion_distortion_rms": rms(motion_error[:, i]),
                "residual_vibration_rms": rms(vib_eval[:, i]),
                "noise_residual_rms": rms(noise_eval[:, i]),
                "total_error_rms": rms(total_error[:, i])
            }
            for i, axis in enumerate(["X", "Y", "Z"])
        }
    }


def load_meta(data):
    meta = data["meta"].item()
    if isinstance(meta, str):
        meta = json.loads(meta)
    return meta


def evaluate_scenario(scenario):
    input_path = DATA_DIR / f"{scenario}_input.npz"
    truth_path = DATA_DIR / f"{scenario}_truth.npz"

    with np.load(input_path, allow_pickle=True) as data:
        meta = load_meta(data)
        fs = float(meta.get("fs_hz", meta.get("fs")))
        gyro_meas = np.asarray(data["gyro_meas"], dtype=float)
        motor_speed = np.asarray(data["motor_speed"], dtype=float)

    with np.load(truth_path, allow_pickle=True) as data:
        gyro_true = np.asarray(data["gyro_true"], dtype=float)
        gyro_vib = np.asarray(data["gyro_vib"], dtype=float)
        gyro_noise = np.asarray(data["gyro_noise"], dtype=float)

    n = len(gyro_meas)
    start = int(2.0 * fs)

    arrays = {
        "gyro_meas": gyro_meas,
        "motor_speed": motor_speed,
        "gyro_true": gyro_true,
        "gyro_vib": gyro_vib,
        "gyro_noise": gyro_noise
    }

    for name, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{scenario}: {name} has NaN/Inf")

    if gyro_meas.shape != (n, 3):
        raise ValueError(f"{scenario}: invalid gyro_meas shape")

    if motor_speed.shape != (n, 4):
        raise ValueError(f"{scenario}: invalid motor_speed shape")

    for name in ["gyro_true", "gyro_vib", "gyro_noise"]:
        if arrays[name].shape != (n, 3):
            raise ValueError(f"{scenario}: invalid {name} shape")

    if n <= start:
        raise ValueError(f"{scenario}: insufficient evaluation samples")

    # Verify source decomposition before filtering.
    source_decomp_error = float(np.max(np.abs(
        gyro_meas - (gyro_true + gyro_vib + gyro_noise)
    )))

    # B0: no filtering.
    b0 = calculate_metrics(
        gyro_meas, gyro_true, gyro_true,
        gyro_vib, gyro_noise, start
    )

    # B1: causal 2nd-order Butterworth low-pass at 100 Hz.
    sos = butter(2, 100.0, btype="lowpass", fs=fs, output="sos")

    b1_meas = sosfilt(sos, gyro_meas, axis=0)
    b1_true = sosfilt(sos, gyro_true, axis=0)
    b1_vib = sosfilt(sos, gyro_vib, axis=0)
    b1_noise = sosfilt(sos, gyro_noise, axis=0)

    b1 = calculate_metrics(
        b1_meas, b1_true, gyro_true,
        b1_vib, b1_noise, start
    )

    results = {
        "sampling_frequency_hz": fs,
        "samples": n,
        "evaluation_start_sample": start,
        "evaluation_duration_s": (n - start) / fs,
        "source_decomposition_max_abs_error": source_decomp_error,
        "B0": b0,
        "B1": b1
    }

    for q in Q_VALUES:
        output_path = RESULT_DIR / f"{scenario}_a1_q{q}.npz"

        if not output_path.exists():
            raise FileNotFoundError(output_path)

        with np.load(output_path, allow_pickle=True) as saved:
            gyro_saved = np.asarray(saved["gyro_filt"], dtype=float)

        if gyro_saved.shape != (n, 3):
            raise ValueError(f"{scenario} Q{q}: invalid output shape")

        if not np.all(np.isfinite(gyro_saved)):
            raise ValueError(f"{scenario} Q{q}: output has NaN/Inf")

        q_true = apply_a1(gyro_true, motor_speed, fs, q)
        q_vib = apply_a1(gyro_vib, motor_speed, fs, q)
        q_noise = apply_a1(gyro_noise, motor_speed, fs, q)

        result = calculate_metrics(
            gyro_saved, q_true, gyro_true,
            q_vib, q_noise, start
        )

        rerun = apply_a1(gyro_meas, motor_speed, fs, q)

        result["reproducibility_max_abs_error"] = float(
            np.max(np.abs(gyro_saved - rerun))
        )

        component_sum = q_true + q_vib + q_noise
        result["decomposition_max_abs_error"] = float(
            np.max(np.abs(gyro_saved - component_sum))
        )

        results[f"Q{q}"] = result

    baseline_vib = b0["residual_vibration_rms"]

    for name in ["B0", "B1", "Q10", "Q20"]:
        residual = results[name]["residual_vibration_rms"]
        ratio = residual / max(baseline_vib, 1e-15)

        results[name]["vibration_ratio_vs_B0"] = ratio
        results[name]["vibration_attenuation_db"] = float(
            20.0 * np.log10(max(ratio, 1e-15))
        )

    return results


def main():
    all_results = {}

    print("===== A1 CROSS-SCENARIO EVALUATION =====")

    for scenario in SCENARIOS:
        print(f"\n\n========== {scenario.upper()} ==========")

        result = evaluate_scenario(scenario)
        all_results[scenario] = result

        print(f"Sampling frequency : {result['sampling_frequency_hz']:.1f} Hz")
        print(f"Samples             : {result['samples']}")
        print(f"Evaluation duration : {result['evaluation_duration_s']:.3f} s")
        print(
            "Source decomposition max error: "
            f"{result['source_decomposition_max_abs_error']:.3e}"
        )

        print(
            f"\n{'Method':<8}"
            f"{'Motion':>13}"
            f"{'Vibration':>13}"
            f"{'Noise':>13}"
            f"{'Total':>13}"
            f"{'Atten(dB)':>13}"
        )

        for name in ["B0", "B1", "Q10", "Q20"]:
            m = result[name]
            print(
                f"{name:<8}"
                f"{m['motion_distortion_rms']:>13.7f}"
                f"{m['residual_vibration_rms']:>13.7f}"
                f"{m['noise_residual_rms']:>13.7f}"
                f"{m['total_error_rms']:>13.7f}"
                f"{m['vibration_attenuation_db']:>13.3f}"
            )

        for q in Q_VALUES:
            m = result[f"Q{q}"]
            print(
                f"Q{q} reproducibility max error: "
                f"{m['reproducibility_max_abs_error']:.3e}"
            )
            print(
                f"Q{q} decomposition max error : "
                f"{m['decomposition_max_abs_error']:.3e}"
            )

    output_path = RESULT_DIR / "cross_scenario_q10_q20_evaluation.json"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=4)

    print("\nSaved:", output_path)
    print("\n===== CROSS-SCENARIO EVALUATION COMPLETE =====")


if __name__ == "__main__":
    main()
