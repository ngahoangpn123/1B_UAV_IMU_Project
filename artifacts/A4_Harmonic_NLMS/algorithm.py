import numpy as np
from scipy import signal

METHOD_ID = 'A4_Harmonic_NLMS'
USES_RPM = True


def _causal_hpf(arr, fc, fs):
    sos = signal.butter(2, fc, btype='highpass', fs=fs, output='sos')
    zi = signal.sosfilt_zi(sos)[:, :, None] * arr[0][None, None, :]
    out, _ = signal.sosfilt(sos, arr, axis=0, zi=zi)
    return out


def my_filter(x, motor, fs):
    # ===== A4 HARMONIC NLMS (CAUSAL, MATCHED-HPF ADAPTATION) =====
    x = np.asarray(x, dtype=float)
    if motor is None or len(x) < 2:
        return x.copy()
    motor = np.asarray(motor, dtype=float)
    if motor.ndim != 2 or motor.shape[1] == 0:
        return x.copy()

    N, C = x.shape

    # Causal rotor angle integral: phi[n] = sum_{i<=n} motor[i] / fs
    phi = np.cumsum(motor, axis=0) / fs

    # Harmonic basis for 1x, 2x, 3x rotor speeds (cos & sin for all 4 motors -> 24 features)
    harmonics = np.array([1.0, 2.0, 3.0])
    angles = (phi[:, :, None] * harmonics[None, None, :]).reshape(N, -1)
    R = np.concatenate([np.cos(angles), np.sin(angles)], axis=1)
    M = R.shape[1]

    # Apply the same causal 2nd-order HPF to both x and R in the weight-update loop
    # so slow maneuvers & gravity do not corrupt weights, with zero phase mismatch.
    fc_hp = min(60.0, 0.25 * fs)
    X_hp = _causal_hpf(x, fc_hp, fs)
    R_hp = _causal_hpf(R, fc_hp, fs)

    mu = 0.18
    eps = 1e-4
    leak = 1e-6
    W = np.zeros((M, C), dtype=float)
    y = np.empty_like(x)

    for n in range(N):
        rn_hp = R_hp[n]
        e_hp = X_hp[n] - (rn_hp @ W)
        step = mu / (float(rn_hp @ rn_hp) + eps)
        W = (1.0 - leak) * W + step * np.outer(rn_hp, e_hp)
        # Subtract estimated vibration from original x[n] -> preserves low-freq motion with ~0 delay
        y[n] = x[n] - (R[n] @ W)

    return y
    # ===== END =====
