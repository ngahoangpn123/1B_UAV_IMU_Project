"""Validate paired NPZ files for the shared Interface 0.2.4."""
import argparse
import json
from pathlib import Path

import numpy as np


class ValidationError(ValueError):
    """Data do not satisfy the shared interface."""


def metadata(z, path):
    try:
        value = json.loads(str(z["meta"].item()))
        if not isinstance(value, dict):
            raise ValueError("expected JSON object")
        return value
    except (KeyError, ValueError, TypeError) as exc:
        raise ValidationError(f"{path}: invalid meta ({exc})") from exc


def array(z, key, shape, path, finite=True):
    if key not in z:
        raise ValidationError(f"{path}: missing {key}")
    x = z[key]
    if x.shape != shape or x.dtype.kind not in "fiu":
        raise ValidationError(f"{path}: {key} must be real numeric {shape}, got {x.shape}/{x.dtype}")
    if finite and not np.isfinite(x).all():
        raise ValidationError(f"{path}: {key} contains NaN or infinity")
    return x


def submission_path(root, input_path, meta):
    case = meta.get("case", "")
    if not isinstance(case, str) or Path(case).is_absolute() or ".." in Path(case).parts or "\\" in case or ":" in case:
        raise ValidationError(f"{input_path}: invalid meta.case")
    return Path(root) / case / (input_path.name.removesuffix("_input.npz") + ".npz")


def check_pair(input_path, truth_path, output_path):
    """Validate format; the official scorer remains the authority for metrics."""
    with np.load(input_path, allow_pickle=False) as inp, np.load(truth_path, allow_pickle=False) as truth, np.load(output_path, allow_pickle=False) as out:
        meta = metadata(inp, input_path)
        try:
            fs = float(meta["fs"])
        except (KeyError, ValueError, TypeError) as exc:
            raise ValidationError(f"{input_path}: invalid fs") from exc
        if not np.isfinite(fs) or fs <= 0:
            raise ValidationError(f"{input_path}: fs must be positive and finite")
        if "t" not in inp or inp["t"].ndim != 1:
            raise ValidationError(f"{input_path}: t must be 1-D")
        n = len(inp["t"])
        if n < 2:
            raise ValidationError(f"{input_path}: at least two samples required")
        t = array(inp, "t", (n,), input_path)
        if not np.allclose(np.diff(t), 1 / fs, rtol=1e-4, atol=1e-9):
            raise ValidationError(f"{input_path}: non-uniform time grid or inconsistent fs")
        rpm = array(inp, "motor_speed", (n, 4), input_path, finite=False)
        if np.isinf(rpm).any():
            raise ValidationError(f"{input_path}: infinite motor speed")
        # NaN RPM may represent missing telemetry in an advanced dataset;
        # this does not imply that every filtering algorithm supports it.
        if "t" in truth:
            tt = array(truth, "t", (n,), truth_path)
            if not np.allclose(tt, t, rtol=0, atol=1e-9):
                raise ValidationError(f"{truth_path}: time grid differs from input")
        for sensor in ("gyro", "acc"):
            measured = array(inp, sensor + "_meas", (n, 3), input_path)
            clean = array(truth, sensor + "_true", (n, 3), truth_path)
            vib = array(truth, sensor + "_vib", (n, 3), truth_path)
            noise = array(truth, sensor + "_noise", (n, 3), truth_path)
            if not np.allclose(measured, clean + vib + noise, rtol=1e-5, atol=1e-7):
                raise ValidationError(f"{truth_path}: {sensor} violates meas = true + vib + noise")
            array(out, sensor + "_filt", (n, 3), output_path)
        om = metadata(out, output_path)
        if om.get("interface_version") not in ("0.2.4", "0.2.3"):
            raise ValidationError(f"{output_path}: unsupported interface version")
        for key in ("team", "method_name"):
            if not isinstance(om.get(key), str) or not om[key].strip():
                raise ValidationError(f"{output_path}: missing/invalid {key}")
        if type(om.get("uses_rpm")) is not bool:
            raise ValidationError(f"{output_path}: uses_rpm must be Boolean")
    return n, fs


def validate_dataset(data, submission):
    data, submission = Path(data), Path(submission)
    if not data.is_dir() or not submission.is_dir():
        raise ValidationError("data and submission must be existing directories")
    inputs = sorted(data.rglob("*_input.npz"))
    if not inputs:
        raise ValidationError(f"{data}: no input NPZ files")
    seen = set()
    for inp in inputs:
        truth = inp.with_name(inp.name.removesuffix("_input.npz") + "_truth.npz")
        with np.load(inp, allow_pickle=False) as z:
            out = submission_path(submission, inp, metadata(z, inp))
        if out in seen:
            raise ValidationError(f"duplicate submission path: {out}")
        seen.add(out)
        if not truth.is_file() or not out.is_file():
            raise ValidationError(f"missing truth or output for {inp}: {truth}, {out}")
        n, fs = check_pair(inp, truth, out)
        print(f"VALID {inp.name}: {n} samples, fs={fs:g} Hz")
    return len(inputs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--submission", type=Path, required=True)
    a = p.parse_args()
    try:
        print(f"Validated {validate_dataset(a.data, a.submission)} case(s)")
    except (OSError, ValueError, KeyError) as exc:
        p.exit(1, f"Validation failed: {exc}\n")


if __name__ == "__main__":
    main()
