"""Checks for the advanced (challenge) generator.

    python3 -m src.data_generator.tests.test_advanced
"""
import hashlib

import numpy as np
import yaml

from src.data_generator.extensions.advanced.generate_advanced import build_one
from src.data_generator.generate import generate
from src.data_generator.params import COMMON_FILE, load_common

COMMON = load_common()
SHA = hashlib.sha256(COMMON_FILE.read_bytes()).hexdigest()
LEVELS = yaml.safe_load(open("configs/advanced/challenge_levels.yaml", encoding="utf-8"))["levels"]
SC = {"name": "t", "seed": 5, "start": [0, 0, 1.0],
      "segments": [{"type": "hover", "duration": 1.5},
                   {"type": "zigzag", "duration": 5.0, "travel": 3.0, "lateral": {"amp": 0.5, "hz": 0.3}},
                   {"type": "hover", "duration": 1.0}]}


def run(level, **kw):
    return build_one({**SC, "challenge": level, **kw}, LEVELS, ".", COMMON, SHA)


def test_level_none_equals_plain_generator():
    inp, truth, _ = run("none")
    ref_inp, ref_truth, _ = generate({k: SC[k] for k in ("name", "seed", "start", "segments")},
                                     ".", COMMON, verbose=False)
    assert all(np.array_equal(inp[k], ref_inp[k]) for k in ref_inp)
    assert all(np.array_equal(truth[k], ref_truth[k]) for k in ref_truth if k != "seg_names")


def test_measurement_identity_holds_for_every_level():
    for level in ("mild", "medium", "hard"):
        inp, truth, _ = run(level)
        for s in ("gyro", "acc"):
            assert np.allclose(inp[f"{s}_meas"], truth[f"{s}_true"] + truth[f"{s}_vib"] + truth[f"{s}_noise"],
                               atol=1e-12), f"{level}/{s}: meas != true + vib + noise"


def test_same_seed_reproducible_and_flight_independent_of_noise():
    a, ta, _ = run("hard")
    b, tb, _ = run("hard")
    c, tc, _ = run("hard", seed=6)
    assert np.array_equal(a["gyro_meas"], b["gyro_meas"]) and np.array_equal(a["motor_speed"], b["motor_speed"])
    assert np.allclose(ta["p"], tc["p"]), "changing the seed must not change the flight"
    assert not np.allclose(a["gyro_meas"], c["gyro_meas"])


def test_rpm_is_corrupted_but_truth_keeps_exact_value():
    inp, truth, _ = run("hard")
    err = (inp["motor_speed"] - truth["motor_speed_true"]) / (2 * np.pi)
    assert 0.5 < np.sqrt(np.mean(err**2)) < 20.0 and truth["rpm_flag"].any()


def test_zigzag_flight_is_tracked_and_starts_at_rest():
    _, truth, _ = run("none")
    assert np.linalg.norm(truth["p"] - truth["p_ref"], axis=1).max() < 0.25
    assert np.linalg.norm(truth["v"][0]) < 1e-9


def test_independent_random_streams():
    """Verify three independent random streams: flight, baseline noise, advanced disturbances."""
    inp1, truth1, _ = run("hard")
    inp2, truth2, _ = run("hard")  # same seed -> identical

    # Flight (position, velocity, true IMU) should be identical
    assert np.array_equal(truth1["p"], truth2["p"])
    assert np.array_equal(truth1["v"], truth2["v"])
    assert np.array_equal(truth1["gyro_true"], truth2["gyro_true"])
    assert np.array_equal(truth1["acc_true"], truth2["acc_true"])

    # Baseline vibration and noise should be identical
    assert np.array_equal(truth1["gyro_vib"], truth2["gyro_vib"])
    assert np.array_equal(truth1["acc_vib"], truth2["acc_vib"])
    assert np.array_equal(truth1["gyro_noise"], truth2["gyro_noise"])
    assert np.array_equal(truth1["acc_noise"], truth2["acc_noise"])

    # Advanced disturbances (injected) should be identical
    assert np.array_equal(truth1["gyro_inject"], truth2["gyro_inject"])
    assert np.array_equal(truth1["acc_inject"], truth2["acc_inject"])

    # Final measurements should be identical
    assert np.array_equal(inp1["gyro_meas"], inp2["gyro_meas"])
    assert np.array_equal(inp1["acc_meas"], inp2["acc_meas"])

    # Different seed should produce different measurements
    inp3, truth3, _ = run("hard", seed=7)
    assert not np.array_equal(inp1["gyro_meas"], inp3["gyro_meas"])


def test_extra_truth_keys_present():
    """Verify that advanced generator adds required extra truth keys."""
    inp, truth, _ = run("medium")
    required_keys = ["gyro_inject", "acc_inject", "motor_speed_true", "rpm_flag"]
    for k in required_keys:
        assert k in truth, f"Missing truth key: {k}"
    assert truth["gyro_inject"].shape == truth["gyro_true"].shape
    assert truth["acc_inject"].shape == truth["acc_true"].shape
    assert truth["motor_speed_true"].shape == inp["motor_speed"].shape
    assert truth["rpm_flag"].shape == inp["motor_speed"].shape
    assert truth["rpm_flag"].dtype == np.uint8


def test_challenge_levels_exist():
    """Verify all expected challenge levels exist in the config."""
    expected_levels = ["mild", "medium", "hard"]
    for level in expected_levels:
        assert level in LEVELS, f"Missing challenge level: {level}"


def test_no_bias_drift_parameters():
    """Verify bias/drift parameters are NOT in challenge_levels.yaml (they belong in common.yaml)."""
    for level, cfg in LEVELS.items():
        assert "bias" not in cfg, f"Bias parameters found in {level} - they should only be in common.yaml"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name}: PASS")