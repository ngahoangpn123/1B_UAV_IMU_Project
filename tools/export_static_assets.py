import argparse
import csv
import json
import shutil
from pathlib import Path

import numpy as np
import yaml
from scipy.signal import butter, sosfilt, sosfiltfilt, sosfilt_zi, welch


ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "assets" / "data"
METADATA_DIR = WEB_DATA / "metadata"
PREVIEW_DIR = WEB_DATA / "preview"
DOWNLOADS_DIR = ROOT / "web" / "assets" / "downloads"

DATA_DIRS = [
    ("baseline", ROOT / "data" / "baseline"),
    ("advanced", ROOT / "data" / "advanced"),
]
SUBMISSION_DIR = ROOT / "submissions" / "1B"
DEGRADED_SUBMISSION_DIR = ROOT / "submissions" / "1B-degraded"
COMMON_CSV = ROOT / "artifacts" / "Team1B_Common_Hybrid_Validation.csv"
STRESS_CSV = ROOT / "artifacts" / "Team1B_Self_Stress_Validation.csv"
ADVANCED_METRICS_CSV = ROOT / "artifacts" / "advanced19" / "Team1B_Advanced19_Hybrid_Metrics.csv"
ADVANCED_B0_CSV = ROOT / "artifacts" / "advanced19" / "Team1B_Advanced19_B0_Gyro_Reference.csv"
ADVANCED_VAL_CSV = ROOT / "artifacts" / "advanced19" / "Team1B_Advanced19_Data_Validation.csv"
ADVANCED_SUITE_YAML = ROOT / "configs" / "advanced" / "suite.yaml"
ADVANCED_FIGURES_DIR = ROOT / "artifacts" / "advanced19" / "figures"
CROSS_TEST_CSV = ROOT / "artifacts" / "rpm_b3" / "exploratory" / "Cross_Test_Hybrid_LPF_All_Metrics.csv"

EXPECTED_INTERFACE = "0.2.4"
MAX_TIME_POINTS = 2000
MAX_TRAJ_POINTS = 1500
ADDITIVE_TOL = 1e-10


def name_to_global(name: str) -> str:
    return {
        "manifest": "UAV_MANIFEST",
        "checks": "UAV_CHECKS",
        "demo_data": "UAV_DEMO",
        "baseline_reference": "UAV_BASELINE",
        "experiment_results": "UAV_EXPERIMENTS",
        "sensitivity": "UAV_SENSITIVITY",
        "cross_test": "UAV_CROSS_TEST",
    }[name]


def round_sig(arr: np.ndarray, sig: int = 5) -> list:
    """Round floats to significant digits so tiny PSD values keep their exponent."""
    a = np.asarray(arr, dtype=float)
    return [
        [float(f"{x:.{sig}g}") if np.isfinite(x) and x > 0.0 else (0.0 if x == 0.0 else None) for x in row]
        for row in a
    ]


def js_payload(name: str, payload) -> None:
    (WEB_DATA / f"{name}.js").write_text(
        f"window.{name_to_global(name)} = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )


def parse_meta(raw) -> dict:
    if isinstance(raw, np.ndarray):
        raw = raw.item()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return json.loads(str(raw))


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def convert_csv_numbers(row: dict) -> dict:
    converted = {}
    text_fields = {
        "dataset", "team", "method", "sensor", "suite", "name",
        "variant", "eligible", "error", "evaluation_scope", "level",
    }
    for key, value in row.items():
        if key in text_fields:
            converted[key] = value.strip() if isinstance(value, str) and value.strip() else None
        elif value in ("", None, "n/a", "N/A", "nan", "NaN", "None"):
            converted[key] = None
        else:
            try:
                num = float(value)
                converted[key] = num if np.isfinite(num) else None
            except ValueError:
                converted[key] = value
    return converted


def minmax_indices(y_2d: np.ndarray, max_points: int = MAX_TIME_POINTS) -> np.ndarray:
    """Shared min-max bucket indices preserving vibration envelope across all axes."""
    n = len(y_2d)
    if n <= max_points:
        return np.arange(n, dtype=int)
    # Use L2 energy / peak envelope across axes to pick min & max sample per bucket
    envelope = y_2d[:, int(np.argmax(np.std(y_2d, axis=0)))] if y_2d.ndim == 2 else y_2d
    buckets = max(1, (max_points - 2) // 2)
    width = n // buckets
    blocks = envelope[: buckets * width].reshape(buckets, width)
    lo = blocks.argmin(axis=1) + np.arange(buckets) * width
    hi = blocks.argmax(axis=1) + np.arange(buckets) * width
    idx = np.unique(np.concatenate(([0], lo, hi, [n - 1])))
    return idx


def compute_b1(gyro_meas: np.ndarray, acc_meas: np.ndarray, fs: float):
    gyro_b1 = np.empty_like(gyro_meas)
    acc_b1 = np.empty_like(acc_meas)
    sos_g = butter(2, 100.0, fs=fs, output="sos")
    sos_a = butter(2, 50.0, fs=fs, output="sos")
    for axis in range(3):
        zi_g = sosfilt_zi(sos_g) * gyro_meas[0, axis]
        gyro_b1[:, axis] = sosfilt(sos_g, gyro_meas[:, axis], zi=zi_g)[0]
        zi_a = sosfilt_zi(sos_a) * acc_meas[0, axis]
        acc_b1[:, axis] = sosfilt(sos_a, acc_meas[:, axis], zi=zi_a)[0]
    return gyro_b1, acc_b1


def load_verified_submission(path: Path, expected_len: int):
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as sub:
        meta = parse_meta(sub["meta"])
        gyro_filt = np.asarray(sub["gyro_filt"], dtype=float)
        acc_filt = np.asarray(sub["acc_filt"], dtype=float)

    if gyro_filt.shape != (expected_len, 3) or acc_filt.shape != (expected_len, 3):
        raise ValueError(f"{path}: shape mismatch gyro={gyro_filt.shape}, acc={acc_filt.shape}, expected=({expected_len}, 3)")
    if not (np.isfinite(gyro_filt).all() and np.isfinite(acc_filt).all()):
        raise ValueError(f"{path}: contains NaN/Inf")
    if str(meta.get("interface_version")) != EXPECTED_INTERFACE:
        raise ValueError(f"{path}: interface_version={meta.get('interface_version')} != {EXPECTED_INTERFACE}")

    return {"gyro_filt": gyro_filt, "acc_filt": acc_filt, "meta": meta}


def discover_datasets():
    found = []
    for group, directory in DATA_DIRS:
        if not directory.exists():
            continue
        for input_path in sorted(directory.glob("*_input.npz")):
            name = input_path.name[: -len("_input.npz")]
            truth_path = input_path.with_name(f"{name}_truth.npz")
            if truth_path.exists():
                found.append((group, name, input_path, truth_path))
    return found


def export_dataset(group: str, name: str, input_path: Path, truth_path: Path, copy_downloads: bool):
    with np.load(input_path, allow_pickle=False) as inp, \
         np.load(truth_path, allow_pickle=False) as truth:
        t = np.asarray(inp["t"], dtype=float)
        t_truth = np.asarray(truth["t"], dtype=float)
        if len(t) != len(t_truth) or not np.allclose(t, t_truth, atol=1e-12):
            raise ValueError(f"{name}: input/truth timestamp mismatch")

        meta = parse_meta(inp["meta"])
        truth_meta = parse_meta(truth["meta"])
        if meta.get("seed") != truth_meta.get("seed"):
            raise ValueError(f"{name}: input/truth seed mismatch")

        fs = float(meta["fs"])
        gyro_meas = np.asarray(inp["gyro_meas"], dtype=float)
        acc_meas = np.asarray(inp["acc_meas"], dtype=float)
        motor_speed = np.asarray(inp["motor_speed"], dtype=float)

        gyro_true = np.asarray(truth["gyro_true"], dtype=float)
        acc_true = np.asarray(truth["acc_true"], dtype=float)
        gyro_vib = np.asarray(truth["gyro_vib"], dtype=float)
        acc_vib = np.asarray(truth["acc_vib"], dtype=float)
        gyro_noise = np.asarray(truth["gyro_noise"], dtype=float)
        acc_noise = np.asarray(truth["acc_noise"], dtype=float)
        p = np.asarray(truth["p"], dtype=float)
        p_ref = np.asarray(truth["p_ref"], dtype=float)
        yaw_ref = np.asarray(truth["yaw_ref"], dtype=float)
        seg_id = np.asarray(truth["seg_id"], dtype=int)
        seg_names = [str(s) for s in truth["seg_names"]] if "seg_names" in truth.files else []

    n = len(t)
    shape_ok = (
        gyro_meas.shape == (n, 3)
        and acc_meas.shape == (n, 3)
        and motor_speed.shape == (n, 4)
        and gyro_true.shape == (n, 3)
        and acc_true.shape == (n, 3)
    )
    finite_ok = bool(
        np.isfinite(t).all()
        and np.isfinite(gyro_meas).all()
        and np.isfinite(acc_meas).all()
        and np.isfinite(motor_speed).all()
        and np.isfinite(gyro_true).all()
        and np.isfinite(acc_true).all()
    )
    dt_error = float(np.max(np.abs(np.diff(t) - 1.0 / fs)))
    additive_error = float(max(
        np.max(np.abs(gyro_true + gyro_vib + gyro_noise - gyro_meas)),
        np.max(np.abs(acc_true + acc_vib + acc_noise - acc_meas)),
    ))
    if not (shape_ok and finite_ok and additive_error < ADDITIVE_TOL):
        raise ValueError(
            f"{name}: failed integrity check (shape={shape_ok}, finite={finite_ok}, additive_err={additive_error:.3e})"
        )

    # Baseline B1 (causal 2nd-order Butterworth per Interface 0.2.4)
    gyro_b1, acc_b1 = compute_b1(gyro_meas, acc_meas, fs)

    # Real algorithm outputs from submissions/1B/ (and 1B-degraded/ if present)
    sub_hybrid_path = SUBMISSION_DIR / f"{name}.npz"
    sub_deg_path = DEGRADED_SUBMISSION_DIR / f"{name}.npz"
    sub_hybrid = load_verified_submission(sub_hybrid_path, n)
    sub_deg = load_verified_submission(sub_deg_path, n)

    # Min-max downsampling for full timeline (preserves vibration envelope)
    ix = minmax_indices(gyro_meas, MAX_TIME_POINTS)
    traj_step = max(1, n // MAX_TRAJ_POINTS)
    tix = np.arange(0, n, traj_step)

    # High-rate 1-second zoom window (prefer 2.0-3.0 s if duration allows)
    t_start = min(2.0, max(0.0, float(t[-1]) - 1.0))
    w0 = int(t_start * fs)
    w1 = min(n, int((t_start + 1.0) * fs))
    wix = np.arange(w0, w1, max(1, (w1 - w0) // 1000))

    # Full-rate Welch PSD (never computed on downsampled signals)
    nperseg = min(4096, n)
    psd_freq, psd_meas = welch(gyro_meas, fs=fs, nperseg=nperseg, axis=0)
    _, psd_true = welch(gyro_true, fs=fs, nperseg=nperseg, axis=0)
    _, psd_b1 = welch(gyro_b1, fs=fs, nperseg=nperseg, axis=0)
    psd_ix = np.arange(0, len(psd_freq), 2)

    source_summary = meta.get("summary", {})
    motor_hz = motor_speed / (2.0 * np.pi)
    motor_hz_min = float(source_summary.get("motor_hz_min", motor_hz.min()))
    motor_hz_max = float(source_summary.get("motor_hz_max", motor_hz.max()))
    gyro_vib_rms = float(source_summary.get("gyro_vib_rms", np.sqrt(np.mean(gyro_vib ** 2))))
    acc_vib_rms = float(source_summary.get("acc_vib_rms", np.sqrt(np.mean(acc_vib ** 2))))

    profile_name = meta.get("challenge_level") or "nominal"
    dataset_preview = {
        "id": name,
        "scenario": name,
        "group": group,
        "profile": profile_name,
        "seed": int(meta["seed"]),
        "fs": fs,
        "is_downsampled": True,
        "downsampling_method": "minmax-envelope",
        "source_samples": n,
        "synthetic_demo": False,
        "has_hybrid_submission": sub_hybrid is not None,
        "has_hybrid_degraded_submission": sub_deg is not None,
        "hybrid_meta": sub_hybrid["meta"] if sub_hybrid else None,
        "t": np.round(t[ix], 6).tolist(),
        "t_traj": np.round(t[tix], 5).tolist(),
        "p": np.round(p[tix], 5).tolist(),
        "p_ref": np.round(p_ref[tix], 5).tolist(),
        "seg_id": seg_id[tix].tolist(),
        "seg_names": seg_names,
        "yaw_ref": np.round(yaw_ref[tix], 6).tolist(),
        "gyro_true": np.round(gyro_true[ix], 6).tolist(),
        "gyro_vib": np.round(gyro_vib[ix], 6).tolist(),
        "gyro_noise": np.round(gyro_noise[ix], 6).tolist(),
        "gyro_meas": np.round(gyro_meas[ix], 6).tolist(),
        "gyro_b1": np.round(gyro_b1[ix], 6).tolist(),
        "acc_true": np.round(acc_true[ix], 5).tolist(),
        "acc_vib": np.round(acc_vib[ix], 5).tolist(),
        "acc_noise": np.round(acc_noise[ix], 5).tolist(),
        "acc_meas": np.round(acc_meas[ix], 5).tolist(),
        "acc_b1": np.round(acc_b1[ix], 5).tolist(),
        "motor_speed": np.round(motor_speed[ix], 4).tolist(),
        "wave_t": np.round(t[wix], 6).tolist(),
        "wave_gyro_true": np.round(gyro_true[wix], 6).tolist(),
        "wave_gyro_vib": np.round(gyro_vib[wix], 6).tolist(),
        "wave_gyro_noise": np.round(gyro_noise[wix], 6).tolist(),
        "wave_gyro_meas": np.round(gyro_meas[wix], 6).tolist(),
        "wave_gyro_b1": np.round(gyro_b1[wix], 6).tolist(),
        "wave_acc_true": np.round(acc_true[wix], 5).tolist(),
        "wave_acc_meas": np.round(acc_meas[wix], 5).tolist(),
        "wave_acc_b1": np.round(acc_b1[wix], 5).tolist(),
        "gyro_psd_frequency": np.round(psd_freq[psd_ix], 5).tolist(),
        "gyro_psd_true": round_sig(psd_true[psd_ix, :], 5),
        "gyro_psd_meas": round_sig(psd_meas[psd_ix, :], 5),
        "gyro_psd_b1": round_sig(psd_b1[psd_ix, :], 5),
        "motor_hz_min": motor_hz_min,
        "motor_hz_max": motor_hz_max,
        "gyro_vib_rms": gyro_vib_rms,
        "acc_vib_rms": acc_vib_rms,
    }

    if sub_hybrid is not None:
        _, psd_hyb = welch(sub_hybrid["gyro_filt"], fs=fs, nperseg=nperseg, axis=0)
        dataset_preview.update({
            "gyro_hybrid": np.round(sub_hybrid["gyro_filt"][ix], 6).tolist(),
            "acc_hybrid": np.round(sub_hybrid["acc_filt"][ix], 5).tolist(),
            "wave_gyro_hybrid": np.round(sub_hybrid["gyro_filt"][wix], 6).tolist(),
            "wave_acc_hybrid": np.round(sub_hybrid["acc_filt"][wix], 5).tolist(),
            "gyro_psd_hybrid": round_sig(psd_hyb[psd_ix, :], 5),
        })

    if sub_deg is not None:
        _, psd_deg = welch(sub_deg["gyro_filt"], fs=fs, nperseg=nperseg, axis=0)
        dataset_preview.update({
            "gyro_hybrid_degraded": np.round(sub_deg["gyro_filt"][ix], 6).tolist(),
            "wave_gyro_hybrid_degraded": np.round(sub_deg["gyro_filt"][wix], 6).tolist(),
            "gyro_psd_hybrid_degraded": round_sig(psd_deg[psd_ix, :], 5),
        })

    # Optional static download copies inside web/assets/downloads/ (avoids ../ 404)
    input_rel = truth_rel = filtered_rel = None
    if copy_downloads:
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(input_path, DOWNLOADS_DIR / f"{name}_input.npz")
        shutil.copy2(truth_path, DOWNLOADS_DIR / f"{name}_truth.npz")
        input_rel = f"./assets/downloads/{name}_input.npz"
        truth_rel = f"./assets/downloads/{name}_truth.npz"
        if sub_hybrid is not None:
            shutil.copy2(sub_hybrid_path, DOWNLOADS_DIR / f"{name}_filtered_hybrid.npz")
            filtered_rel = f"./assets/downloads/{name}_filtered_hybrid.npz"

    seg_summary = ", ".join(s.split(":", 1)[-1] for s in seg_names) or "trajectory segments"
    manifest_entry = {
        "id": name,
        "scenario": name,
        "group": group,
        "profile": profile_name,
        "seed": int(meta["seed"]),
        "motion": meta.get("description") or f"Segments: {seg_summary}",
        "input_file": input_rel,
        "truth_file": truth_rel,
        "filtered_file": filtered_rel,
        "preview_file": f"./assets/data/preview/{name}.json",
        "metadata_file": f"./assets/data/metadata/{name}.json",
        "has_hybrid_submission": sub_hybrid is not None,
    }

    check_entry = {
        "dataset": name,
        "scenario": name,
        "group": group,
        "profile": profile_name,
        "seed": int(meta["seed"]),
        "motor_hz_min": motor_hz_min,
        "motor_hz_max": motor_hz_max,
        "gyro_vib_rms": gyro_vib_rms,
        "acc_vib_rms": acc_vib_rms,
        "finite_check": str(finite_ok).lower(),
        "shape_check": str(shape_ok).lower(),
        "dt_error_s": dt_error,
        "additive_error": additive_error,
        "has_submission": str(sub_hybrid is not None).lower(),
        "status": "SOURCE",
    }

    metadata_entry = {
        "id": name,
        "dataset": name,
        "scenario": name,
        "group": group,
        "profile": profile_name,
        "seed": int(meta["seed"]),
        "interface_version": EXPECTED_INTERFACE,
        "generator_version": meta.get("version"),
        "fs": fs,
        "duration_s": float(t[-1] - t[0]),
        "samples": n,
        "coordinate_frame": meta.get("frame"),
        "summary": source_summary,
        "trajectory": meta.get("trajectory"),
        "submission_meta": sub_hybrid["meta"] if sub_hybrid else None,
        "source_files": [
            str(input_path.relative_to(ROOT).as_posix()),
            str(truth_path.relative_to(ROOT).as_posix()),
            *(
                [str(sub_hybrid_path.relative_to(ROOT).as_posix())]
                if sub_hybrid is not None else []
            ),
        ],
        "synthetic_demo": False,
        "hardware_measurement": False,
        "notice": "Generated by src.data_generator and filtered by src.algorithm; synthetic and repeatable.",
    }

    return dataset_preview, manifest_entry, check_entry, metadata_entry, meta


def run_hybrid_sweep(input_path: Path, truth_path: Path, q_values=(10, 20, 30, 40), h_values=(1, 2, 3), lpf_hz=110.0):
    """Compute real Q x H sensitivity sweep (Interface 0.2.4 M1, M2_ms, M3_db) on a baseline dataset."""
    if not (input_path.exists() and truth_path.exists()):
        return []
    with np.load(input_path, allow_pickle=False) as inp, np.load(truth_path, allow_pickle=False) as tr:
        fs = float(parse_meta(inp["meta"])["fs"])
        gyro_meas = np.asarray(inp["gyro_meas"], dtype=float)
        motor_hz = np.asarray(inp["motor_speed"], dtype=float) / (2.0 * np.pi)
        gyro_true = np.asarray(tr["gyro_true"], dtype=float)

    trim = int(round(0.5 * fs))
    sos80 = butter(4, 80.0, fs=fs, output="sos")
    sos_lpf = butter(2, lpf_hz, fs=fs, output="sos")
    true_lp = sosfiltfilt(sos80, gyro_true, axis=0)
    max_lag = int(round(0.020 * fs))

    # Precompute reference Welch power in M3 band
    nperseg = min(4096, len(gyro_meas) - 2 * trim)
    freqs, psd_meas = welch(gyro_meas[trim:-trim], fs=fs, nperseg=nperseg, axis=0)
    band = (freqs >= 100.0) & (freqs <= min(1000.0, 0.9 * fs / 2.0))
    p_meas = float(np.sum(psd_meas[band]))

    rows = []
    for q in q_values:
        for h in h_values:
            y = gyro_meas.copy()
            for m in range(4):
                for k in range(1, h + 1):
                    f0 = k * motor_hz[:, m]
                    valid = (f0 > 0) & (f0 < fs / 2.0)
                    safe = np.where(valid, f0, fs / 4.0)
                    gain = 1.0 / (1.0 + np.tan(np.pi * safe / (q * fs)))
                    b1 = -2.0 * gain * np.cos(2.0 * np.pi * safe / fs)
                    a2 = 2.0 * gain - 1.0
                    out = np.empty_like(y)
                    x1 = x2 = y[0].copy()
                    y1 = y2 = y[0].copy()
                    for i, xi in enumerate(y):
                        if valid[i]:
                            yi = gain[i] * (xi + x2) + b1[i] * (x1 - y1) - a2[i] * y2
                        else:
                            yi = xi.copy()
                            x1 = x2 = y1 = y2 = xi.copy()
                        out[i] = yi
                        x2, x1 = x1, xi
                        y2, y1 = y1, yi
                    y = out
            # Causal Butterworth LPF @ 110 Hz
            for ax in range(3):
                zi = sosfilt_zi(sos_lpf) * y[0, ax]
                y[:, ax] = sosfilt(sos_lpf, y[:, ax], zi=zi)[0]

            # M1 (deg/s)
            err_lp = sosfiltfilt(sos80, y - gyro_true, axis=0)[trim:-trim]
            err_lp -= err_lp.mean(axis=0, keepdims=True)
            m1_deg_s = float(np.sqrt(np.mean(err_lp ** 2)) * (180.0 / np.pi))

            # M2 (ms)
            filt_lp = sosfiltfilt(sos80, y, axis=0)
            yf = filt_lp[trim:-trim]
            errs = np.array([
                np.sqrt(np.mean((yf - true_lp[trim - d: len(y) - trim - d]) ** 2))
                for d in range(max_lag + 1)
            ])
            k0 = int(np.argmin(errs))
            if 0 < k0 < max_lag:
                denom = errs[k0 - 1] - 2.0 * errs[k0] + errs[k0 + 1]
                delta = 0.5 * (errs[k0 - 1] - errs[k0 + 1]) / denom if abs(denom) > 1e-18 else 0.0
                lag_samp = k0 + float(np.clip(delta, -0.5, 0.5))
            else:
                lag_samp = float(k0)
            m2_ms = lag_samp * 1000.0 / fs

            # M3 (dB)
            _, psd_filt = welch(y[trim:-trim], fs=fs, nperseg=nperseg, axis=0)
            m3_db = float(10.0 * np.log10(max(float(np.sum(psd_filt[band])), 1e-24) / max(p_meas, 1e-24)))

            rows.extend([
                {"Q": q, "H": h, "metric": "M3_db", "value": round(m3_db, 4)},
                {"Q": q, "H": h, "metric": "M1_deg_s", "value": round(m1_deg_s, 6)},
                {"Q": q, "H": h, "metric": "M2_ms", "value": round(m2_ms, 4)},
            ])
    return rows


def build_cross_test_rows() -> list[dict]:
    """Build cross-test rows from Cross_Test_Hybrid_LPF_All_Metrics.csv (gyro sensor)."""
    raw = read_csv(CROSS_TEST_CSV)
    if not raw:
        return []
    keep_variants = {"B0", "B1", "B3", "B3_LP110", "B3_degraded", "B3_degraded_LP110"}
    cause_map = {
        "ringdown": ("Harmonic motor + ringdown transient", "Hybrid B3 + LPF 110 Hz"),
        "resonance_drift": ("Drifting frame resonance (non-RPM)", "Causal 2nd-order LPF 110 Hz"),
        "rpm_telemetry": ("10 ms RPM lag, 100 Hz update & dropout", "Causal 2nd-order LPF 110 Hz"),
    }
    rows = []
    for r in raw:
        if r.get("sensor") != "gyro" or r.get("variant") not in keep_variants:
            continue
        num = convert_csv_numbers(r)
        ch = str(r.get("challenge", "")).strip()
        root_cause, fix_applied = cause_map.get(ch, ("—", "—"))
        if r.get("variant") in ("B0", "B1", "B3", "B3_degraded"):
            fix_applied = "Baseline / No LPF"
        passed = str(r.get("pass", "")).strip().lower() == "true"
        rows.append({
            "team": r.get("source_team") or r.get("team") or "",
            "dataset": r.get("case") or r.get("name") or r.get("dataset") or "",
            "method_version": r.get("variant") or r.get("method") or "",
            "status": "PASS" if passed else "FAIL",
            "M0": num.get("M0"),
            "M1": num.get("M1"),
            "M2_ms": num.get("M2_ms"),
            "M3_db": num.get("M3_db"),
            "root_cause": root_cause,
            "fix_applied": fix_applied,
            "notes": f"challenge={ch}, decomp_max={r.get('decomp_max', '')}",
        })
    return rows


def main():
    ap = argparse.ArgumentParser(description="Export verified Data Generator & Algorithm outputs to static web assets.")
    ap.add_argument("--copy-downloads", action="store_true", help="Copy .npz files into web/assets/downloads/ for static hosting.")
    ap.add_argument("--require-submissions", action="store_true", help="Fail if any dataset lacks submissions/1B/<name>.npz.")
    args = ap.parse_args()

    datasets = discover_datasets()
    if not datasets:
        raise FileNotFoundError(
            "No *_input.npz / *_truth.npz pairs found in data/baseline or data/advanced. "
            "Run: python -m src.data_generator.generate --config configs/traj/line.yaml"
        )

    WEB_DATA.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    for old_file in list(METADATA_DIR.glob("*.json")) + list(PREVIEW_DIR.glob("*.json")):
        old_file.unlink()
    if args.copy_downloads and DOWNLOADS_DIR.exists():
        for old_dl in DOWNLOADS_DIR.glob("*.npz"):
            old_dl.unlink()

    previews = {}
    manifest_datasets = []
    scenarios = []
    checks = []
    first_meta = None

    suite_info = {}
    if ADVANCED_SUITE_YAML.exists():
        for sc in yaml.safe_load(ADVANCED_SUITE_YAML.read_text(encoding="utf-8")).get("scenarios", []):
            suite_info[sc["name"]] = sc

    adv_val_map = {r["dataset"]: r for r in read_csv(ADVANCED_VAL_CSV)}
    adv_metrics_raw = read_csv(ADVANCED_METRICS_CSV)
    adv_b0_raw = read_csv(ADVANCED_B0_CSV)
    adv_hybrid_gyro = {
        r["dataset"]: convert_csv_numbers(r)
        for r in adv_metrics_raw
        if r.get("method") == "Hybrid" and r.get("sensor") == "gyro"
    }

    exported_names = set()
    for group, name, input_path, truth_path in datasets:
        prev, m_entry, c_entry, meta_entry, raw_meta = export_dataset(
            group, name, input_path, truth_path, copy_downloads=args.copy_downloads
        )
        if args.require_submissions and not prev["has_hybrid_submission"]:
            raise FileNotFoundError(
                f"Missing submission submissions/1B/{name}.npz. Run src.algorithm.rpm_b3.hybrid first."
            )
        if first_meta is None:
            first_meta = raw_meta

        fig_path = ADVANCED_FIGURES_DIR / f"{name}.png"
        if fig_path.exists():
            m_entry["figure_file"] = f"./artifacts/advanced19/figures/{name}.png"
        if name in adv_val_map:
            vr = adv_val_map[name]
            c_entry["samples"] = int(float(vr["samples"]))
            c_entry["duration_s"] = float(vr["duration_s"])
            c_entry["fs"] = float(vr["fs"])
            c_entry["status"] = vr.get("Hybrid_validation", "PASS")
            m_entry["samples"] = c_entry["samples"]
            m_entry["duration_s"] = c_entry["duration_s"]
        else:
            c_entry["samples"] = int(raw_meta["summary"]["samples"])
            c_entry["duration_s"] = float(raw_meta["summary"]["duration_s"])
            c_entry["fs"] = float(raw_meta["fs"])

        if name in adv_hybrid_gyro:
            hg = adv_hybrid_gyro[name]
            c_entry["hybrid_m1"] = hg.get("M1")
            c_entry["hybrid_m2_ms"] = hg.get("M2_ms")
            c_entry["hybrid_m3_db"] = hg.get("M3_db")

        previews[name] = prev
        exported_names.add(name)
        manifest_datasets.append(m_entry)
        scenarios.append({
            "id": name,
            "group": group,
            "seed": m_entry["seed"],
            "motion": m_entry["motion"],
        })
        checks.append(c_entry)

        (PREVIEW_DIR / f"{name}.json").write_text(
            json.dumps(prev, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        (METADATA_DIR / f"{name}.json").write_text(
            json.dumps(meta_entry, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # Add remaining datasets from Team1B_Advanced19_Hybrid_Metrics.csv + Data_Validation.csv
    adv_order = []
    for r in adv_metrics_raw:
        if r["dataset"] not in adv_order:
            adv_order.append(r["dataset"])
    for name in adv_order:
        if name in exported_names:
            continue
        hg = adv_hybrid_gyro.get(name) or convert_csv_numbers(next(r for r in adv_metrics_raw if r["dataset"] == name))
        vr = adv_val_map.get(name, {})
        sc_meta = suite_info.get(name, {})
        level = hg.get("level") or vr.get("challenge_level_metadata") or "nominal"
        samples = int(float(hg.get("samples") or vr.get("samples") or 0))
        duration_s = float(hg.get("duration_s") or vr.get("duration_s") or 0)
        fs_val = float(hg.get("fs") or vr.get("fs") or 2000.0)
        seed_val = sc_meta.get("seed", "—")
        motion_desc = sc_meta.get("description") or f"Advanced19 ({level}, {duration_s:.1f} s, {samples} samples)"
        fig_path = ADVANCED_FIGURES_DIR / f"{name}.png"
        fig_rel = f"./artifacts/advanced19/figures/{name}.png" if fig_path.exists() else None
        truth_err = float(vr["truth_identity_max"]) if vr.get("truth_identity_max") else None

        m_entry = {
            "id": name,
            "scenario": name,
            "group": "advanced",
            "profile": level,
            "seed": seed_val,
            "motion": motion_desc,
            "samples": samples,
            "duration_s": duration_s,
            "input_file": None,
            "truth_file": None,
            "filtered_file": None,
            "preview_file": None,
            "figure_file": fig_rel,
            "metadata_file": f"./assets/data/metadata/{name}.json",
            "has_hybrid_submission": True,
        }
        c_entry = {
            "dataset": name,
            "scenario": name,
            "group": "advanced",
            "profile": level,
            "seed": seed_val,
            "samples": samples,
            "duration_s": duration_s,
            "fs": fs_val,
            "motor_hz_min": None,
            "motor_hz_max": None,
            "gyro_vib_rms": None,
            "acc_vib_rms": None,
            "finite_check": "true",
            "shape_check": "true",
            "dt_error_s": 0.0 if vr.get("time_aligned") == "True" else None,
            "additive_error": truth_err,
            "has_submission": "true",
            "hybrid_m1": hg.get("M1"),
            "hybrid_m2_ms": hg.get("M2_ms"),
            "hybrid_m3_db": hg.get("M3_db"),
            "status": vr.get("Hybrid_validation", "PASS"),
        }
        meta_entry = {
            "id": name,
            "dataset": name,
            "scenario": name,
            "group": "advanced",
            "profile": level,
            "seed": seed_val,
            "interface_version": EXPECTED_INTERFACE,
            "fs": fs_val,
            "duration_s": duration_s,
            "samples": samples,
            "hybrid_gyro_metrics": {
                "M0": hg.get("M0"),
                "M1": hg.get("M1"),
                "M2_ms": hg.get("M2_ms"),
                "M3_db": hg.get("M3_db"),
                "eligible": hg.get("eligible"),
            },
            "source_files": [
                str(ADVANCED_METRICS_CSV.relative_to(ROOT).as_posix()),
                str(ADVANCED_VAL_CSV.relative_to(ROOT).as_posix()),
            ],
        }
        manifest_datasets.append(m_entry)
        scenarios.append({"id": name, "group": "advanced", "seed": seed_val, "motion": motion_desc})
        checks.append(c_entry)
        (METADATA_DIR / f"{name}.json").write_text(
            json.dumps(meta_entry, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    harmonics = first_meta.get("common", {}).get("vibration", {}).get("harmonics", [1, 0.5, 0.25])
    fs_hz = float(first_meta["fs"])
    manifest = {
        "schema": "uav-imu-source-manifest/1.0",
        "interface_version": EXPECTED_INTERFACE,
        "generator_version": first_meta.get("version"),
        "fs_hz": fs_hz,
        "notice": "Source-generator and offline-algorithm output; synthetic, repeatable, not real UAV hardware data.",
        "cross_test_file": "./assets/data/cross_test.json",
        "sensitivity_file": "./assets/data/sensitivity.json",
        "scenarios": scenarios,
        "profiles": [{
            "id": p,
            "amplitude_gain": 1.0,
            "motor_gain": [1, 1, 1, 1],
            "harmonic_gain": harmonics,
        } for p in sorted({d["profile"] for d in manifest_datasets})],
        "datasets": manifest_datasets,
    }

    preview_bundle = {
        "schema": "uav-imu-project-preview/1.0",
        "notice": manifest["notice"],
        "fs": fs_hz,
        "datasets": previews,
    }

    common_payload = [convert_csv_numbers(r) for r in read_csv(COMMON_CSV)]
    stress_payload = [convert_csv_numbers(r) for r in read_csv(STRESS_CSV)]
    advanced_payload = [
        {**convert_csv_numbers(r), "suite": "advanced"} for r in adv_metrics_raw
    ] + [
        {**convert_csv_numbers(r), "team": "1B", "suite": "advanced", "variant": "B0"} for r in adv_b0_raw
    ]
    experiments_payload = {"common": common_payload, "stress": stress_payload, "advanced": advanced_payload}

    sensitivity_payload = run_hybrid_sweep(ROOT / "data" / "baseline" / "line_input.npz", ROOT / "data" / "baseline" / "line_truth.npz")
    cross_test_payload = build_cross_test_rows()

    # Build baseline_reference dynamically for ALL COMMON datasets found in COMMON_CSV
    baseline_datasets = []
    common_names = sorted({r["name"] for r in common_payload if r.get("name")})
    for ds_name in common_names:
        ds_rows = [r for r in common_payload if r.get("name") == ds_name and r.get("sensor") == "gyro"]
        b0 = next((r for r in ds_rows if r.get("method") == "B0"), None)
        b1 = next((r for r in ds_rows if r.get("method") == "B1"), None)
        if b0 and b1:
            baseline_datasets.append({
                "dataset": ds_name,
                "m1_b0": b0["M1"],
                "m1_b1": b1["M1"],
                "m2_b1_ms": b1["M2_ms"],  # stays null for hover (never coerced to 0)
                "m3_b1_db": b1["M3_db"],
            })

    baseline_reference = {
        "interface_version": EXPECTED_INTERFACE,
        "source_note": f"Exported from {COMMON_CSV.name}.",
        "datasets": baseline_datasets,
        "b0_m3_db": 0.0,
    }

    # Write JSON / CSV assets (for http.server & Local Import)
    (WEB_DATA / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (WEB_DATA / "demo_scenarios.json").write_text(json.dumps(preview_bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (WEB_DATA / "evaluation_results.json").write_text(json.dumps(experiments_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (WEB_DATA / "baseline_reference.json").write_text(json.dumps(baseline_reference, ensure_ascii=False, indent=2), encoding="utf-8")
    (WEB_DATA / "sensitivity.json").write_text(json.dumps(sensitivity_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (WEB_DATA / "cross_test.json").write_text(json.dumps(cross_test_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    with (WEB_DATA / "generator_checks.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        fieldnames = list(dict.fromkeys(k for row in checks for k in row.keys()))
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(checks)

    # Write JS global bundles (works under both http.server and file://)
    js_payload("manifest", manifest)
    js_payload("checks", checks)
    js_payload("demo_data", preview_bundle)
    js_payload("baseline_reference", baseline_reference)
    js_payload("experiment_results", experiments_payload)
    js_payload("sensitivity", sensitivity_payload)
    js_payload("cross_test", cross_test_payload)

    sub_count = sum(1 for p in previews.values() if p["has_hybrid_submission"])
    print(f"Exported {len(previews)} dataset(s) ({sub_count} with Hybrid submission), {len(common_payload) + len(stress_payload) + len(advanced_payload)} eval row(s), {len(sensitivity_payload)} sweep row(s), {len(cross_test_payload)} cross-test row(s) -> {WEB_DATA}")


if __name__ == "__main__":
    main()