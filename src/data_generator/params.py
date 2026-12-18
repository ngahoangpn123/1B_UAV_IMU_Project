"""Load the common parameters (configs/common.yaml) into objects used by the simulator.

Frame convention: body FLU (x forward, y left, z up), world z up. SI units.
"""
from pathlib import Path

import numpy as np
import yaml

COMMON_FILE = Path(__file__).resolve().parents[2] / "configs" / "common.yaml"


def load_common(path=COMMON_FILE):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


class QuadParams:
    """Physical quadrotor model derived from the `drone` section."""

    def __init__(self, drone):
        self.m = float(drone["mass_kg"])
        self.g = float(drone["gravity_m_s2"])
        self.arm = float(drone["arm_m"])
        self.Jm = np.diag(np.asarray(drone["inertia_kg_m2"], float))
        self.J_inv = np.linalg.inv(self.Jm)
        self.f_hover_hz = float(drone["hover_rotor_hz"])
        self.km_over_kf = float(drone["torque_to_thrust_m"])
        self.tau_motor = float(drone["motor_time_const_s"])
        self.drag = float(drone["drag_N_per_m_s"])

        self.w_hover = 2 * np.pi * self.f_hover_hz              # [rad/s]
        self.kf = self.m * self.g / 4 / self.w_hover**2         # T_i = kf w_i^2 (hover balances weight)
        self.km = self.km_over_kf * self.kf                     # Q_i = km w_i^2
        self.T_max = float(drone["thrust_to_weight"]) * self.m * self.g / 4
        self.T_min = float(drone["idle_thrust_frac"]) * self.T_max
        self.w_max = np.sqrt(self.T_max / self.kf)

        # X layout: 1 front-left, 2 front-right, 3 rear-right, 4 rear-left
        d = self.arm / np.sqrt(2)
        self.r = np.array([[d, d, 0], [d, -d, 0], [-d, -d, 0], [-d, d, 0]])
        s = np.asarray(drone["motor_spin"], float)
        # [T, tau_x, tau_y, tau_z] = A @ [T1..T4]
        #   tau = r x [0,0,T]  ->  tau_x = y*T, tau_y = -x*T
        #   rotor reaction torque is opposite to its spin -> tau_z = -s*Q
        self.A = np.vstack([np.ones(4), self.r[:, 1], -self.r[:, 0], -s * self.km_over_kf])
        self.A_inv = np.linalg.inv(self.A)


class Gains:
    """Cascaded controller gains from the `controller` and `limits` sections."""

    def __init__(self, controller, limits):
        self.kp = np.asarray(controller["kp_position"], float)
        self.kd = np.asarray(controller["kd_velocity"], float)
        self.kR = np.asarray(controller["k_attitude"], float)
        self.kw = np.asarray(controller["k_rate"], float)
        self.tilt_max_deg = float(limits["tilt_max_deg"])
        self.thrust_margin = float(limits["thrust_margin"])


def build_models(common):
    return QuadParams(common["drone"]), Gains(common["controller"], common["limits"])
