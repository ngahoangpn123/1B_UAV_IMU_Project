"""Build a reference trajectory from user-defined segments (YAML `segments:` list).

Every segment starts where the previous one ended. Segments that start/stop at rest
(hover, goto, circle, figure8, yaw_spin, random, waypoints) use smooth profiles with
zero velocity AND zero acceleration at both ends, so joins are C2-continuous.

Output sampled at fs: t, p (N,3), v, a, yaw, yaw_rate, seg_id, seg_names.
Velocity/acceleration are obtained by central differences of the (smooth) position.

Angles in YAML are in degrees (`yaw_deg`, `rate_dps`); everything else is SI.
"""
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline, make_interp_spline
from scipy.signal import butter, sosfiltfilt

EZ = np.array([0.0, 0.0, 1.0])


def smoothstep(x):
    """Quintic 0->1 with zero 1st and 2nd derivative at both ends."""
    x = np.clip(x, 0.0, 1.0)
    return x**3 * (10 - 15 * x + 6 * x**2)


def _times(duration, fs):
    n = max(1, int(round(duration * fs)))
    return np.arange(1, n + 1) / fs, n


def ramped_angle(total, rate, ramp, fs):
    """Angle profile 0 -> total: rate ramps 0 -> rate -> 0 smoothly."""
    rate = abs(float(rate))
    t_const = abs(total) / rate - ramp
    if t_const < 0:                      # too short to reach full rate
        ramp, t_const = abs(total) / rate, 0.0
    T = 2 * ramp + t_const
    t, n = _times(T, fs)
    r = np.minimum(smoothstep(t / ramp), smoothstep((T - t) / ramp))
    ang = np.cumsum(r)
    return ang * (total / ang[-1]), n


def quintic_coeffs(p0, v0, a0, p1, v1, a1, T):
    M = np.array([[1, 0, 0, 0, 0, 0],
                  [0, 1, 0, 0, 0, 0],
                  [0, 0, 2, 0, 0, 0],
                  [1, T, T**2, T**3, T**4, T**5],
                  [0, 1, 2 * T, 3 * T**2, 4 * T**3, 5 * T**4],
                  [0, 0, 2, 6 * T, 12 * T**2, 20 * T**3]], float)
    return np.linalg.solve(M, np.vstack([p0, v0, a0, p1, v1, a1]))   # (6, 3)


# ---------------------------------------------------------------- segments
def seg_hover(s, st, fs, ctx):
    _, n = _times(s["duration"], fs)
    return np.tile(st["p"], (n, 1)), np.full(n, st["yaw"])


def seg_goto(s, st, fs, ctx):
    T = float(s["duration"])
    t, n = _times(T, fs)
    sig = smoothstep(t / T)
    p1 = np.asarray(s["to"], float)
    yaw1 = np.deg2rad(s["yaw_deg"]) if "yaw_deg" in s else st["yaw"]
    return st["p"] + np.outer(sig, p1 - st["p"]), st["yaw"] + sig * (yaw1 - st["yaw"])


def seg_waypoints(s, st, fs, ctx):
    pts = np.vstack([st["p"], np.asarray(s["points"], float)])
    K = len(pts) - 1
    if "durations" in s:
        durs = np.asarray(s["durations"], float)
    else:
        speed = float(s.get("speed", 2.0))
        durs = np.maximum(np.linalg.norm(np.diff(pts, axis=0), axis=1) / speed, 0.8)
        durs[0] *= 1.6                  # first/last legs start/stop at rest -> need more time
        durs[-1] *= 1.6
    # Velocity and acceleration at interior points taken from a C2 cubic spline through
    # the knots; rest (v = a = 0) at both ends. Each leg is a quintic matching p, v, a
    # at its two ends -> the whole segment is C2 (no acceleration jumps, bounded jerk).
    knots = np.r_[0.0, np.cumsum(durs)]
    cs = CubicSpline(knots, pts, bc_type="clamped")
    vel, acc = cs(knots, 1), cs(knots, 2)
    vel[[0, -1]] = 0.0
    acc[[0, -1]] = 0.0
    t, n = _times(knots[-1], fs)
    leg = np.clip(np.searchsorted(knots, t, side="right") - 1, 0, K - 1)
    p = np.zeros((n, 3))
    for j in range(K):
        c = quintic_coeffs(pts[j], vel[j], acc[j], pts[j + 1], vel[j + 1], acc[j + 1], durs[j])
        m = leg == j
        tau = t[m] - knots[j]
        p[m] = np.vander(tau, 6, increasing=True) @ c
    return p, np.full(n, st["yaw"])


def seg_circle(s, st, fs, ctx):
    R, period = float(s["radius"]), float(s["period"])
    direction = -1.0 if s.get("direction", "ccw") == "cw" else 1.0
    ang, n = ramped_angle(2 * np.pi * s.get("turns", 1), 2 * np.pi / period,
                          s.get("ramp", period / 2), fs)
    ang *= direction
    c = st["p"] - np.array([R, 0.0, 0.0])
    p = c + R * np.column_stack([np.cos(ang), np.sin(ang), np.zeros(n)])
    p[:, 2] += s.get("climb", 0.0) * smoothstep(np.arange(1, n + 1) / n)
    return p, np.full(n, st["yaw"])


def seg_figure8(s, st, fs, ctx):
    A = float(s["size"]) / 2
    period = float(s["period"])
    ang, n = ramped_angle(2 * np.pi * s.get("turns", 1), 2 * np.pi / period,
                          s.get("ramp", period / 3), fs)
    dz = float(s.get("dz", 0.0))
    p = st["p"] + np.column_stack([A * np.sin(ang), A / 2 * np.sin(2 * ang),
                                   dz * np.sin(ang)])
    return p, np.full(n, st["yaw"])


def seg_yaw_spin(s, st, fs, ctx):
    ang, n = ramped_angle(2 * np.pi * s.get("turns", 1), np.deg2rad(s["rate_dps"]),
                          s.get("ramp", 1.0), fs)
    return np.tile(st["p"], (n, 1)), st["yaw"] + ang


def seg_random(s, st, fs, ctx):
    """Band-limited random motion, windowed so it starts/ends at rest at st['p']."""
    T = float(s["duration"])
    t, n = _times(T, fs)
    rng = np.random.default_rng(s.get("seed", ctx["rng"].integers(1 << 31)))
    fl = 50.0                                      # design at low rate, spline up
    tl = np.arange(0, T + 1 / fl, 1 / fl)
    pad = int(5 * fl / s.get("bandwidth_hz", 0.8))
    sos = butter(4, s.get("bandwidth_hz", 0.8), fs=fl, output="sos")
    w = sosfiltfilt(sos, rng.standard_normal((len(tl) + 2 * pad, 3)), axis=0)[pad:-pad]
    w /= w.std(axis=0)
    w *= np.broadcast_to(np.asarray(s.get("amplitude", [1.5, 1.5, 0.5]), float), (3,))
    x = make_interp_spline(tl, w, k=5)(t)          # C4 -> no spline-knot tones in the truth
    Tr = min(float(s.get("ramp", 1.5)), T / 4)
    env = smoothstep(t / Tr) * smoothstep((T - t) / Tr)
    d = env[:, None] * x
    # scale down if speed / acceleration limits are exceeded
    v = np.gradient(d, 1 / fs, axis=0)
    a = np.gradient(v, 1 / fs, axis=0)
    k = min(1.0, s.get("max_speed", np.inf) / np.linalg.norm(v, axis=1).max(),
            s.get("max_acc", np.inf) / np.linalg.norm(a, axis=1).max())
    tilt_max = np.deg2rad(s.get("max_tilt_deg", 50.0))     # keep a margin to the controller limit
    while k > 1e-3:
        f = k * a + 9.81 * EZ
        if np.all(np.arctan2(np.linalg.norm(f[:, :2], axis=1), f[:, 2]) <= tilt_max) and f[:, 2].min() > 2.0:
            break
        k *= 0.95
    return st["p"] + k * d, np.full(n, st["yaw"])


def seg_from_csv(s, st, fs, ctx):
    """CSV with header t,x,y,z[,yaw_deg].

    relative: true  -> x, y, z and yaw are offsets from the current position / heading.
    relative: false -> absolute values; the first row must match the current state.
    Interpolated with a quintic spline that starts and ends at rest (v = a = 0).
    """
    path = Path(s["file"])
    if not path.is_absolute():
        path = ctx["base_dir"] / path
    d = np.genfromtxt(path, delimiter=",", names=True)
    if d.ndim == 0 or len(d) < 2:
        raise ValueError(f"from_csv {path}: need at least 2 rows")
    tt = d["t"] - d["t"][0]
    if np.any(np.diff(tt) <= 0):
        raise ValueError(f"from_csv {path}: column t must be strictly increasing")
    xyz = np.column_stack([d["x"], d["y"], d["z"]])
    has_yaw = "yaw_deg" in d.dtype.names
    yaw_k = np.deg2rad(d["yaw_deg"]) if has_yaw else np.full(len(tt), st["yaw"])
    if s.get("relative", True):
        xyz = xyz - xyz[0] + st["p"]
        if has_yaw:
            yaw_k = st["yaw"] + np.unwrap(yaw_k - yaw_k[0])
    else:
        gap = np.linalg.norm(xyz[0] - st["p"])
        dyaw = np.degrees(abs(np.angle(np.exp(1j * (yaw_k[0] - st["yaw"])))))
        if gap > 0.05 or dyaw > 2.0:
            raise ValueError(
                f"from_csv {path} (relative: false): first row is {gap:.2f} m / {dyaw:.0f} deg "
                f"away from the current state {np.round(st['p'], 2).tolist()}, "
                f"{np.degrees(st['yaw']):.0f} deg. Add a goto before it, or use relative: true.")
        yaw_k = st["yaw"] + np.unwrap(np.r_[0.0, yaw_k - st["yaw"]])[1:]   # continue, no 360 jump
    def rest(z):                                                       # v = a = 0 at both ends
        return ([(1, z), (2, z)], [(1, z), (2, z)])
    t, n = _times(tt[-1], fs)
    p = make_interp_spline(tt, xyz, k=5, bc_type=rest(np.zeros(3)))(t)
    yaw = make_interp_spline(tt, yaw_k, k=5, bc_type=rest(0.0))(t)
    return p, yaw


SEGMENTS = {"hover": seg_hover, "goto": seg_goto, "waypoints": seg_waypoints,
            "circle": seg_circle, "figure8": seg_figure8, "yaw_spin": seg_yaw_spin,
            "random": seg_random, "from_csv": seg_from_csv}


# ---------------------------------------------------------------- build / check
def build_trajectory(cfg, fs, base_dir=".", rng=None):
    ctx = {"base_dir": Path(base_dir), "rng": rng or np.random.default_rng(0)}
    st = {"p": np.asarray(cfg.get("start", [0.0, 0.0, 1.0]), float),
          "yaw": np.deg2rad(cfg.get("start_yaw_deg", 0.0))}
    P, Y, S = [st["p"][None]], [np.array([st["yaw"]])], [np.array([0])]
    names = []
    for i, s in enumerate(cfg["segments"]):
        kind = s.get("type")
        if kind not in SEGMENTS:
            raise ValueError(f"segment {i}: unknown type '{kind}'. Valid: {list(SEGMENTS)}")
        p, yaw = SEGMENTS[kind](s, st, fs, ctx)
        P.append(p), Y.append(yaw), S.append(np.full(len(p), i))
        names.append(f"{i}:{kind}")
        st = {"p": p[-1].copy(), "yaw": float(yaw[-1])}
    p, yaw, seg = np.vstack(P), np.concatenate(Y), np.concatenate(S)
    dt = 1.0 / fs
    v = np.gradient(p, dt, axis=0)
    a = np.gradient(v, dt, axis=0)
    j = np.gradient(a, dt, axis=0)
    t = np.arange(len(p)) * dt
    return {"t": t, "p": p, "v": v, "a": a, "j": j, "yaw": yaw,
            "yaw_rate": np.gradient(yaw, dt), "seg_id": seg, "seg_names": names}


def check_feasibility(ref, P, G):
    """Reject trajectories the quad cannot physically fly (thrust / tilt limits)."""
    margin = G.thrust_margin
    f = P.m * (ref["a"] + P.g * EZ) + P.drag * ref["v"]
    T = np.linalg.norm(f, axis=1)
    tilt = np.degrees(np.arccos(np.clip(f[:, 2] / T, -1, 1)))
    problems = []
    for name, bad, val, lim in (("thrust [N]", T > margin * 4 * P.T_max, T, margin * 4 * P.T_max),
                                ("tilt [deg]", tilt > G.tilt_max_deg, tilt, G.tilt_max_deg)):
        if bad.any():
            i = int(np.argmax(val))
            problems.append(f"{name} peaks at {val[i]:.1f} > {lim:.1f} "
                            f"(t={ref['t'][i]:.2f}s, segment {ref['seg_names'][ref['seg_id'][i]]})")
    if problems:
        raise ValueError("Trajectory infeasible:\n  " + "\n  ".join(problems) +
                         "\n  -> slow it down (longer duration/period) or reduce size.")
    return {"thrust_peak": float(T.max()), "tilt_peak_deg": float(tilt.max()),
            "speed_peak": float(np.linalg.norm(ref["v"], axis=1).max())}
