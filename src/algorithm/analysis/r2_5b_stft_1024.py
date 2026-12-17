import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal


ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data" / "tests" / "t11_test"
OUT_DIR = ROOT / "artifacts" / "experiments" / "r2_5b"

SCENARIOS = ["hover", "circle", "demo"]
BANDWIDTHS_HZ = [2.0, 5.0, 10.0]

NPERSEG = 1024
NOVERLAP = 768

HARMONICS = [1, 2, 3]

# NgÆ°á»¡ng kiá»ƒm tra nÄƒng lÆ°á»£ng true sau khi bá» DC.
# Chá»‰ dÃ¹ng Ä‘á»ƒ trÃ¡nh diá»…n giáº£i tá»· lá»‡ khi tÃ­n hiá»‡u gáº§n báº±ng 0.
TRUE_RMS_FLOOR = 1e-8


def load_data(scenario):
    input_path = DATA_DIR / f"{scenario}_input.npz"
    truth_path = DATA_DIR / f"{scenario}_truth.npz"

    with np.load(input_path, allow_pickle=True) as d:
        t = d["t"].astype(float)
        motor_speed = d["motor_speed"].astype(float)
        meta = d["meta"].item()

    with np.load(truth_path, allow_pickle=True) as d:
        gyro_true = d["gyro_true"].astype(float)
        gyro_vib = d["gyro_vib"].astype(float)

    if isinstance(meta, str):
        meta = json.loads(meta)

    fs = float(meta.get("fs_hz", meta.get("fs")))

    assert gyro_true.shape == gyro_vib.shape
    assert gyro_true.shape == (len(t), 3)
    assert motor_speed.shape == (len(t), 4)

    return t, motor_speed, gyro_true, gyro_vib, fs


def compute_stft(x, fs):
    # Loáº¡i bá» DC Ä‘á»ƒ táº­p trung vÃ o thÃ nh pháº§n biáº¿n thiÃªn.
    x = x - np.mean(x)

    f, frame_t, z = signal.stft(
        x,
        fs=fs,
        window="hann",
        nperseg=NPERSEG,
        noverlap=NOVERLAP,
        nfft=NPERSEG,
        boundary=None,
        padded=False,
    )

    power = np.abs(z) ** 2
    return f, frame_t, power


def build_harmonic_mask(
    frequencies,
    frame_t,
    sample_t,
    motor_speed,
    fs,
    bandwidth,
):
    # Chá»n RPM táº¡i tÃ¢m má»—i STFT frame.
    sample_idx = np.clip(
        np.rint(frame_t * fs).astype(int),
        0,
        len(sample_t) - 1,
    )

    rpm = motor_speed[sample_idx] * 60.0 / (2.0 * np.pi)

    mask = np.zeros(
        (len(frequencies), len(frame_t)),
        dtype=bool,
    )

    for k in HARMONICS:
        harmonic_freq = k * rpm / 60.0

        for motor_idx in range(4):
            track = harmonic_freq[:, motor_idx]

            mask |= (
                np.abs(
                    frequencies[:, None] - track[None, :]
                ) <= bandwidth
            )

    return mask


def analyze_axis(
    scenario,
    axis,
    t,
    motor_speed,
    gyro_true,
    gyro_vib,
    fs,
):
    f, frame_t, p_true = compute_stft(
        gyro_true[:, axis], fs
    )

    f_vib, frame_t_vib, p_vib = compute_stft(
        gyro_vib[:, axis], fs
    )

    assert np.allclose(f, f_vib)
    assert np.allclose(frame_t, frame_t_vib)

    true_total = np.sum(p_true)
    vib_total = np.sum(p_vib)

    true_rms = np.sqrt(np.mean(
        (gyro_true[:, axis] - np.mean(gyro_true[:, axis])) ** 2
    ))

    rows = []

    for bandwidth in BANDWIDTHS_HZ:
        mask = build_harmonic_mask(
            f,
            frame_t,
            t,
            motor_speed,
            fs,
            bandwidth,
        )

        true_inside = np.sum(p_true[mask])
        vib_inside = np.sum(p_vib[mask])

        if true_rms < TRUE_RMS_FLOOR or true_total <= 0:
            tmor = np.nan
            status = "LOW_TRUE_ENERGY"
        else:
            tmor = true_inside / true_total
            status = "OK"

        vcr = (
            vib_inside / vib_total
            if vib_total > 0 else np.nan
        )

        rows.append({
            "scenario": scenario,
            "axis": "XYZ"[axis],
            "bandwidth_hz": bandwidth,
            "true_rms": true_rms,
            "true_energy_total": true_total,
            "vib_energy_total": vib_total,
            "true_energy_inside": true_inside,
            "vib_energy_inside": vib_inside,
            "TMOR": tmor,
            "VCR": vcr,
            "status": status,
        })

    return rows


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    all_rows = []

    for scenario in SCENARIOS:
        t, motor_speed, gyro_true, gyro_vib, fs = (
            load_data(scenario)
        )

        scenario_rows = []

        for axis in range(3):
            scenario_rows.extend(
                analyze_axis(
                    scenario,
                    axis,
                    t,
                    motor_speed,
                    gyro_true,
                    gyro_vib,
                    fs,
                )
            )

        all_rows.extend(scenario_rows)
        print(
            f"[DONE] {scenario}: "
            f"{len(scenario_rows)} rows"
        )

    df = pd.DataFrame(all_rows)

    csv_path = OUT_DIR / "r2_5_overlap_metrics.csv"
    df.to_csv(csv_path, index=False)

    print("\n========== R2.5 SUMMARY ==========")
    print(f"Output: {OUT_DIR}")
    print(f"Rows: {len(df)}")

    for scenario in SCENARIOS:
        print(f"\n--- {scenario.upper()} ---")

        subset = df[df["scenario"] == scenario]

        print(
            subset[
                [
                    "axis",
                    "bandwidth_hz",
                    "TMOR",
                    "VCR",
                    "true_rms",
                    "status",
                ]
            ].to_string(index=False)
        )


if __name__ == "__main__":
    main()
