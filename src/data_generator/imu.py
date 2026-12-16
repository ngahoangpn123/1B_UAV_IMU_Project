"""Add the two common noise types to the clean simulated IMU signals.

    meas[n] = true[n] + vibration[n] + white_noise[n]        for every sample n

vibration = sum over 4 motors i and harmonics k of
            harmonics[k] * amp * (w_i / w_hover)^2 * sin(k * phi_i + theta_ik)
phi_i(t)  = integral of motor speed w_i(t)  (rotor angle: correct when the speed changes)
theta_ik  = random initial phase, drawn once per file from the seed
white_noise ~ N(0, sigma^2), sigma = density * sqrt(fs / 2)

Parameters: `vibration` and `sensor_noise` sections of configs/common.yaml.
"""
import numpy as np


def motor_vibration(wm, w_hover, amp, axis_gain, harmonics, fs, rng):
    """Harmonic vibration from the 4 rotors, shape (N, 3)."""
    phi = np.cumsum(wm, axis=0) / fs                        # rotor angle [rad], (N, 4)
    scale = (wm / w_hover) ** 2                            # imbalance force ~ speed^2
    out = np.zeros((len(wm), 3))
    for k, Ak in enumerate(harmonics, start=1):
        theta = rng.uniform(0, 2 * np.pi, size=(4, 3))      # random phase per motor and axis
        for i in range(4):
            out += (amp * Ak * scale[:, i:i + 1]) * np.sin(k * phi[:, i:i + 1] + theta[i])
    return out * np.asarray(axis_gain)


def apply_imu(sim, P, common, fs, rng):
    vib_cfg, noise_cfg = common["vibration"], common["sensor_noise"]
    N = len(sim["t"])
    out = {}
    for name in ("gyro", "acc"):
        vib = motor_vibration(sim["motor_speed"], P.w_hover, vib_cfg[f"{name}_amp"],
                              vib_cfg[f"{name}_axis_gain"], vib_cfg["harmonics"], fs, rng)
        noise = rng.standard_normal((N, 3)) * noise_cfg[f"{name}_density"] * np.sqrt(fs / 2)
        out[f"{name}_meas"] = sim[f"{name}_true"] + vib + noise
        out[f"{name}_vib"] = vib
        out[f"{name}_noise"] = noise
    return out
