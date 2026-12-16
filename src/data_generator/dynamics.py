"""6-DOF rigid-body quadrotor dynamics with first-order motors, RK4 integration.

State x (17): p(3) world, v(3) world, q(4) body->world, w(3) body rate, wm(4) motor speed.
"""
import numpy as np

from .controller import control
from .rotation import quat_from_yaw, quat_mul, quat_to_R

EZ = np.array([0.0, 0.0, 1.0])


def deriv(x, w_cmd, P):
    v, q, w, wm = x[3:6], x[6:10], x[10:13], x[13:17]
    T_i = P.kf * wm**2
    u = P.A @ T_i                                  # [T, tau_x, tau_y, tau_z]
    R = quat_to_R(q)
    dp = v
    dv = R @ (u[0] * EZ) / P.m - P.g * EZ - P.drag / P.m * v
    dq = 0.5 * quat_mul(q, np.r_[0.0, w])
    dw = P.J_inv @ (u[1:] - np.cross(w, P.Jm @ w))
    dwm = (w_cmd - wm) / P.tau_motor
    return np.concatenate([dp, dv, dq, dw, dwm])


def rk4_step(x, w_cmd, dt, P, k1=None):
    if k1 is None:
        k1 = deriv(x, w_cmd, P)
    k2 = deriv(x + 0.5 * dt * k1, w_cmd, P)
    k3 = deriv(x + 0.5 * dt * k2, w_cmd, P)
    k4 = deriv(x + dt * k3, w_cmd, P)
    x = x + dt / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)
    x[6:10] /= np.linalg.norm(x[6:10])
    return x


def initial_state(p0, yaw0, P, wm0=None):
    x = np.zeros(17)
    x[0:3] = p0
    x[6:10] = quat_from_yaw(yaw0)
    x[13:17] = P.w_hover if wm0 is None else wm0
    return x


def specific_force(x, dx, P):
    """Accelerometer truth: R^T (a - g_vec). Hover -> [0, 0, +g], free fall -> 0."""
    R = quat_to_R(x[6:10])
    return R.T @ (dx[3:6] + P.g * EZ)


def simulate(ref, P, G, fs, command_fn=None):
    """Closed-loop flight along `ref`. Returns per-sample logs (sample n = state at t[n]).

    command_fn(n, x) -> w_cmd overrides the controller (used by open-loop tests).
    """
    dt = 1.0 / fs
    N = len(ref["t"])
    x = initial_state(ref["p"][0], ref["yaw"][0], P)
    out = {k: np.zeros((N, d)) for k, d in
           (("p", 3), ("v", 3), ("q", 4), ("gyro_true", 3), ("acc_true", 3),
            ("motor_speed", 4), ("motor_cmd", 4))}
    for n in range(N):
        if command_fn is None:
            w_cmd = control(x, ref["p"][n], ref["v"][n], ref["a"][n],
                            ref["j"][n], ref["yaw"][n], ref["yaw_rate"][n], P, G)
        else:
            w_cmd = command_fn(n, x)
        k1 = deriv(x, w_cmd, P)
        out["p"][n] = x[0:3]
        out["v"][n] = x[3:6]
        out["q"][n] = x[6:10]
        out["gyro_true"][n] = x[10:13]
        out["acc_true"][n] = specific_force(x, k1, P)
        out["motor_speed"][n] = x[13:17]
        out["motor_cmd"][n] = w_cmd
        x = rk4_step(x, w_cmd, dt, P, k1)
    out["t"] = np.asarray(ref["t"])
    return out
