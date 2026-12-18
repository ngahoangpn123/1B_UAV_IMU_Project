"""Extra trajectory segments for challenge data (zig-zag, tilt wobble, circle + tilt, bobbing).

Importing this module registers `combo` and `zigzag` into trajectory.SEGMENTS, so
trajectory.py / generate.py stay untouched and every old YAML file works as before.

A `combo` segment = BASE path + OSCILLATION overlays, always starting and ending at rest
(v = a = 0), so it joins any other segment smoothly.

    base  : straight line (travel, dz)  or  circle {radius, turns, direction}
    overlays (all optional, all fade in/out with a smooth envelope):
        lateral  {amp, hz, shape: triangle|sine}   side-to-side motion  -> zig-zag
        roll_deg / roll_hz                          roll oscillation (about body x)
        pitch_deg / pitch_hz / tilt_phase_deg       pitch oscillation (about body y)
        bob      {amp, hz}                          altitude oscillation -> fast RPM changes
        yaw_total_deg, yaw_osc {amp_deg, hz}        heading sweep / yaw wobble

Why roll/pitch are specified as ANGLES: a quadrotor cannot tilt without accelerating
sideways (thrust vector = attitude), so "rotate about a horizontal axis" is produced by a
lateral/longitudinal acceleration a = g*tan(angle). Position amplitude is then
A = g*tan(angle) / (2*pi*f)^2, which the code computes for you.
Roll and pitch at the same frequency with 90 deg phase give a conical (circling) tilt.
"""
import numpy as np

from ...trajectory import SEGMENTS, _times, smoothstep

G0 = 9.81
EZ = np.array([0.0, 0.0, 1.0])


def _tri(x):
    """Triangle wave truncated to 2 odd harmonics. A sharp triangle needs infinite lateral
    acceleration at its corners (a sine peaks at w^2*A; 3 harmonics already ~2.4x that);
    keeping 2 rounds the corners (~1.6x) so the quad can still follow it."""
    return 8 / np.pi**2 * (np.sin(x) - np.sin(3 * x) / 9)


def _progress(t, T, ramp):
    """0 -> 1 progress whose RATE ramps up, stays constant, ramps down (zero v and a at the
    ends, near-constant speed in the middle -> a circle keeps a steady angular rate)."""
    ramp = min(ramp, T / 2)
    rate = np.minimum(smoothstep(t / ramp), smoothstep((T - t) / ramp))
    c = np.cumsum(rate)
    return c / c[-1]


def _tilt_amp(deg, hz):
    return G0 * np.tan(np.deg2rad(deg)) / (2 * np.pi * hz) ** 2


def _flyable(d, fs, tilt_max_deg, thrust_max_g):
    """Quick feasibility test of a displacement path (drag neglected, margin left for it)."""
    a = np.gradient(np.gradient(d, 1 / fs, axis=0), 1 / fs, axis=0)
    f = a + G0 * EZ
    fn = np.linalg.norm(f, axis=1)
    tilt = np.arccos(np.clip(f[:, 2] / fn, -1, 1))
    return (tilt.max() <= np.deg2rad(tilt_max_deg) and fn.max() <= thrust_max_g * G0
            and f[:, 2].min() > 0.35 * G0)


def seg_combo(s, st, fs, ctx):
    T = float(s["duration"])
    t, n = _times(T, fs)
    T = n / fs
    ramp = min(float(s.get("ramp", 1.5)), T / 4)
    prog = _progress(t, T, float(s.get("travel_ramp", T / 5)))
    env = smoothstep(t / ramp) * smoothstep((T - t) / ramp)

    psi = np.deg2rad(s["heading_deg"]) if "heading_deg" in s else st["yaw"]
    ex = np.array([np.cos(psi), np.sin(psi), 0.0])        # direction of travel
    ey = np.array([-np.sin(psi), np.cos(psi), 0.0])       # to the left of it

    # ---- base path (relative to the start point)
    if "circle" in s:
        c = s["circle"]
        R = float(c["radius"])
        ang = (-1.0 if c.get("direction", "ccw") == "cw" else 1.0) * 2 * np.pi * float(c.get("turns", 1)) * prog
        base = R * np.outer(np.cos(ang) - 1, ex) + R * np.outer(np.sin(ang), ey)   # starts at angle 0
    else:
        base = np.outer(prog, float(s.get("travel", 0.0)) * ex)
    base = base + np.outer(prog * float(s.get("dz", 0.0)), EZ)

    # ---- oscillation overlays
    osc = np.zeros((n, 3))
    if "lateral" in s:
        c = s["lateral"]
        wave = _tri if c.get("shape", "triangle") == "triangle" else np.sin
        osc += np.outer(float(c["amp"]) * env * wave(2 * np.pi * float(c["hz"]) * t), ey)
    for key, axis, ph in (("roll", ey, 0.0), ("pitch", ex, np.deg2rad(float(s.get("tilt_phase_deg", 0.0))))):
        if f"{key}_deg" in s:
            hz = float(s.get(f"{key}_hz", 1.0))
            osc += np.outer(_tilt_amp(float(s[f"{key}_deg"]), hz) * env * np.sin(2 * np.pi * hz * t + ph), axis)
    if "bob" in s:
        c = s["bob"]
        osc += np.outer(float(c["amp"]) * env * np.sin(2 * np.pi * float(c["hz"]) * t), EZ)

    # ---- scale the overlays down (never the base) until the path is flyable
    tilt_max, g_max = float(s.get("max_tilt_deg", 40.0)), float(s.get("max_thrust_g", 1.8))
    k = 1.0
    while not _flyable(base + k * osc, fs, tilt_max, g_max):
        k *= 0.93
        if k < 0.05:
            raise ValueError("combo segment is not flyable even with 5 % of its oscillation: "
                             "increase duration / lower frequency, or reduce the base motion")
    if k < 1.0:
        print(f"  [combo] oscillation scaled to {100 * k:.0f} % to stay within tilt/thrust limits")

    # ---- yaw
    yaw = st["yaw"] + np.deg2rad(float(s.get("yaw_total_deg", 0.0))) * prog
    if "yaw_osc" in s:
        c = s["yaw_osc"]
        yaw = yaw + np.deg2rad(float(c["amp_deg"])) * env * np.sin(2 * np.pi * float(c["hz"]) * t)
    return st["p"] + base + k * osc, yaw


def seg_zigzag(s, st, fs, ctx):
    """combo with a lateral triangle wave by default (override any key in the YAML)."""
    return seg_combo({"lateral": {"amp": 1.0, "hz": 0.3, "shape": "triangle"}, **s}, st, fs, ctx)


SEGMENTS.update(combo=seg_combo, zigzag=seg_zigzag)