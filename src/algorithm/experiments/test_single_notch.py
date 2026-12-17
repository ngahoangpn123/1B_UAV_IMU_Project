import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from src.algorithm.filters.dynamic_notch import DynamicNotchBiquad


def amplitude(signal, frequency, fs):
    """Estimate sinusoidal amplitude by least-squares fitting."""

    t = np.arange(len(signal)) / fs

    matrix = np.column_stack([
        np.sin(2 * np.pi * frequency * t),
        np.cos(2 * np.pi * frequency * t)
    ])

    coeff, *_ = np.linalg.lstsq(matrix, signal, rcond=None)

    return np.sqrt(coeff[0] ** 2 + coeff[1] ** 2)


def main():
    fs = 2000.0
    duration = 10.0

    f_motion = 30.0
    f_vibration = 150.0

    q = 20.0

    t = np.arange(int(fs * duration)) / fs

    motion = np.sin(2 * np.pi * f_motion * t)
    vibration = 0.5 * np.sin(2 * np.pi * f_vibration * t)

    x = motion + vibration

    notch = DynamicNotchBiquad(fs=fs, q=q)
    y = notch.process(x, f0=f_vibration)

    # Ignore startup transient.
    start = int(2.0 * fs)

    x_eval = x[start:]
    y_eval = y[start:]
    t_eval = t[start:]

    input_motion = amplitude(x_eval, f_motion, fs)
    output_motion = amplitude(y_eval, f_motion, fs)

    input_vibration = amplitude(x_eval, f_vibration, fs)
    output_vibration = amplitude(y_eval, f_vibration, fs)

    motion_gain = output_motion / input_motion
    vibration_gain = output_vibration / input_vibration

    vibration_attenuation_db = 20 * np.log10(
        max(vibration_gain, 1e-15)
    )

    motion_change_db = 20 * np.log10(
        max(motion_gain, 1e-15)
    )

    print("\n===== SINGLE NOTCH TEST =====")
    print(f"Sampling frequency : {fs:.1f} Hz")
    print(f"Notch frequency    : {f_vibration:.1f} Hz")
    print(f"Q                  : {q:.1f}")

    print("\n--- Motion component ---")
    print(f"Input amplitude    : {input_motion:.6f}")
    print(f"Output amplitude   : {output_motion:.6f}")
    print(f"Gain               : {motion_gain:.6f}")
    print(f"Change             : {motion_change_db:.3f} dB")

    print("\n--- Vibration component ---")
    print(f"Input amplitude    : {input_vibration:.6f}")
    print(f"Output amplitude   : {output_vibration:.6f}")
    print(f"Gain               : {vibration_gain:.6f}")
    print(f"Attenuation        : {vibration_attenuation_db:.3f} dB")

    print("\n--- Numerical stability ---")
    print(f"Output finite      : {np.all(np.isfinite(y))}")
    print(f"Maximum abs output : {np.max(np.abs(y)):.6f}")

    print("\n--- Basic acceptance ---")

    checks = {
        "Motion preserved (gain > 0.95)": motion_gain > 0.95,
        "Vibration reduced (gain < 0.1)": vibration_gain < 0.1,
        "No NaN/Inf": np.all(np.isfinite(y)),
    }

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    print(f"\nResult: {sum(checks.values())}/{len(checks)} PASS")


if __name__ == "__main__":
    main()
