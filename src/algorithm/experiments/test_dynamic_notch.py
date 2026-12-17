import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from src.algorithm.filters.dynamic_notch import DynamicNotchBiquad


def fit_component(signal, frequency, fs):
    """Remove the least-squares sinusoidal component at a known frequency."""
    t = np.arange(len(signal)) / fs

    basis = np.column_stack([
        np.sin(2 * np.pi * frequency * t),
        np.cos(2 * np.pi * frequency * t)
    ])

    coeff, *_ = np.linalg.lstsq(basis, signal, rcond=None)
    component = basis @ coeff
    amplitude = np.linalg.norm(coeff)

    return component, amplitude


def main():
    fs = 2000.0
    duration = 10.0
    q = 20.0

    f_motion = 30.0
    f_start = 145.0
    f_end = 155.0

    n = int(fs * duration)
    t = np.arange(n) / fs

    # Linear RPM-related frequency sweep.
    f_inst = np.linspace(f_start, f_end, n)

    # Generate vibration phase from instantaneous frequency.
    phase = 2 * np.pi * np.concatenate(
        ([0.0], np.cumsum(f_inst[:-1]))
    ) / fs

    motion = np.sin(2 * np.pi * f_motion * t)
    vibration = 0.5 * np.sin(phase)
    x = motion + vibration

    # Dynamic notch: center frequency updated every sample.
    dynamic_filter = DynamicNotchBiquad(fs=fs, q=q)
    y_dynamic = dynamic_filter.process(x, f0=f_inst)

    # Fixed notch at the midpoint, used as a comparison.
    fixed_filter = DynamicNotchBiquad(fs=fs, q=q)
    y_fixed = fixed_filter.process(x, f0=150.0)

    # Ignore the first two seconds to reduce startup transient influence.
    start = int(2.0 * fs)

    x_eval = x[start:]
    dynamic_eval = y_dynamic[start:]
    fixed_eval = y_fixed[start:]

    motion_input, amp_input = fit_component(
        x_eval, f_motion, fs
    )
    motion_dynamic, amp_dynamic = fit_component(
        dynamic_eval, f_motion, fs
    )
    motion_fixed, amp_fixed = fit_component(
        fixed_eval, f_motion, fs
    )

    # Residual after removing the fitted 30 Hz motion component.
    residual_input = x_eval - motion_input
    residual_dynamic = dynamic_eval - motion_dynamic
    residual_fixed = fixed_eval - motion_fixed

    rms_input = np.sqrt(np.mean(residual_input ** 2))
    rms_dynamic = np.sqrt(np.mean(residual_dynamic ** 2))
    rms_fixed = np.sqrt(np.mean(residual_fixed ** 2))

    dynamic_gain = rms_dynamic / rms_input
    fixed_gain = rms_fixed / rms_input

    print("\n===== DYNAMIC NOTCH TEST =====")
    print(f"Sampling frequency : {fs:.1f} Hz")
    print(f"Frequency sweep    : {f_start:.1f} -> {f_end:.1f} Hz")
    print(f"Q                  : {q:.1f}")
    print("Update rate        : Every sample")

    print("\n--- Motion preservation ---")
    print(f"Input amplitude    : {amp_input:.6f}")
    print(f"Dynamic output     : {amp_dynamic:.6f}")
    print(f"Dynamic gain       : {amp_dynamic / amp_input:.6f}")
    print(f"Fixed output       : {amp_fixed:.6f}")
    print(f"Fixed gain         : {amp_fixed / amp_input:.6f}")

    print("\n--- Vibration residual ---")
    print(f"Input residual RMS : {rms_input:.6f}")
    print(f"Dynamic residual   : {rms_dynamic:.6f}")
    print(f"Fixed residual     : {rms_fixed:.6f}")
    print(f"Dynamic residual gain: {dynamic_gain:.6f}")
    print(f"Fixed residual gain  : {fixed_gain:.6f}")

    print("\n--- Numerical stability ---")
    print(f"Dynamic finite     : {np.all(np.isfinite(y_dynamic))}")
    print(f"Fixed finite       : {np.all(np.isfinite(y_fixed))}")
    print(f"Dynamic max abs    : {np.max(np.abs(y_dynamic)):.6f}")

    checks = {
        "Dynamic motion gain between 0.95 and 1.05":
            0.95 <= amp_dynamic / amp_input <= 1.05,
        "Dynamic residual lower than fixed residual":
            rms_dynamic < rms_fixed,
        "Dynamic output finite":
            np.all(np.isfinite(y_dynamic)),
    }

    print("\n--- Basic acceptance ---")
    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    print(f"\nResult: {sum(checks.values())}/{len(checks)} PASS")


if __name__ == "__main__":
    main()
