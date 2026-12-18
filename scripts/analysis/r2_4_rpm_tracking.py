
import json
from pathlib import Path

import numpy as np
from scipy.signal import periodogram

ROOT = Path(".")
DATA_DIR = ROOT / "data" / "tests" / "t11_test"

SCENARIOS = ["hover", "circle", "demo"]

FS_EXPECTED = 2000.0
WINDOW_SEC = 2.0
HOP_SEC = 1.0
HARMONICS = [1, 2, 3]

# TÃ¬m peak trong vÃ¹ng lÃ¢n cáº­n harmonic dá»± Ä‘oÃ¡n.
# VÃ¹ng tÃ¬m kiáº¿m má»Ÿ rá»™ng theo biáº¿n thiÃªn RPM trong cá»­a sá»•.
MIN_SEARCH_BAND_HZ = 3.0
RPM_STD_MULTIPLIER = 2.0


def parse_meta(value):
    meta = value.item()

    if isinstance(meta, bytes):
        meta = meta.decode("utf-8")

    if isinstance(meta, str):
        meta = json.loads(meta)

    return meta


def load_data(scenario):
    input_path = DATA_DIR / f"{scenario}_input.npz"
    truth_path = DATA_DIR / f"{scenario}_truth.npz"

    if not input_path.exists() or not truth_path.exists():
        raise FileNotFoundError(
            f"Missing input/truth NPZ for scenario: {scenario}"
        )

    with np.load(input_path, allow_pickle=True) as inp, \
         np.load(truth_path, allow_pickle=True) as truth:

        meta = parse_meta(inp["meta"])
        fs = float(meta["fs"])

        data = {
            "fs": fs,
            "t": inp["t"].copy(),
            "motor_speed": inp["motor_speed"].copy(),
            "gyro_vib": truth["gyro_vib"].copy(),
        }

    return data


def analyze_window(x, fs, predicted_f, search_band):
    frequencies, psd = periodogram(
        x,
        fs=fs,
        window="hann",
        detrend="constant",
        scaling="density"
    )

    low = max(1.0, predicted_f - search_band)
    high = min(fs / 2 - 1.0, predicted_f + search_band)

    mask = (frequencies >= low) & (frequencies <= high)

    if not np.any(mask):
        return np.nan, np.nan, np.nan

    local_indices = np.where(mask)[0]
    peak_index = local_indices[np.argmax(psd[mask])]

    observed_f = float(frequencies[peak_index])
    peak_psd = float(psd[peak_index])
    error = observed_f - predicted_f

    return observed_f, peak_psd, error


def main():
    print("=" * 110)
    print("R2.4 - RPM / VIBRATION TRACKING")
    print("=" * 110)

    window_n = int(WINDOW_SEC * FS_EXPECTED)
    hop_n = int(HOP_SEC * FS_EXPECTED)

    all_results = []

    for scenario in SCENARIOS:
        data = load_data(scenario)

        fs = data["fs"]
        t = data["t"]
        motor_speed = data["motor_speed"]
        gyro_vib = data["gyro_vib"]

        if not np.isclose(fs, FS_EXPECTED):
            raise ValueError(f"{scenario}: unexpected fs={fs}")

        if not (
            len(t) == len(motor_speed) == len(gyro_vib)
        ):
            raise ValueError(f"{scenario}: inconsistent array lengths")

        print(f"\nSCENARIO: {scenario.upper()}")
        print("-" * 110)
        print(
            "window  time(s)  meanRPM  rpmStd  motorSpread  "
            "axis  harmonic  predictedHz  observedHz  errorHz"
        )

        scenario_results = []

        for start in range(0, len(t) - window_n + 1, hop_n):
            end = start + window_n

            rpm = motor_speed[start:end] * 60.0 / (2.0 * np.pi)

            # Mean RPM cá»§a tá»«ng motor trong cá»­a sá»•.
            motor_mean = np.mean(rpm, axis=0)

            # GiÃ¡ trá»‹ Ä‘áº¡i diá»‡n chung cho bá»‘n motor.
            mean_rpm = float(np.mean(motor_mean))
            rpm_std = float(np.std(rpm))
            motor_spread = float(np.std(motor_mean))

            center_time = float(
                (t[start] + t[end - 1]) / 2.0
            )

            for harmonic in HARMONICS:
                predicted_f = harmonic * mean_rpm / 60.0

                # Má»Ÿ rá»™ng vÃ¹ng tÃ¬m kiáº¿m náº¿u RPM biáº¿n thiÃªn máº¡nh.
                rpm_band = (
                    RPM_STD_MULTIPLIER
                    * harmonic
                    * rpm_std / 60.0
                )

                search_band = max(
                    MIN_SEARCH_BAND_HZ,
                    rpm_band
                )

                for axis_index, axis in enumerate(["X", "Y", "Z"]):
                    signal_window = gyro_vib[
                        start:end, axis_index
                    ]

                    observed_f, peak_psd, error = analyze_window(
                        signal_window,
                        fs,
                        predicted_f,
                        search_band
                    )

                    row = {
                        "scenario": scenario,
                        "window": start // hop_n,
                        "time": center_time,
                        "mean_rpm": mean_rpm,
                        "rpm_std": rpm_std,
                        "motor_spread": motor_spread,
                        "axis": axis,
                        "harmonic": harmonic,
                        "predicted_hz": predicted_f,
                        "observed_hz": observed_f,
                        "error_hz": error,
                        "peak_psd": peak_psd,
                        "search_band": search_band,
                    }

                    scenario_results.append(row)
                    all_results.append(row)

                    print(
                        f"{row['window']:>6} "
                        f"{center_time:>8.2f} "
                        f"{mean_rpm:>8.1f} "
                        f"{rpm_std:>7.1f} "
                        f"{motor_spread:>11.2f} "
                        f"{axis:>5} "
                        f"{harmonic:>9} "
                        f"{predicted_f:>12.2f} "
                        f"{observed_f:>11.2f} "
                        f"{error:>9.2f}"
                    )

        print(f"\n{scenario}: windows={len(range(0, len(t)-window_n+1, hop_n))}")

    print("\n" + "=" * 110)
    print("SUMMARY: ABSOLUTE FREQUENCY ERROR")
    print("=" * 110)
    print("scenario  axis  harmonic  windows  MAE_Hz  median_abs_error_Hz")

    for scenario in SCENARIOS:
        for axis in ["X", "Y", "Z"]:
            for harmonic in HARMONICS:
                selected = [
                    r for r in all_results
                    if r["scenario"] == scenario
                    and r["axis"] == axis
                    and r["harmonic"] == harmonic
                    and np.isfinite(r["error_hz"])
                ]

                if not selected:
                    continue

                errors = np.abs([
                    r["error_hz"] for r in selected
                ])

                print(
                    f"{scenario:>9} "
                    f"{axis:>5} "
                    f"{harmonic:>9} "
                    f"{len(errors):>8} "
                    f"{np.mean(errors):>7.2f} "
                    f"{np.median(errors):>19.2f}"
                )

    print("\nR2.4 ANALYSIS COMPLETED")
    print("No filtering was applied.")
    print("")


if __name__ == "__main__":
    main()
