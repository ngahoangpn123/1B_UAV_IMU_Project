
import numpy as np

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.algorithm.filters.dynamic_notch import (
    DynamicHarmonicNotch
)


def fit_amplitude(signal, frequency, fs):
    """
    Estimate sinusoidal amplitude using least-squares fitting.

    Model:
        x(t) = a*cos(2*pi*f*t) + b*sin(2*pi*f*t) + c
    """

    signal = np.asarray(signal, dtype=float)

    t = np.arange(len(signal)) / fs

    omega = 2.0 * np.pi * frequency

    design = np.column_stack([
        np.cos(omega * t),
        np.sin(omega * t),
        np.ones(len(signal))
    ])

    coefficients, _, _, _ = np.linalg.lstsq(
        design,
        signal,
        rcond=None
    )

    amplitude = np.sqrt(
        coefficients[0] ** 2
        + coefficients[1] ** 2
    )

    return coefficients, amplitude


def generate_test_data(fs, duration):
    """
    Generate synthetic three-axis motion and motor vibration.

    Four motors:
        140, 145, 155, 160 Hz nominal frequencies.

    Three harmonics per motor.
    """

    n = int(fs * duration)

    t = np.arange(n) / fs

    # --------------------------------------------------
    # 1. Motor frequencies
    # --------------------------------------------------

    base_frequencies = np.array([
        140.0,
        145.0,
        155.0,
        160.0
    ])

    motor_frequencies = np.zeros((n, 4))

    for motor in range(4):

        motor_frequencies[:, motor] = (
            base_frequencies[motor]
            + 2.0 * np.sin(
                2.0 * np.pi * 0.15 * t
                + motor * np.pi / 4.0
            )
        )

    # Convert Hz to rad/s.
    motor_speed = (
        2.0 * np.pi * motor_frequencies
    )

    # --------------------------------------------------
    # 2. True motion
    # --------------------------------------------------

    motion_amplitudes = np.array([
        1.0,
        0.8,
        0.6
    ])

    motion_phases = np.array([
        0.0,
        0.4,
        0.8
    ])

    motion_frequency = 30.0

    motion = np.zeros((n, 3))

    for axis in range(3):

        motion[:, axis] = (
            motion_amplitudes[axis]
            * np.sin(
                2.0 * np.pi * motion_frequency * t
                + motion_phases[axis]
            )
        )

    # --------------------------------------------------
    # 3. Generate motor vibration
    # --------------------------------------------------

    vibration = np.zeros((n, 3))

    harmonic_amplitudes = [
        0.12,
        0.12,
        0.12
    ]

    axis_gains = np.array([
        1.0,
        0.8,
        0.5
    ])

    for motor in range(4):

        # Integrate instantaneous frequency to obtain phase.
        phase = (
            2.0 * np.pi
            * np.cumsum(motor_frequencies[:, motor])
            / fs
        )

        for harmonic in range(1, 4):

            amplitude = harmonic_amplitudes[
                harmonic - 1
            ]

            vibration_component = (
                amplitude
                * np.sin(
                    harmonic * phase
                    + motor * 0.7
                    + harmonic * 0.3
                )
            )

            vibration += (
                vibration_component[:, None]
                * axis_gains[None, :]
            )

    # --------------------------------------------------
    # 4. Measured signal
    # --------------------------------------------------

    gyro_meas = motion + vibration

    return (
        t,
        motor_speed,
        motion,
        vibration,
        gyro_meas
    )


def main():

    # --------------------------------------------------
    # Experiment configuration
    # --------------------------------------------------

    fs = 2000.0
    duration = 10.0
    q = 20.0

    print("===== CASCADE 12 NOTCH TEST =====")

    print(f"Sampling frequency : {fs:.1f} Hz")
    print("Motors             : 4")
    print("Harmonics/motor    : 3")
    print("Total notches      : 12 per axis")
    print(f"Q                  : {q:.1f}")

    # --------------------------------------------------
    # Generate input
    # --------------------------------------------------

    (
        t,
        motor_speed,
        motion,
        vibration,
        gyro_meas
    ) = generate_test_data(fs, duration)

    # --------------------------------------------------
    # Filter combined signal
    # --------------------------------------------------

    combined_filter = DynamicHarmonicNotch(
        fs=fs,
        q=q
    )

    gyro_filt = combined_filter.process(
        gyro_meas,
        motor_speed
    )

    # --------------------------------------------------
    # Filter motion independently
    # --------------------------------------------------

    motion_filter = DynamicHarmonicNotch(
        fs=fs,
        q=q
    )

    motion_filt = motion_filter.process(
        motion,
        motor_speed
    )

    # --------------------------------------------------
    # Filter vibration independently
    # --------------------------------------------------

    vibration_filter = DynamicHarmonicNotch(
        fs=fs,
        q=q
    )

    vibration_filt = vibration_filter.process(
        vibration,
        motor_speed
    )

    # --------------------------------------------------
    # Ignore initial transient
    # --------------------------------------------------

    start = int(2.0 * fs)

    motion_eval = motion[start:]
    motion_filt_eval = motion_filt[start:]

    vibration_eval = vibration[start:]
    vibration_filt_eval = vibration_filt[start:]

    # --------------------------------------------------
    # Motion preservation
    # --------------------------------------------------

    motion_input_amp = []
    motion_output_amp = []

    for axis in range(3):

        _, amp_in = fit_amplitude(
            motion_eval[:, axis],
            30.0,
            fs
        )

        _, amp_out = fit_amplitude(
            motion_filt_eval[:, axis],
            30.0,
            fs
        )

        motion_input_amp.append(amp_in)
        motion_output_amp.append(amp_out)

    motion_input_amp = np.array(motion_input_amp)
    motion_output_amp = np.array(motion_output_amp)

    motion_gain = (
        motion_output_amp
        / np.maximum(motion_input_amp, 1e-15)
    )

    # --------------------------------------------------
    # Vibration residual
    # --------------------------------------------------

    input_rms = np.sqrt(
        np.mean(vibration_eval ** 2, axis=0)
    )

    output_rms = np.sqrt(
        np.mean(vibration_filt_eval ** 2, axis=0)
    )

    residual_gain = (
        output_rms
        / np.maximum(input_rms, 1e-15)
    )

    # --------------------------------------------------
    # Numerical stability
    # --------------------------------------------------

    finite_output = np.all(
        np.isfinite(gyro_filt)
    )

    max_abs_output = np.max(
        np.abs(gyro_filt)
    )

    # --------------------------------------------------
    # Print results
    # --------------------------------------------------

    print("\n--- Motion preservation ---")

    for axis, name in enumerate(["X", "Y", "Z"]):

        print(
            f"{name}: "
            f"input={motion_input_amp[axis]:.6f}, "
            f"output={motion_output_amp[axis]:.6f}, "
            f"gain={motion_gain[axis]:.6f}"
        )

    print("\n--- Vibration residual ---")

    for axis, name in enumerate(["X", "Y", "Z"]):

        print(
            f"{name}: "
            f"input RMS={input_rms[axis]:.6f}, "
            f"output RMS={output_rms[axis]:.6f}, "
            f"gain={residual_gain[axis]:.6f}"
        )

    print("\n--- Numerical stability ---")

    print(f"Output finite      : {finite_output}")
    print(f"Maximum abs output : {max_abs_output:.6f}")

    # --------------------------------------------------
    # Acceptance criteria
    # --------------------------------------------------

    motion_pass = np.all(
        (motion_gain >= 0.95)
        & (motion_gain <= 1.05)
    )

    residual_pass = np.all(
        residual_gain < 1.0
    )

    stability_pass = finite_output

    print("\n--- Basic acceptance ---")

    print(
        "Motion gain within 0.95-1.05: "
        f"{'PASS' if motion_pass else 'FAIL'}"
    )

    print(
        "Residual reduced on all axes: "
        f"{'PASS' if residual_pass else 'FAIL'}"
    )

    print(
        "Output finite: "
        f"{'PASS' if stability_pass else 'FAIL'}"
    )

    total_pass = sum([
        motion_pass,
        residual_pass,
        stability_pass
    ])

    print(f"\nResult: {total_pass}/3 PASS")


if __name__ == "__main__":
    main()
