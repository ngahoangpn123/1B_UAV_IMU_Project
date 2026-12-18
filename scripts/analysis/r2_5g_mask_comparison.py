
import numpy as np
import pandas as pd
from pathlib import Path
from scipy.signal import stft

# ============================================================
# R2.5-G: CENTER vs SWEPT MASK + MASK COVERAGE
# ============================================================

ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT / "data" / "tests" / "t11_test"
OUT_DIR = ROOT / "artifacts" / "experiments" / "r2_5g"

OUT_DIR.mkdir(parents=True, exist_ok=True)

SCENARIOS = ["hover", "circle", "demo"]

NPERSEG = 1024
NOVERLAP = 768
HOP = NPERSEG - NOVERLAP

BANDWIDTHS_HZ = [2.0, 5.0, 10.0]
HARMONICS = [1, 2, 3]   

TRUE_RMS_FLOOR = 1e-8


# ============================================================
# LOAD DATA
# ============================================================

def load_data(scenario):

    input_path = DATA_DIR / f"{scenario}_input.npz"
    truth_path = DATA_DIR / f"{scenario}_truth.npz"

    input_data = np.load(input_path, allow_pickle=True)
    truth_data = np.load(truth_path, allow_pickle=True)

    meta = input_data["meta"]

    if isinstance(meta, np.ndarray):
        meta = meta.item()

    if isinstance(meta, bytes):
        meta = meta.decode("utf-8")

    if isinstance(meta, str):
        import json
        meta = json.loads(meta)

    fs = float(meta.get("fs_hz", meta.get("fs")))

    t = input_data["t"]
    motor_speed = input_data["motor_speed"]

    gyro_true = truth_data["gyro_true"]
    gyro_vib = truth_data["gyro_vib"]

    return t, motor_speed, gyro_true, gyro_vib, fs


# ============================================================
# COMPUTE STFT
# ============================================================

def compute_stft(x, fs):

    frequencies, frame_t, z = stft(
        x,
        fs=fs,
        window="hann",
        nperseg=NPERSEG,
        noverlap=NOVERLAP,
        nfft=NPERSEG,
        detrend="constant",
        return_onesided=True,
        boundary=None,
        padded=False,
    )

    power = np.abs(z) ** 2

    return frequencies, frame_t, power


# ============================================================
# BUILD CENTER / SWEPT MASK
# ============================================================

def build_harmonic_mask(
    frequencies,
    frame_t,
    sample_t,
    motor_speed,
    fs,
    bandwidth,
    method="center",
):

    mask = np.zeros(
        (len(frequencies), len(frame_t)),
        dtype=bool,
    )

    for frame_idx, center_t in enumerate(frame_t):

        if method == "center":

            sample_idx = np.clip(
                int(round(center_t * fs)),
                0,
                len(sample_t) - 1,
            )

            rpm = (
                motor_speed[sample_idx]
                * 60.0 / (2.0 * np.pi)
            )

            for k in HARMONICS:

                harmonic_freq = k * rpm / 60.0

                for motor_idx in range(4):

                    center_freq = harmonic_freq[motor_idx]

                    mask[:, frame_idx] |= (
                        np.abs(frequencies - center_freq)
                        <= bandwidth
                    )

        elif method == "swept":

            center_idx = int(round(center_t * fs))

            start = max(
                0,
                center_idx - NPERSEG // 2,
            )

            end = min(
                len(sample_t),
                start + NPERSEG,
            )

            rpm_frame = (
                motor_speed[start:end]
                * 60.0 / (2.0 * np.pi)
            )

            for k in HARMONICS:

                harmonic_freq = k * rpm_frame / 60.0

                for motor_idx in range(4):

                    f_min = np.min(
                        harmonic_freq[:, motor_idx]
                    )

                    f_max = np.max(
                        harmonic_freq[:, motor_idx]
                    )

                    mask[:, frame_idx] |= (
                        (frequencies >= f_min - bandwidth)
                        & (frequencies <= f_max + bandwidth)
                    )

        else:

            raise ValueError(
                f"Unknown mask method: {method}"
            )

    return mask


# ============================================================
# ANALYZE ONE AXIS
# ============================================================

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
        gyro_true[:, axis],
        fs,
    )

    _, _, p_vib = compute_stft(
        gyro_vib[:, axis],
        fs,
    )

    true_total = np.sum(p_true)
    vib_total = np.sum(p_vib)

    true_rms = np.sqrt(
        np.mean(gyro_true[:, axis] ** 2)
    )

    rows = []

    for method in ["center", "swept"]:

        for bandwidth in BANDWIDTHS_HZ:

            mask = build_harmonic_mask(
                f,
                frame_t,
                t,
                motor_speed,
                fs,
                bandwidth,
                method=method,
            )

            # --------------------------------------------
            # ENERGY INSIDE MASK
            # --------------------------------------------

            true_inside = np.sum(p_true[mask])
            vib_inside = np.sum(p_vib[mask])

            # --------------------------------------------
            # TMOR
            # --------------------------------------------

            if (
                true_rms < TRUE_RMS_FLOOR
                or true_total <= 0
            ):

                tmor = np.nan
                status = "LOW_TRUE_ENERGY"

            else:

                tmor = true_inside / true_total
                status = "OK"

            # --------------------------------------------
            # VCR
            # --------------------------------------------

            if vib_total > 0:
                vcr = vib_inside / vib_total
            else:
                vcr = np.nan

            # --------------------------------------------
            # MASK COVERAGE
            # --------------------------------------------

            coverage_per_frame = np.mean(
                mask,
                axis=0,
            )

            coverage_mean = np.mean(
                coverage_per_frame
            )

            coverage_p90 = np.percentile(
                coverage_per_frame,
                90,
            )

            coverage_p95 = np.percentile(
                coverage_per_frame,
                95,
            )

            # --------------------------------------------
            # SAVE ROW
            # --------------------------------------------

            rows.append({

                "scenario": scenario,
                "axis": "XYZ"[axis],
                "mask_method": method,
                "bandwidth_hz": bandwidth,

                "true_rms": true_rms,

                "TMOR": tmor,
                "VCR": vcr,

                "mask_coverage_mean": coverage_mean,
                "mask_coverage_p90": coverage_p90,
                "mask_coverage_p95": coverage_p95,

                "status": status,
            })

    return rows


# ============================================================
# MAIN
# ============================================================

def main():

    all_rows = []

    for scenario in SCENARIOS:

        print("\n" + "=" * 60)
        print(f"SCENARIO: {scenario.upper()}")
        print("=" * 60)

        t, motor_speed, gyro_true, gyro_vib, fs = (
            load_data(scenario)
        )

        print(f"Sampling frequency: {fs} Hz")
        print(f"Frame duration: {NPERSEG / fs:.3f} s")
        print(f"Frequency resolution: {fs / NPERSEG:.3f} Hz")

        for axis in range(3):

            rows = analyze_axis(
                scenario,
                axis,
                t,
                motor_speed,
                gyro_true,
                gyro_vib,
                fs,
            )

            all_rows.extend(rows)

    # ========================================================
    # SAVE CSV
    # ========================================================

    df = pd.DataFrame(all_rows)

    output_path = (
        OUT_DIR / "r2_5_overlap_metrics.csv"
    )

    df.to_csv(
        output_path,
        index=False,
    )

    print("\n" + "=" * 60)
    print("RESULT SUMMARY: BANDWIDTH = 5 Hz")
    print("=" * 60)

    summary = df[
        df["bandwidth_hz"] == 5.0
    ][
        [
            "scenario",
            "axis",
            "mask_method",
            "TMOR",
            "VCR",
            "mask_coverage_mean",
            "mask_coverage_p90",
            "mask_coverage_p95",
        ]
    ]

    print(
        summary.to_string(
            index=False,
            float_format=lambda x: f"{x:.6f}",
        )
    )

    print("\nSaved:", output_path)


if __name__ == "__main__":
    main()
