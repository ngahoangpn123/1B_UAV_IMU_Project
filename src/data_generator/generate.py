"""Generate one IMU dataset from a trajectory file.

    python3 -m src.data_generator.generate --config configs/traj/line.yaml
    python3 -m src.data_generator.generate --config configs/traj/line.yaml --seed 5 --out data/baseline/line_s5

Common parameters (drone, noise, fs) come from configs/common.yaml and cannot be
changed from the trajectory file. Writes <out>_input.npz and <out>_truth.npz.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import yaml

from .dynamics import simulate
from .imu import apply_imu
from .params import COMMON_FILE, build_models, load_common
from .trajectory import build_trajectory, check_feasibility

TRAJ_KEYS = {"name", "seed", "start", "start_yaw_deg", "segments"}


def validate_traj(cfg, path):
    extra = set(cfg) - TRAJ_KEYS
    if extra:
        raise ValueError(f"{path}: unknown key(s) {sorted(extra)}. A trajectory file may only "
                         f"contain {sorted(TRAJ_KEYS)}. Drone/noise/fs are fixed in {COMMON_FILE.name}.")
    if not cfg.get("segments"):
        raise ValueError(f"{path}: 'segments' is empty")


def generate(traj, base_dir=".", common=None, verbose=True):
    common = common or load_common()
    fs = float(common["sampling"]["fs_hz"])
    seed = int(traj.get("seed", 0))
    # two independent random streams: changing the noise never changes a `random` trajectory
    traj_rng, noise_rng = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(2))
    P, G = build_models(common)

    ref = build_trajectory(traj, fs, base_dir, traj_rng)
    feas = check_feasibility(ref, P, G)
    t0 = time.time()
    sim = simulate(ref, P, G, fs)
    imu = apply_imu(sim, P, common, fs, noise_rng)

    track = np.linalg.norm(sim["p"] - ref["p"], axis=1)
    summary = {
        "duration_s": float(ref["t"][-1]), "samples": len(ref["t"]),
        "sim_seconds": round(time.time() - t0, 1),
        "tracking_err_rms_m": float(np.sqrt(np.mean(track**2))),
        "tracking_err_max_m": float(track.max()),
        "motor_hz_min": float(sim["motor_speed"].min() / 2 / np.pi),
        "motor_hz_max": float(sim["motor_speed"].max() / 2 / np.pi),
        "gyro_vib_rms": float(np.sqrt(np.mean(imu["gyro_vib"] ** 2))),
        "acc_vib_rms": float(np.sqrt(np.mean(imu["acc_vib"] ** 2))),
        **feas,
    }
    if verbose:
        for k, v in summary.items():
            print(f"  {k:20s} {v:.4g}" if isinstance(v, float) else f"  {k:20s} {v}")

    meta = {"version": common["version"], "fs": fs, "seed": seed, "name": traj.get("name"),
            "frame": "body FLU (x forward, y left, z up)",
            "units": {"t": "s", "gyro": "rad/s", "acc": "m/s^2 (specific force, incl. gravity)",
                      "motor_speed": "rad/s"},
            "trajectory": traj, "common": common, "summary": summary}
    inp = {"t": ref["t"], "gyro_meas": imu["gyro_meas"], "acc_meas": imu["acc_meas"],
           "motor_speed": sim["motor_speed"]}
    truth = {"t": ref["t"], "gyro_true": sim["gyro_true"], "acc_true": sim["acc_true"],
             "gyro_vib": imu["gyro_vib"], "acc_vib": imu["acc_vib"],
             "gyro_noise": imu["gyro_noise"], "acc_noise": imu["acc_noise"],
             "p": sim["p"], "v": sim["v"], "q": sim["q"], "p_ref": ref["p"], "yaw_ref": ref["yaw"],
             "seg_id": ref["seg_id"], "seg_names": np.array(ref["seg_names"])}
    return inp, truth, meta


def save(out, inp, truth, meta):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    m = json.dumps(meta, default=float, ensure_ascii=False)
    np.savez_compressed(f"{out}_input.npz", meta=m, **inp)
    np.savez_compressed(f"{out}_truth.npz", meta=m, **truth)
    print(f"  wrote {out}_input.npz, {out}_truth.npz")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True, help="trajectory YAML (configs/traj/*.yaml)")
    ap.add_argument("--seed", type=int, help="override the seed in the trajectory file")
    ap.add_argument("--out", help="output prefix (default data/baseline/<name>)")
    a = ap.parse_args()

    path = Path(a.config)
    traj = yaml.safe_load(path.read_text(encoding="utf-8"))
    validate_traj(traj, path)
    traj.setdefault("name", path.stem)
    if a.seed is not None:
        traj["seed"] = a.seed
    print(f"[generate] {traj['name']}  (trajectory {path}, seed {traj.get('seed', 0)})")
    inp, truth, meta = generate(traj, base_dir=path.parent)
    save(a.out or f"data/baseline/{traj['name']}", inp, truth, meta)


if __name__ == "__main__":
    main()
