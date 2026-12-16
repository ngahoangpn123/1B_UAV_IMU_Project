"""Physics sanity checks for the 6-DOF generator.

    python -m src.data_generator.tests.test_physics
"""
import numpy as np
from scipy.signal import find_peaks

from src.data_generator.dynamics import simulate
from src.data_generator.imu import apply_imu
import copy

from src.data_generator.params import QuadParams, build_models, load_common
from src.data_generator.trajectory import build_trajectory

COMMON = load_common()
FS = COMMON["sampling"]["fs_hz"]
P, G = build_models(COMMON)


def open_loop(duration, w_cmd_fn, quad=P):
    """Fly with fixed motor commands (no controller)."""
    ref = build_trajectory({"segments": [{"type": "hover", "duration": duration}]}, FS)
    return simulate(ref, quad, G, FS, command_fn=w_cmd_fn)


def test_hover_equilibrium():
    s = open_loop(2.0, lambda n, x: np.full(4, P.w_hover))
    assert np.abs(s["p"][-1] - s["p"][0]).max() < 1e-6, "drone drifts at hover speed"
    assert np.allclose(s["acc_true"], [0, 0, P.g], atol=1e-6), "hover accel must be [0,0,g]"
    assert np.abs(s["gyro_true"]).max() < 1e-9


def test_free_fall_specific_force_is_zero():
    # air drag is also sensed by the accelerometer, so switch it off for this check
    no_drag = dict(COMMON["drone"], drag_N_per_m_s=0.0)
    s = open_loop(0.5, lambda n, x: np.zeros(4), quad=QuadParams(no_drag))
    late = s["acc_true"][s["t"] > 0.3]           # after motors spun down (tau=20 ms)
    assert np.abs(late).max() < 0.02, "accelerometer must read ~0 in free fall"
    assert s["v"][-1, 2] < -3.0, "must be falling"


def test_roll_sign_left_motors_up():
    """More thrust on left motors (1, 4; y>0) -> left side rises -> positive roll rate (FLU)."""
    w = P.w_hover * np.array([1.02, 1.0, 1.0, 1.02])
    s = open_loop(0.2, lambda n, x: w)
    assert s["gyro_true"][-1, 0] > 0.1 and abs(s["gyro_true"][-1, 1]) < 1e-6


def test_pitch_sign_front_motors_up():
    """More thrust on front motors (1, 2; x>0) -> nose up -> negative pitch rate (FLU)."""
    w = P.w_hover * np.array([1.02, 1.02, 1.0, 1.0])
    s = open_loop(0.2, lambda n, x: w)
    assert s["gyro_true"][-1, 1] < -0.1 and abs(s["gyro_true"][-1, 0]) < 1e-6


def test_yaw_sign_ccw_motors_up():
    """Speeding up CCW rotors (1, 3) -> reaction torque turns the body CW -> negative yaw rate."""
    w = P.w_hover * np.array([1.02, 1.0, 1.02, 1.0])
    s = open_loop(0.2, lambda n, x: w)
    assert s["gyro_true"][-1, 2] < -0.01


def test_circle_tracking_and_centripetal():
    R, period = 2.0, 4.0
    cfg = {"segments": [{"type": "hover", "duration": 1.0},
                        {"type": "circle", "radius": R, "period": period, "turns": 2}]}
    ref = build_trajectory(cfg, FS)
    s = simulate(ref, P, G, FS)
    err = np.linalg.norm(s["p"] - ref["p"], axis=1)
    assert err.max() < 0.10, f"tracking error {err.max():.3f} m"
    # in the constant-speed part the horizontal acceleration is v^2/R
    v = 2 * np.pi * R / period
    mid = (s["t"] > 4.0) & (s["t"] < 6.0)
    a_world = np.gradient(s["v"], 1 / FS, axis=0)[mid]
    assert abs(np.linalg.norm(a_world[:, :2], axis=1).mean() - v**2 / R) < 0.2
    assert np.allclose(np.linalg.norm(s["q"], axis=1), 1.0, atol=1e-9)


def test_vibration_peaks_at_rotor_harmonics():
    s = open_loop(4.0, lambda n, x: np.full(4, P.w_hover))
    quiet = copy.deepcopy(COMMON)
    quiet["sensor_noise"]["gyro_density"] = 0.0
    imu = apply_imu(s, P, quiet, FS, np.random.default_rng(0))
    x = imu["gyro_vib"][:, 0]
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    f = np.fft.rfftfreq(len(x), 1 / FS)
    pk, _ = find_peaks(spec, distance=int(50 / (f[1] - f[0])))      # peaks >= 50 Hz apart
    top3 = sorted(f[pk[np.argsort(spec[pk])[-3:]]].round())
    assert top3 == [150.0, 300.0, 450.0], top3


def test_measurement_is_true_plus_two_noises():
    """meas = true + motor vibration + white noise, nothing else; noise sigma as configured."""
    s = open_loop(2.0, lambda n, x: np.full(4, P.w_hover))
    imu = apply_imu(s, P, COMMON, FS, np.random.default_rng(1))
    for nm in ("gyro", "acc"):
        rest = imu[f"{nm}_meas"] - s[f"{nm}_true"] - imu[f"{nm}_vib"] - imu[f"{nm}_noise"]
        assert np.abs(rest).max() < 1e-12
        sigma = COMMON["sensor_noise"][f"{nm}_density"] * np.sqrt(FS / 2)
        assert abs(imu[f"{nm}_noise"].std() / sigma - 1) < 0.02


def test_from_csv_relative_yaw_and_absolute_check():
    """relative: yaw from the CSV is added to the current heading (no jump);
    absolute: a CSV that does not start at the current state is rejected."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "p.csv").write_text("t,x,y,z,yaw_deg\n0,0,0,0,0\n2,1,0,0,30\n4,2,0,0,90\n")
        segs = [{"type": "yaw_spin", "rate_dps": 90, "turns": 0.25},          # heading -> 90 deg
                {"type": "from_csv", "file": "p.csv", "relative": True}]
        ref = build_trajectory({"segments": segs}, FS, base_dir=tmp)
        yaw = np.degrees(ref["yaw"])
        assert abs(yaw[-1] - 180.0) < 1e-6 and np.abs(np.diff(yaw)).max() < 0.1
        assert np.abs(ref["v"][-1]).max() < 1e-3                              # ends at rest
        try:
            build_trajectory({"start": [5, 0, 1], "segments": [
                {"type": "from_csv", "file": "p.csv", "relative": False}]}, FS, base_dir=tmp)
        except ValueError as e:
            assert "relative: false" in str(e)
        else:
            raise AssertionError("absolute CSV far from the current state must be rejected")


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for fn in tests:
        fn()
        print(f"PASS  {fn.__name__}")
    print(f"{len(tests)} tests passed")
