from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from scipy.signal import welch, find_peaks

ROOT = Path(__file__).resolve().parents[2] / "data" / "tests" / "t11_test"
OUT = Path(__file__).resolve().parents[2] / "artifacts" / "experiments" / "r2_1"

SCENARIOS = ["hover", "line", "circle", "csv_path", "demo"]

FS_EXPECTED = 2000.0
N_PER_SEG = 8192
OVERLAP = N_PER_SEG // 2
NFFT = 8192

BANDS = [
    (0, 20),
    (20, 80),
    (80, 100),
    (100, 200),
    (200, 500),
    (500, 1000),
]

AXES = ["X", "Y", "Z"]

OUT.mkdir(parents=True, exist_ok=True)


def load_npz(path):
    with np.load(path, allow_pickle=False) as d:
        return {k: d[k].copy() for k in d.files}


def calculate_psd(x, fs):
    f, pxx = welch(
        x,
        fs=fs,
        window="hann",
        nperseg=N_PER_SEG,
        noverlap=OVERLAP,
        nfft=NFFT,
        detrend="constant",
        scaling="density",
        average="mean",
    )
    return f, pxx


def extract_peaks(f, pxx, max_peaks=8):
    # Ignore DC and frequencies below 1 Hz for peak listing.
    valid = (f >= 1.0) & (f < FS_EXPECTED / 2)

    fv = f[valid]
    pv = pxx[valid]

    if len(pv) == 0:
        return []

    df = f[1] - f[0]
    min_distance = max(1, int(round(5.0 / df)))

    peaks, _ = find_peaks(
        pv,
        distance=min_distance,
    )

    if len(peaks) == 0:
        peaks = np.array([int(np.argmax(pv))])

    selected = peaks[np.argsort(pv[peaks])[::-1]][:max_peaks]

    return [
        (float(fv[i]), float(pv[i]))
        for i in selected
    ]


def band_rms(f, pxx, low, high):
    mask = (f >= low) & (f <= high)

    if mask.sum() < 2:
        return np.nan

    power = np.trapezoid(pxx[mask], f[mask])
    return float(np.sqrt(max(power, 0.0)))


all_peak_rows = []
all_band_rows = []

sources = ["meas", "vib", "true", "noise"]

print("=" * 75)
print("R2.1 WELCH PSD ANALYSIS")
print("=" * 75)

for scenario in SCENARIOS:
    inp = load_npz(ROOT / f"{scenario}_input.npz")
    truth = load_npz(ROOT / f"{scenario}_truth.npz")

    t = inp["t"]
    import json

    meta = inp["meta"].item()

    if isinstance(meta, bytes):
        meta = meta.decode("utf-8")

    if isinstance(meta, str):
        meta = json.loads(meta)

    fs = float(meta["fs"])

    if abs(fs - FS_EXPECTED) > 1e-6:
        raise ValueError(f"{scenario}: unexpected fs={fs}")

    signals = {
        "meas": {
            "gyro": inp["gyro_meas"],
            "acc": inp["acc_meas"],
        },
        "vib": {
            "gyro": truth["gyro_vib"],
            "acc": truth["acc_vib"],
        },
        "true": {
            "gyro": truth["gyro_true"],
            "acc": truth["acc_true"],
        },
        "noise": {
            "gyro": truth["gyro_noise"],
            "acc": truth["acc_noise"],
        },
    }

    print(f"\nSCENARIO: {scenario}")
    print(f"Samples={len(t)}, duration={t[-1]-t[0]:.3f}s, fs={fs}")

    for sensor in ["gyro", "acc"]:
        fig, axes = plt.subplots(3, 1, figsize=(12, 11), sharex=True)

        for axis_idx, ax in enumerate(axes):
            for source in sources:
                x = signals[source][sensor][:, axis_idx]

                f, pxx = calculate_psd(x, fs)

                peaks = extract_peaks(f, pxx)

                for rank, (peak_f, peak_psd) in enumerate(peaks, 1):
                    all_peak_rows.append({
                        "scenario": scenario,
                        "sensor": sensor,
                        "axis": AXES[axis_idx],
                        "source": source,
                        "peak_rank": rank,
                        "peak_frequency_hz": peak_f,
                        "peak_psd": peak_psd,
                        "peak_psd_db": 10 * np.log10(
                            max(peak_psd, 1e-30)
                        ),
                    })

                for low, high in BANDS:
                    all_band_rows.append({
                        "scenario": scenario,
                        "sensor": sensor,
                        "axis": AXES[axis_idx],
                        "source": source,
                        "band_low_hz": low,
                        "band_high_hz": high,
                        "band_rms": band_rms(f, pxx, low, high),
                    })

                ax.semilogy(
                    f[1:],
                    np.maximum(pxx[1:], 1e-30),
                    label=source,
                    linewidth=1.0,
                )

            ax.set_title(f"{sensor.upper()} {AXES[axis_idx]}")
            ax.set_ylabel("PSD")
            ax.set_xlim(0, 1000)
            ax.grid(True, alpha=0.3)
            ax.legend()

        axes[-1].set_xlabel("Frequency (Hz)")

        fig.suptitle(f"R2.1 Welch PSD - {scenario} - {sensor}")
        fig.tight_layout()

        fig.savefig(
            OUT / f"{scenario}_{sensor}_psd.png",
            dpi=160,
        )
        plt.close(fig)

        print(f"  Saved {scenario}_{sensor}_psd.png")


pd.DataFrame(all_peak_rows).to_csv(
    OUT / "r2_psd_peaks.csv",
    index=False,
)

pd.DataFrame(all_band_rows).to_csv(
    OUT / "r2_psd_band_rms.csv",
    index=False,
)

print("\n" + "=" * 75)
print("COMPLETED")
print("Output:", OUT.resolve())
print("Peak rows:", len(all_peak_rows))
print("Band RMS rows:", len(all_band_rows))
print("=" * 75)
