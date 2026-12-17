
from pathlib import Path
import json
import csv

import numpy as np
from scipy.signal import stft


ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data" / "tests" / "t11_test"
OUT_DIR = ROOT / "artifacts" / "experiments" / "r2_4_3"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SCENARIOS = ["hover", "circle", "demo"]
AXES = ["X", "Y", "Z"]
HARMONICS = [1, 2, 3]

FS_EXPECTED = 2000
WINDOW_SEC = 1.0
HOP_SEC = 0.2

# Non-overlapping frequency bands for H1, H2, H3.
HARMONIC_BANDS = {
    1: (100.0, 220.0),
    2: (220.0, 410.0),
    3: (410.0, 620.0),
}

CAPTURE_TOLERANCES = [2.0, 5.0, 10.0]
CONTROL_SHIFTS = [-15.0, 15.0]


def load_meta(npz):
    raw = npz["meta"].item()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(str(raw))


def load_data(scenario):
    with np.load(DATA_DIR / f"{scenario}_input.npz",
                 allow_pickle=True) as inp, \
         np.load(DATA_DIR / f"{scenario}_truth.npz",
                 allow_pickle=True) as truth:

        meta = load_meta(inp)

        # Support the metadata key used by the actual dataset.
        fs = float(meta.get("fs_hz", meta.get("fs")))

        t = inp["t"].astype(float)
        rpm = inp["motor_speed"].astype(float) * 60.0 / (2.0 * np.pi)
        gyro_vib = truth["gyro_vib"].astype(float)

    if not np.isclose(fs, FS_EXPECTED):
        raise ValueError(f"{scenario}: unexpected fs={fs}")

    if rpm.shape != (len(t), 4):
        raise ValueError(f"{scenario}: invalid RPM shape {rpm.shape}")

    if gyro_vib.shape != (len(t), 3):
        raise ValueError(f"{scenario}: invalid gyro_vib shape {gyro_vib.shape}")

    return t, rpm, gyro_vib, fs


def weighted_percentile(values, weights, percentile):
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]

    cumulative = np.cumsum(weights)
    if cumulative[-1] <= 0:
        return np.nan

    target = percentile / 100.0 * cumulative[-1]
    idx = np.searchsorted(cumulative, target, side="left")
    idx = min(idx, len(values) - 1)
    return float(values[idx])


def calculate_metrics(power, freqs, centers, band, shift=0.0):
    f_low, f_high = band
    mask = (freqs >= f_low) & (freqs < f_high)

    f = freqs[mask]
    p = power[mask]

    if len(f) == 0 or np.sum(p) <= 0:
        return None

    centers = np.asarray(centers, dtype=float) + shift

    # Distance from every frequency bin to its nearest predicted track.
    distances = np.min(
        np.abs(f[:, None] - centers[None, :]),
        axis=1
    )

    total_energy = float(np.sum(p))
    weighted_mae = float(np.sum(p * distances) / total_energy)
    weighted_p90 = weighted_percentile(distances, p, 90)

    result = {
        "weighted_mae_hz": weighted_mae,
        "weighted_p90_hz": weighted_p90,
        "band_energy": total_energy,
    }

    for tolerance in CAPTURE_TOLERANCES:
        captured = np.sum(p[distances <= tolerance])
        result[f"capture_{int(tolerance)}hz"] = float(
            captured / total_energy
        )

    return result


def analyze_scenario(scenario, output_rows):
    t, rpm, gyro_vib, fs = load_data(scenario)

    nperseg = int(round(WINDOW_SEC * fs))
    hop = int(round(HOP_SEC * fs))
    noverlap = nperseg - hop
    half = nperseg // 2

    for axis_idx, axis in enumerate(AXES):
        freqs, frame_times, Z = stft(
            gyro_vib[:, axis_idx],
            fs=fs,
            window="hann",
            nperseg=nperseg,
            noverlap=noverlap,
            nfft=nperseg,
            detrend="constant",
            return_onesided=True,
            boundary=None,
            padded=False,
        )

        power = np.abs(Z) ** 2

        for harmonic in HARMONICS:
            band = HARMONIC_BANDS[harmonic]

            # Accumulate energy-weighted statistics over all frames.
            accum = {}

            for frame_idx, frame_time in enumerate(frame_times):
                center_idx = int(round(frame_time * fs))
                lo = max(0, center_idx - half)
                hi = min(len(rpm), center_idx + half)

                rpm_window = rpm[lo:hi]
                if len(rpm_window) == 0:
                    continue

                motor_mean_rpm = np.mean(rpm_window, axis=0)
                mean_rpm = float(np.mean(motor_mean_rpm))

                per_motor_centers = (
                    harmonic * motor_mean_rpm / 60.0
                )
                mean_center = harmonic * mean_rpm / 60.0

                frame_power = power[:, frame_idx]

                models = {
                    "per_motor": per_motor_centers,
                    "mean_rpm": [mean_center],
                    "per_motor_shift_m15": per_motor_centers,
                    "per_motor_shift_p15": per_motor_centers,
                    "mean_rpm_shift_m15": [mean_center],
                    "mean_rpm_shift_p15": [mean_center],
                }

                shifts = {
                    "per_motor": 0.0,
                    "mean_rpm": 0.0,
                    "per_motor_shift_m15": -15.0,
                    "per_motor_shift_p15": 15.0,
                    "mean_rpm_shift_m15": -15.0,
                    "mean_rpm_shift_p15": 15.0,
                }

                for model, centers in models.items():
                    metrics = calculate_metrics(
                        frame_power,
                        freqs,
                        centers,
                        band,
                        shift=shifts[model],
                    )

                    if metrics is None:
                        continue

                    if model not in accum:
                        accum[model] = {
                            key: 0.0 for key in metrics
                        }

                    for key, value in metrics.items():
                        if key == "weighted_p90_hz":
                            continue

                        if key == "band_energy":
                            accum[model][key] += value
                        else:
                            accum[model][key] += value * metrics["band_energy"]

                    accum[model].setdefault(
                        "_frame_p90", []
                    ).append(
                        (metrics["weighted_p90_hz"],
                         metrics["band_energy"])
                    )

            for model, values in accum.items():
                total_energy = values["band_energy"]
                if total_energy <= 0:
                    continue

                row = {
                    "scenario": scenario,
                    "axis": axis,
                    "harmonic": f"H{harmonic}",
                    "model": model,
                    "weighted_mae_hz":
                        values["weighted_mae_hz"] / total_energy,
                }

                # Energy-weighted aggregation of frame-level P90.
                p90_values = values["_frame_p90"]
                p90_array = np.array([x[0] for x in p90_values])
                p90_weights = np.array([x[1] for x in p90_values])

                row["mean_frame_p90_hz"] = weighted_percentile(
                    p90_array, p90_weights, 50
                )

                for tolerance in CAPTURE_TOLERANCES:
                    key = f"capture_{int(tolerance)}hz"
                    row[key] = values[key] / total_energy

                output_rows.append(row)

    print(f"[DONE] {scenario}")


def main():
    rows = []

    for scenario in SCENARIOS:
        analyze_scenario(scenario, rows)

    output_path = OUT_DIR / "r2_4_3_metrics.csv"

    fields = [
        "scenario", "axis", "harmonic", "model",
        "weighted_mae_hz", "mean_frame_p90_hz",
        "capture_2hz", "capture_5hz", "capture_10hz",
    ]

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print("\n========== R2.4.3 SUMMARY ==========")
    print(f"Output: {output_path}")
    print(f"Rows: {len(rows)}")

    for scenario in SCENARIOS:
        print(f"\n--- {scenario.upper()} ---")

        for axis in AXES:
            for harmonic in ["H1", "H2", "H3"]:
                subset = [
                    r for r in rows
                    if r["scenario"] == scenario
                    and r["axis"] == axis
                    and r["harmonic"] == harmonic
                ]

                print(f"\n{axis} {harmonic}")
                for row in subset:
                    print(
                        f"  {row['model']:24s} "
                        f"MAE={row['weighted_mae_hz']:7.3f} Hz | "
                        f"P90={row['mean_frame_p90_hz']:7.3f} Hz | "
                        f"Â±5Hz={row['capture_5hz']:.3f}"
                    )


if __name__ == "__main__":
    main()
