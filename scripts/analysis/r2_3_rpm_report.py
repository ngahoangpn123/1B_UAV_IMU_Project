import numpy as np
from pathlib import Path

root = Path(__file__).resolve().parents[2] / "data" / "tests" / "t11_test"

for path in sorted(root.glob("*_input.npz")):
    d = np.load(path, allow_pickle=True)
    name = path.stem.replace("_input", "")
    rpm = d["motor_speed"] * 60 / (2 * np.pi)

    print(f"\nSCENARIO: {name}")
    print("-" * 65)

    for i in range(4):
        x = rpm[:, i]
        print(
            f"Motor {i+1}: "
            f"mean={np.mean(x):.2f}, "
            f"min={np.min(x):.2f}, "
            f"max={np.max(x):.2f}, "
            f"std={np.std(x):.2f} RPM"
        )
