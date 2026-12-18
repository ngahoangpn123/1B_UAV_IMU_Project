"""Causal RPM notch + Butterworth LPF (Team 1B, interface 0.2.4)."""
import argparse
import json
from pathlib import Path

import numpy as np

from .core import filter_input, lowpass_causal

Q = 30
H = 3
LPF_HZ = 110
LPF_ORDER = 2
METHODS = ("Hybrid", "Hybrid_degraded", "B0", "B1", "B3", "B3_degraded")


def filter_hybrid(input_path, degraded=False):
    """Filter the six measured axes; ground truth is never read."""
    with np.load(input_path, allow_pickle=False) as z:
        fs = float(json.loads(str(z["meta"]))["fs"])
    if not np.isfinite(fs) or fs <= 2 * LPF_HZ:
        raise ValueError(f"110 Hz cutoff requires fs > 220 Hz; got {fs}")
    mode = "B3_degraded" if degraded else "B3"
    y = filter_input(input_path, Q, H, mode)
    y = lowpass_causal(y, LPF_HZ, fs)
    if not np.isfinite(y).all():
        raise ValueError("Non-finite Hybrid output")
    return y


def save_submission(output_path, input_path, method="Hybrid", team="1B"):
    if method not in METHODS:
        raise ValueError(f"Unknown method {method}")
    if method.startswith("Hybrid"):
        y = filter_hybrid(input_path, degraded=method.endswith("_degraded"))
    else:
        y = filter_input(input_path, Q, H, method)
    meta = dict(team=team, method_name=method,
                uses_rpm=method not in ("B0", "B1"),
                interface_version="0.2.4")
    if meta["uses_rpm"]:
        meta.update(q=Q, h=H)
    if method.startswith("Hybrid"):
        meta.update(lpf_hz=LPF_HZ, lpf_order=LPF_ORDER)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, gyro_filt=y[:, :3], acc_filt=y[:, 3:],
                        meta=json.dumps(meta))


def validate_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    expected = dict(q=Q, h=H, lpf_hz=LPF_HZ, lpf_order=LPF_ORDER,
                    interface_version="0.2.4", method="Hybrid")
    for key, value in expected.items():
        if cfg.get(key) != value:
            raise ValueError(f"Frozen configuration mismatch: {key} must be {value!r}")


def output_path(root, input_path):
    """Match the official scorer's case/name layout."""
    with np.load(input_path, allow_pickle=False) as z:
        case = json.loads(str(z["meta"])).get("case")
    name = input_path.name.removesuffix("_input.npz") + ".npz"
    if not case:
        return root / name
    if not isinstance(case, str):
        raise ValueError("meta.case must be a string")
    casepath = Path(case)
    if casepath.is_absolute() or ".." in casepath.parts or "\\" in case:
        raise ValueError(f"Invalid meta.case: {case!r}")
    return root / casepath / name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--method", choices=METHODS, default="Hybrid")
    parser.add_argument("--team", default="1B")
    args = parser.parse_args()
    validate_config(args.config)
    if not args.data.is_dir():
        raise ValueError(f"Dataset directory not found: {args.data}")
    inputs = sorted(args.data.rglob("*_input.npz"))
    if not inputs:
        raise ValueError("No *_input.npz files")
    paths = [output_path(args.out, p) for p in inputs]
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate output paths: give data a unique meta.case or evaluate folders separately")
    for src, dst in zip(inputs, paths):
        save_submission(dst, src, args.method, args.team)
        print(f"{args.method}: {src.name} -> {dst}")


if __name__ == "__main__":
    main()
