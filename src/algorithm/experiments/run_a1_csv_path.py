
import json
import time
import sys
from pathlib import Path

import numpy as np

# Add project root to Python module search path.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.algorithm.filters.dynamic_notch import (
    DynamicHarmonicNotch
)


def load_input(path):
    """Load Common Data input without accessing ground truth."""

    data = np.load(path, allow_pickle=True)

    required = [
        "meta",
        "t",
        "gyro_meas",
        "motor_speed"
    ]

    for key in required:
        if key not in data.files:
            raise KeyError(f"Missing required input key: {key}")

    meta = data["meta"].item()

    if isinstance(meta, str):
        meta = json.loads(meta)

    fs = float(meta.get("fs_hz", meta.get("fs")))

    t = np.asarray(data["t"], dtype=float)
    gyro_meas = np.asarray(data["gyro_meas"], dtype=float)
    motor_speed = np.asarray(data["motor_speed"], dtype=float)

    if gyro_meas.shape != (len(t), 3):
        raise ValueError("gyro_meas must have shape (N, 3).")

    if motor_speed.shape != (len(t), 4):
        raise ValueError("motor_speed must have shape (N, 4).")

    if not np.all(np.isfinite(t)):
        raise ValueError("Timestamp contains NaN or Inf.")

    if not np.all(np.isfinite(gyro_meas)):
        raise ValueError("gyro_meas contains NaN or Inf.")

    if not np.all(np.isfinite(motor_speed)):
        raise ValueError("motor_speed contains NaN or Inf.")

    if fs <= 0:
        raise ValueError("Invalid sampling frequency.")

    return t, gyro_meas, motor_speed, fs


def main():

    input_path = (
        PROJECT_ROOT
        / "data"
        / "tests"
        / "t11_test"
        / "csv_path_input.npz"
    )

    output_dir = (
        PROJECT_ROOT
        / "artifacts" / "experiments"
        / "r6_5"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    output_path = output_dir / "csv_path_a1_q20.npz"

    print("===== A1 COMMON DATA RUN =====")

    print("\n--- Load input ---")

    t, gyro_meas, motor_speed, fs = load_input(
        input_path
    )

    print(f"Input file       : {input_path}")
    print(f"Sampling rate    : {fs:.1f} Hz")
    print(f"Samples          : {len(t)}")
    print(f"Duration         : {t[-1] - t[0]:.3f} s")
    print(f"Gyro shape       : {gyro_meas.shape}")
    print(f"Motor speed shape: {motor_speed.shape}")

    # --------------------------------------------------
    # Run A1: Dynamic Harmonic Notch, Q = 20
    # --------------------------------------------------

    print("\n--- Run A1 ---")

    q = 20.0

    algorithm = DynamicHarmonicNotch(
        fs=fs,
        q=q,
        num_motors=4,
        num_harmonics=3
    )

    start_time = time.perf_counter()

    gyro_filt = algorithm.process(
        gyro_meas,
        motor_speed
    )

    elapsed = time.perf_counter() - start_time

    print(f"Algorithm        : Dynamic Harmonic Notch")
    print(f"Q                : {q}")
    print(f"Elapsed time     : {elapsed:.6f} s")
    print(f"Output shape     : {gyro_filt.shape}")
    print(
        f"Output finite    : "
        f"{np.all(np.isfinite(gyro_filt))}"
    )

    # --------------------------------------------------
    # Output metadata
    # --------------------------------------------------

    output_meta = {
        "team": "TBD",
        "method_name": "Dynamic_Harmonic_Notch_Q20",
        "uses_rpm": True,
        "interface_version": "0.2.3"
    }

    # --------------------------------------------------
    # Save output
    # --------------------------------------------------

    np.savez_compressed(
        output_path,
        gyro_filt=gyro_filt,
        meta=json.dumps(output_meta)
    )

    print("\n--- Saved output ---")
    print(f"Output file      : {output_path}")
    print(f"Output keys      : gyro_filt, meta")
    print(f"Metadata         : {json.dumps(output_meta)}")

    print("\n===== A1 RUN COMPLETE =====")


if __name__ == "__main__":
    main()
