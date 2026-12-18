
import numpy as np
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "tests" / "t11_test"

SCENARIOS = ["hover", "circle", "demo"]

FS = 2000
NPERSEG = 2048
HOP = 512

for scenario in SCENARIOS:
    path = DATA_DIR / f"{scenario}_input.npz"

    with np.load(path, allow_pickle=True) as data:
        t = data["t"]
        motor_speed = data["motor_speed"]
        meta = data["meta"]

    if isinstance(meta, np.ndarray):
        meta = meta.item()
    if isinstance(meta, str):
        meta = json.loads(meta)

    fs = float(meta.get("fs_hz", meta.get("fs", FS)))

    rows = []

    for start in range(0, len(t) - NPERSEG + 1, HOP):
        end = start + NPERSEG

        rpm = motor_speed[start:end] * 60 / (2 * np.pi)

        for k in [1, 2, 3]:
            freq = k * rpm / 60

            variation = freq.max(axis=0) - freq.min(axis=0)

            rows.extend(variation.tolist())

    rows = np.asarray(rows)

    print(f"\n===== {scenario.upper()} =====")
    print("Frame duration:", NPERSEG / fs, "s")
    print("RPM harmonic variation (Hz)")
    print("Mean:", np.mean(rows))
    print("Median:", np.median(rows))
    print("P90:", np.percentile(rows, 90))
    print("P95:", np.percentile(rows, 95))
    print("Max:", np.max(rows))
