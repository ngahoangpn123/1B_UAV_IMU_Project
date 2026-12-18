"""Generate the advanced (challenge) datasets: diverse flights + injected disturbances.

    python3 -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml
    python3 -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml --list
    python3 -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml \
        --only adv_zigzag_short --seed 7 --out data/advanced

Pipeline:  generate() with the UNCHANGED common.yaml  ->  apply_challenge()  ->  *_input / *_truth.npz
The common file is never edited; its SHA-256 is stored in every file's meta so a reviewer can
verify that all datasets were produced from the same approved parameters.
"""
import argparse
import copy
import hashlib
from pathlib import Path

import numpy as np
import yaml

from ...generate import TRAJ_KEYS, generate, save
from ...params import COMMON_FILE, load_common
from . import scenarios  # noqa: F401  (registers the `combo` / `zigzag` segment types)
from .challenge import apply_challenge

SCENARIO_KEYS = TRAJ_KEYS | {"challenge", "challenge_override", "description"}


def deep_merge(a, b):
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def build_one(sc, levels, base_dir, common, sha):
    extra = set(sc) - SCENARIO_KEYS
    if extra:
        raise ValueError(f"{sc.get('name')}: unknown key(s) {sorted(extra)}; allowed {sorted(SCENARIO_KEYS)}")
    traj = {k: sc[k] for k in TRAJ_KEYS if k in sc}
    level = sc.get("challenge", "none")
    cfg = {} if level == "none" else levels[level]
    cfg = deep_merge(cfg, sc.get("challenge_override", {}))

    inp, truth, meta = generate(traj, base_dir=base_dir, common=common, verbose=False)
    # third independent random stream: the flight and the baseline noise are identical to what
    # generate.py alone would produce for this seed
    rng = np.random.default_rng(np.random.SeedSequence(int(traj.get("seed", 0))).spawn(3)[2])
    log = apply_challenge(inp, truth, common, cfg, rng)

    meta.update({"generator": "advanced-1.0", "common_sha256": sha, "challenge_level": level,
                 "challenge": cfg, "challenge_summary": log, "description": sc.get("description", "")})
    s = meta["summary"]
    print(f"  {s['duration_s']:.1f} s | tilt peak {s['tilt_peak_deg']:.0f} deg | "
          f"rotor {s['motor_hz_min']:.0f}-{s['motor_hz_max']:.0f} Hz | level={level} | "
          f"rpm err {log['rpm_err_rms_hz']:.2f} Hz rms")
    return inp, truth, meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", default="configs/advanced/suite.yaml")
    ap.add_argument("--levels", help="default: challenge_levels.yaml next to the suite file")
    ap.add_argument("--out", default="data/advanced")
    ap.add_argument("--only", nargs="*", help="scenario name(s) to build")
    ap.add_argument("--seed", type=int, help="override the seed of the selected scenarios")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    suite_path = Path(a.suite)
    suite = yaml.safe_load(suite_path.read_text(encoding="utf-8"))["scenarios"]
    if a.list:
        for sc in suite:
            print(f"{sc['name']:28s} seed={sc.get('seed', 0):<4} challenge={sc.get('challenge', 'none'):7s} {sc.get('description', '')}")
        return
    levels = yaml.safe_load(
        Path(a.levels or suite_path.parent / "challenge_levels.yaml").read_text(encoding="utf-8")
    )["levels"]
    common = load_common()
    sha = hashlib.sha256(COMMON_FILE.read_bytes()).hexdigest()
    print(f"[advanced] common.yaml version {common['version']}  sha256 {sha[:16]}...")

    for sc in suite:
        if a.only and sc["name"] not in a.only:
            continue
        if a.seed is not None:
            sc = {**sc, "seed": a.seed}
        print(f"[advanced] {sc['name']}  (seed {sc.get('seed', 0)})")
        inp, truth, meta = build_one(sc, levels, suite_path.parent, common, sha)
        save(Path(a.out) / sc["name"], inp, truth, meta)


if __name__ == "__main__":
    main()