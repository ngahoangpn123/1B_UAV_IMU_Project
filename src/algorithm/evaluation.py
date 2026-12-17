import json
import csv
import time
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

from scipy.signal import butter, sosfiltfilt, welch
from scipy.integrate import trapezoid

from src.algorithm.algorithm import run_algorithm


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "tests"

OUTPUT_DIR = (
    PROJECT_ROOT / "artifacts" / "experiments"
    / "evaluation_all"
)

EDGE_S = 0.5


def load_meta(data):
    meta = data["meta"].item()

    if isinstance(meta, str):
        meta = json.loads(meta)

    return meta


def load_dataset(input_path):
    truth_path = input_path.with_name(
        input_path.name.replace("_input.npz", "_truth.npz")
    )

    if not truth_path.exists():
        raise FileNotFoundError(truth_path)

    with np.load(input_path, allow_pickle=True) as d:
        meta = load_meta(d)

        fs_value = meta.get("fs_hz", meta.get("fs"))
        if fs_value is None:
            raise ValueError(f"Missing fs in {input_path}")

        fs = float(fs_value)

        t = np.asarray(d["t"], dtype=float)
        gyro = np.asarray(d["gyro_meas"], dtype=float)
        acc = np.asarray(d["acc_meas"], dtype=float)
        rpm = np.asarray(d["motor_speed"], dtype=float)

    with np.load(truth_path, allow_pickle=True) as d:
        gyro_true = np.asarray(d["gyro_true"], dtype=float)
        acc_true = np.asarray(d["acc_true"], dtype=float)

    n = len(t)

    arrays = [t, gyro, acc, rpm, gyro_true, acc_true]

    if any(not np.isfinite(x).all() for x in arrays):
        raise ValueError(f"NaN/Inf in {input_path}")

    if gyro.shape != (n, 3) or acc.shape != (n, 3):
        raise ValueError(f"Invalid IMU shape: {input_path}")

    if rpm.shape != (n, 4):
        raise ValueError(f"Invalid motor_speed shape: {input_path}")

    if gyro_true.shape != (n, 3) or acc_true.shape != (n, 3):
        raise ValueError(f"Invalid truth shape: {truth_path}")

    if fs <= 0:
        raise ValueError("Invalid sampling frequency")

    return {
        "fs": fs,
        "gyro": gyro,
        "acc": acc,
        "rpm": rpm,
        "gyro_true": gyro_true,
        "acc_true": acc_true
    }


def lp80(signal, fs):
    sos = butter(
        4, 80,
        btype="lowpass",
        fs=fs,
        output="sos"
    )

    return sosfiltfilt(sos, signal, axis=0)


def compute_m0(filtered, truth, fs, gyro=False):
    error = filtered - truth

    trim = int(round(EDGE_S * fs))
    error = error[trim:-trim]

    scale = 180 / np.pi if gyro else 1.0

    per_axis = np.mean(error, axis=0) * scale

    return float(np.mean(per_axis)), per_axis


def compute_m1(filtered, truth, fs, gyro=False):
    error = lp80(filtered - truth, fs)

    trim = int(round(EDGE_S * fs))
    error = error[trim:-trim]

    error = error - np.mean(error, axis=0, keepdims=True)

    scale = 180 / np.pi if gyro else 1.0

    per_axis = np.sqrt(np.mean(error ** 2, axis=0)) * scale
    value = np.sqrt(np.mean(error ** 2)) * scale

    return float(value), per_axis


def compute_m2(filtered, truth, fs):
    a = lp80(filtered, fs)
    b = lp80(truth, fs)

    trim = int(round(EDGE_S * fs))
    a = a[trim:-trim]
    b = b[trim:-trim]

    max_lag = int(np.floor(0.020 * fs))

    scores = []

    for lag in range(max_lag + 1):
        if lag:
            aa = a[lag:]
            bb = b[:-lag]
        else:
            aa = a
            bb = b

        scores.append(
            float(np.sqrt(np.mean((aa - bb) ** 2)))
        )

    idx = int(np.argmin(scores))
    frac = 0.0

    if 0 < idx < len(scores) - 1:
        left, center, right = scores[idx - 1:idx + 2]

        denom = left - 2 * center + right

        if abs(denom) > 1e-15:
            frac = np.clip(
                0.5 * (left - right) / denom,
                -1.0, 1.0
            )

    lag = max(0.0, idx + frac)

    return float(lag * 1000 / fs)


def band_power(signal, fs):
    low = 100.0
    high = min(1000.0, 0.9 * fs / 2)

    nperseg = min(len(signal), max(8, int(round(fs))))

    freq, psd = welch(
        signal,
        fs=fs,
        axis=0,
        nperseg=nperseg,
        detrend="constant"
    )

    band = (freq >= low) & (freq <= high)

    if not np.any(band):
        raise ValueError("No frequency bins in M3 band")

    power = np.sum(
        trapezoid(psd[band], freq[band], axis=0)
    )

    return float(power)


def compute_m3(filtered, measured, fs):
    out_power = band_power(filtered, fs)
    in_power = band_power(measured, fs)

    if in_power <= 0:
        raise ValueError("Zero input vibration-band power")

    ratio = max(
        out_power / in_power,
        np.finfo(float).tiny
    )

    return float(10 * np.log10(ratio))


def evaluate_sensor(filtered, truth, measured, fs, gyro=False):
    m0, m0_axis = compute_m0(filtered, truth, fs, gyro)
    m1, m1_axis = compute_m1(filtered, truth, fs, gyro)
    m2 = compute_m2(filtered, truth, fs)
    m3 = compute_m3(filtered, measured, fs)

    return {
        "M0": m0,
        "M0_X": float(m0_axis[0]),
        "M0_Y": float(m0_axis[1]),
        "M0_Z": float(m0_axis[2]),
        "M1": m1,
        "M1_X": float(m1_axis[0]),
        "M1_Y": float(m1_axis[1]),
        "M1_Z": float(m1_axis[2]),
        "M2": m2,
        "M3": m3
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_dir = OUTPUT_DIR / "outputs"
    output_dir.mkdir(exist_ok=True)

    scenarios = sorted(DATA_DIR.rglob("*_input.npz"))

    print(f"Found {len(scenarios)} input datasets")

    rows = []

    for input_path in scenarios:
        scenario = input_path.parent.name + "/" + input_path.stem.replace(
            "_input", ""
        )

        print(f"\n===== {scenario} =====")

        data = load_dataset(input_path)

        fs = data["fs"]
        gyro = data["gyro"]
        acc = data["acc"]
        rpm = data["rpm"]

        methods = [
            ("B0", 10),
            ("B1", 10),
            ("A1_Q10", 10)
        ]

        for method_name, q in methods:
            method = method_name.split("_")[0]

            start = time.perf_counter()

            result = run_algorithm(
                gyro,
                acc,
                rpm,
                fs,
                method=method,
                q=q
            )

            elapsed = time.perf_counter() - start

            gyro_filt = result["gyro_filt"]
            acc_filt = result["acc_filt"]

            gyro_metrics = evaluate_sensor(
                gyro_filt,
                data["gyro_true"],
                gyro,
                fs,
                gyro=True
            )

            acc_metrics = evaluate_sensor(
                acc_filt,
                data["acc_true"],
                acc,
                fs,
                gyro=False
            )

            row = {
                "scenario": scenario,
                "method": method_name,
                "runtime_s": elapsed
            }

            row.update({
                "gyro_" + k: v
                for k, v in gyro_metrics.items()
            })

            row.update({
                "acc_" + k: v
                for k, v in acc_metrics.items()
            })

            rows.append(row)

            save_dir = output_dir / method_name
            save_dir.mkdir(exist_ok=True)

            np.savez_compressed(
                save_dir / (
                    input_path.stem.replace("_input", "") + ".npz"
                ),
                gyro_filt=gyro_filt,
                acc_filt=acc_filt,
                meta=result["meta"]
            )

            print(
                f"{method_name:<8} "
                f"Gyro M0={gyro_metrics['M0']:.5f} "
                f"M1={gyro_metrics['M1']:.5f} "
                f"M2={gyro_metrics['M2']:.3f}ms "
                f"M3={gyro_metrics['M3']:.3f}dB"
            )

            print(
                f"{'':<8} "
                f"Acc  M0={acc_metrics['M0']:.5f} "
                f"M1={acc_metrics['M1']:.5f} "
                f"M2={acc_metrics['M2']:.3f}ms "
                f"M3={acc_metrics['M3']:.3f}dB"
            )

    if not rows:
        raise RuntimeError("No datasets were evaluated")

    csv_path = OUTPUT_DIR / "metrics_all.csv"

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print("\nSaved:", csv_path)

    # Summary plots: one figure per sensor and metric.
    for sensor in ["gyro", "acc"]:
        for metric in ["M0", "M1", "M2", "M3"]:
            plt.figure(figsize=(14, 6))

            for method in ["B0", "B1", "A1_Q10"]:
                selected = [
                    r for r in rows if r["method"] == method
                ]

                plt.plot(
                    [r["scenario"] for r in selected],
                    [r[f"{sensor}_{metric}"] for r in selected],
                    marker="o",
                    label=method
                )

            plt.title(f"{sensor.upper()} {metric}")
            plt.xlabel("Scenario")
            plt.ylabel(metric)
            plt.xticks(rotation=75, ha="right")
            plt.grid(True)
            plt.legend()
            plt.tight_layout()

            plt.savefig(
                OUTPUT_DIR / f"{sensor}_{metric}.png",
                dpi=180
            )

            plt.close()

    print("\n===== EVALUATION COMPLETE =====")


if __name__ == "__main__":
    main()