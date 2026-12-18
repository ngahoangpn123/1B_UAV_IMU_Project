"""Cascaded geometric controller: position -> attitude -> body rate -> motor speeds.

The controller reads the TRUE simulated state (not the noisy IMU), so the generated
data does not depend on any team's filter.
"""
import numpy as np

from .rotation import quat_to_R, vee

EZ = np.array([0.0, 0.0, 1.0])


def control(x, p_ref, v_ref, a_ref, j_ref, yaw_ref, yaw_rate_ref, P, G):
    p, v, q, w = x[0:3], x[3:6], x[6:10], x[10:13]
    R = quat_to_R(q)

    # 1) position PD + acceleration feed-forward + drag compensation -> desired force
    a_cmd = a_ref + G.kp * (p_ref - p) + G.kd * (v_ref - v)
    f = P.m * (a_cmd + P.g * EZ) + P.drag * v
    # limit tilt so the vehicle never tries to fly sideways/upside-down
    fz_min = np.linalg.norm(f) * np.cos(np.deg2rad(G.tilt_max_deg))
    if f[2] < fz_min:
        f_xy = f[:2]
        n_xy = np.linalg.norm(f_xy)
        fz = max(f[2], 0.3 * P.m * P.g)
        lim = fz * np.tan(np.deg2rad(G.tilt_max_deg))
        f = np.r_[f_xy * min(1.0, lim / max(n_xy, 1e-9)), fz]
    T = float(f @ R[:, 2])

    # 2) desired attitude from force direction + yaw
    zb = f / np.linalg.norm(f)
    xc = np.array([np.cos(yaw_ref), np.sin(yaw_ref), 0.0])
    yb = np.cross(zb, xc)
    yb /= np.linalg.norm(yb)
    R_des = np.column_stack([np.cross(yb, zb), yb, zb])

    # 3) angular-velocity feed-forward from trajectory jerk (Mellinger & Kumar 2011):
    #    the thrust direction must rotate as the reference acceleration changes
    h = P.m / max(T, 1e-3) * (j_ref - (zb @ j_ref) * zb)
    w_ff = np.array([-h @ yb, h @ R_des[:, 0], yaw_rate_ref * zb[2]])   # in desired frame

    # 4) attitude error (Lee et al. 2010) -> body-rate command
    e_R = 0.5 * vee(R_des.T @ R - R.T @ R_des)
    w_des = -G.kR * e_R + R.T @ R_des @ w_ff

    # 5) rate loop -> torque
    tau = P.Jm @ (G.kw * (w_des - w)) + np.cross(w, P.Jm @ w)

    # 6) mixer -> per-motor thrust (idle..max) -> motor speed command
    T_i = np.clip(P.A_inv @ np.r_[T, tau], P.T_min, P.T_max)
    return np.sqrt(T_i / P.kf)
