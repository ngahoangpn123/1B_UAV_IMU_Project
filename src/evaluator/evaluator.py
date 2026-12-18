"""Validate a submission and run the pinned official Team-01 scorer."""
import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .validator import validate_dataset

SCORER_COMMIT = "594a81c991d2c98b3048a2bc98f2747d5c3a8308"


def verify_scorer(root):
    root = Path(root).resolve()
    if not (root / "src/evaluator/score.py").is_file():
        raise ValueError(f"Official scorer missing under {root}")
    head = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != SCORER_COMMIT:
        raise ValueError(f"Expected scorer {SCORER_COMMIT}, got {head}")
    changes = subprocess.check_output(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"],
        text=True
    ).strip()
    if changes:
        raise ValueError("Official scorer checkout must be clean")
    return root


def check_scores(path, num_cases):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"dataset", "sensor", "M0", "M1", "M2_ms", "M3_db", "eligible", "error"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Unexpected official score CSV schema")
        rows = list(reader)
    errors = [r["error"] for r in rows if r["error"].strip()]
    if errors:
        raise ValueError("Official scorer reported: " + "; ".join(errors))
    keys = {(r["dataset"], r["sensor"]) for r in rows}
    if len(rows) != 2 * num_cases or len(keys) != len(rows):
        raise ValueError("Expected one gyro and one accel row per input case")
    if any({s for d, s in keys if d == dataset} != {"gyro", "acc"} for dataset, _ in keys):
        raise ValueError("Unexpected sensor rows in official scores")


def evaluate(data, submission, out, scorer_root):
    data, submission, out = (Path(p).resolve() for p in (data, submission, out))
    count = validate_dataset(data, submission)
    scorer = verify_scorer(scorer_root)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Separate interpreter prevents this repo's src package shadowing upstream src.
    env = dict(os.environ, PYTHONPATH=str(scorer), PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(dir=out.parent) as staging:
        csv_path = Path(staging) / "scores.csv"
        subprocess.run(
            [sys.executable, "-m", "src.evaluator.score", "--submission",
             str(submission), "--data", str(data), "--out", str(csv_path)],
            cwd=scorer, env=env, check=True,
        )
        check_scores(csv_path, count)
        csv_path.replace(out)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--submission", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--scorer-root", type=Path, default=os.environ.get("UAV_SCORER_ROOT"))
    a = p.parse_args()
    if a.scorer_root is None:
        p.error("--scorer-root or UAV_SCORER_ROOT is required")
    try:
        print(f"Scores: {evaluate(a.data, a.submission, a.out, a.scorer_root)}")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        p.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
