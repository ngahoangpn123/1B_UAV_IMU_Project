from pathlib import Path
import json
import csv

import numpy as np
import matplotlib.pyplot as plt
from scipy.signal import stft


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "tests" / "t11_test"
OUT_DIR = ROOT / "artifacts" / "experiments" / "r2_4_2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SCENARIOS = ["hover", "circle", "demo"]
AXES = ["X", "Y", "Z"]

FS_EXPECTED = 2000
WINDOW_SEC = 1.0
HOP_SEC = 0.2
HARMONICS = [1, 2, 3]

F_MIN = 80.0
F_MAX = 600.0
MIN_BAND_HZ = 2.0


def load_meta(npz):
    raw = npz["meta"].item()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(str(raw))


def load_data(scenario):
    inp_path = DATA_DIR / f"{scenario}_input.npz"
    truth_path = DATA_DIR / f"{scenario}_truth.npz"

    with np.load(inp_path, allow_pickle=True) as inp, \
         np.load(truth_path, allow_pickle=True) as truth:

        meta = load_meta(inp)
        fs = float(meta["fs"])

        if not np.isclose(fs, FS_EXPECTED):
            raise ValueError(f"{scenario}: unexpected fs={fs}")

        t = inp["t"].astype(float)
        rpm = inp["motor_speed"].astype(float) * 60.0 / (2.0 * np.pi)
        gyro_vib = truth["gyro_vib"].astype(float)

    if rpm.shape != (len(t), 4):
        raise ValueError(f"{scenario}: invalid motor_speed shape {rpm.shape}")
    if gyro_vib.shape != (len(t), 3):
        raise ValueError(f"{scenario}: invalid gyro_vib shape {gyro_vib.shape}")

    return t, rpm, gyro_vib, fs


def band_mask(freqs, center, radius):
    return (freqs >= center - radius) & (freqs <= center + radius)


def analyze_scenario(scenario, rows):
    t, rpm, gyro_vib, fs = load_data(scenario)

    nperseg = int(round(WINDOW_SEC * fs))
    hop = int(round(HOP_SEC * fs))
    noverlap = nperseg - hop

    frame_results = []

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
        valid_freq = (freqs >= F_MIN) & (freqs <= F_MAX)

        per_motor_tracks = np.zeros((len(frame_times), 4, len(HARMONICS)))
        mean_tracks = np.zeros((len(frame_times), len(HARMONICS)))
        per_motor_radii = np.zeros_like(per_motor_tracks)
        mean_radii = np.zeros_like(mean_tracks)

        for frame_idx, frame_time in enumerate(frame_times):
            center_idx = int(round(frame_time * fs))
            half = nperseg // 2
            lo = max(0, center_idx - half)
            hi = min(len(rpm), center_idx + half)

            rpm_window = rpm[lo:hi]
            if len(rpm_window) == 0:
                continue

            motor_mean = np.mean(rpm_window, axis=0)
            motor_std = np.std(rpm_window, axis=0)

            mean_rpm = float(np.mean(motor_mean))
            mean_rpm_std = float(np.std(rpm_window))

            for h_idx, harmonic in enumerate(HARMONICS):
                per_motor_tracks[frame_idx, :, h_idx] = (
                    harmonic * motor_mean / 60.0
                )
                per_motor_radii[frame_idx, :, h_idx] = np.maximum(
                    MIN_BAND_HZ,
                    2.0 * harmonic * motor_std / 60.0
                )

                mean_tracks[frame_idx, h_idx] = (
                    harmonic * mean_rpm / 60.0
                )
                mean_radii[frame_idx, h_idx] = max(
                    MIN_BAND_HZ,
                    2.0 * harmonic * mean_rpm_std / 60.0
                )

        # Per-motor predicted tracks: union bands to avoid double counting.
        for h_idx, harmonic in enumerate(HARMONICS):
            fractions = []

            for frame_idx in range(len(frame_times)):
                mask = np.zeros(len(freqs), dtype=bool)

                for motor_idx in range(4):
                    center = per_motor_tracks[frame_idx, motor_idx, h_idx]
                    radius = per_motor_radii[frame_idx, motor_idx, h_idx]
                    mask |= band_mask(freqs, center, radius)

                mask &= valid_freq
                denominator = np.sum(power[valid_freq, frame_idx])
                numerator = np.sum(power[mask, frame_idx])

                ratio = numerator / denominator if denominator > 0 else np.nan
                fractions.append(ratio)

                rows.append({
                    "scenario": scenario,
                    "axis": axis,
                    "model": "per_motor",
                    "harmonic": f"H{harmonic}",
                    "frame_time_s": frame_times[frame_idx],
                    "energy_fraction": ratio,
                })

            frame_results.append({
                "axis": axis,
                "model": "per_motor",
                "harmonic": f"H{harmonic}",
                "mean_energy_fraction": float(np.nanmean(fractions)),
            })

        # Mean-RPM prediction, retained as a comparison baseline.
        for h_idx, harmonic in enumerate(HARMONICS):
            fractions = []

            for frame_idx in range(len(frame_times)):
                center = mean_tracks[frame_idx, h_idx]
                radius = mean_radii[frame_idx, h_idx]
                mask = band_mask(freqs, center, radius) & valid_freq

                denominator = np.sum(power[valid_freq, frame_idx])
                numerator = np.sum(power[mask, frame_idx])

                ratio = numerator / denominator if denominator > 0 else np.nan
                fractions.append(ratio)

                rows.append({
                    "scenario": scenario,
                    "axis": axis,
                    "model": "mean_rpm",
                    "harmonic": f"H{harmonic}",
                    "frame_time_s": frame_times[frame_idx],
                    "energy_fraction": ratio,
                })

            frame_results.append({
                "axis": axis,
                "model": "mean_rpm",
                "harmonic": f"H{harmonic}",
                "mean_energy_fraction": float(np.nanmean(fractions)),
            })

        # Spectrogram and predicted harmonic tracks.
        fig, ax = plt.subplots(figsize=(15, 6))
        db = 10.0 * np.log10(power + 1e-15)

        mesh = ax.pcolormesh(
            frame_times,
            freqs,
            db,
            shading="auto",
            cmap="viridis",
        )

        for motor_idx in range(4):
            for h_idx, harmonic in enumerate(HARMONICS):
                ax.plot(
                    frame_times,
                    per_motor_tracks[:, motor_idx, h_idx],
                    linewidth=1.0,
                    alpha=0.85,
                    label=f"M{motor_idx + 1} H{harmonic}",
                )

        ax.set_ylim(F_MIN, F_MAX)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Frequency (Hz)")
        ax.set_title(f"{scenario} - Gyro {axis}: STFT + per-motor harmonic tracks")
        ax.legend(ncol=4, fontsize=8, loc="upper right")
        fig.colorbar(mesh, ax=ax, label="Power (dB)")
        fig.tight_layout()

        fig.savefig(
            OUT_DIR / f"{scenario}_gyro_{axis}_stft.png",
            dpi=150,
        )
        plt.close(fig)

    print(f"[DONE] {scenario}: {len(frame_results)} summary rows")


def main():
    rows = []

    for scenario in SCENARIOS:
        analyze_scenario(scenario, rows)

    output_csv = OUT_DIR / "r2_4_2_energy_tracking.csv"

    with output_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "scenario",
                "axis",
                "model",
                "harmonic",
                "frame_time_s",
                "energy_fraction",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print("\n========== R2.4.2 SUMMARY ==========")
    print(f"Output: {OUT_DIR}")
    print(f"Rows: {len(rows)}")

    for scenario in SCENARIOS:
        print(f"\n--- {scenario.upper()} ---")
        subset = [r for r in rows if r["scenario"] == scenario]

        for model in ["per_motor", "mean_rpm"]:
            print(f"\n{model}")
            for axis in AXES:
                for harmonic in ["H1", "H2", "H3"]:
                    values = [
                        r["energy_fraction"]
                        for r in subset
                        if r["model"] == model
                        and r["axis"] == axis
                        and r["harmonic"] == harmonic
                        and np.isfinite(r["energy_fraction"])
                    ]
                    avg = np.mean(values) if values else np.nan
                    print(
                        f"  {axis} {harmonic}: "
                        f"mean energy fraction = {avg:.4f}"
                    )


if __name__ == "__main__":
    main()
