
import numpy as np


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x**3 * (10 - 15*x + 6*x**2)


def ramped_angle(total, rate, ramp, fs):
    """
    Generate a smooth angular profile.

    Returns:
        angle: sampled angular displacement
        n: number of samples
    """

    # Validate parameters
    try:
        total = float(total)
        rate = abs(float(rate))
        ramp = float(ramp)
        fs = float(fs)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "total, rate, ramp and fs must be numeric"
        ) from exc

    if not np.isfinite(total):
        raise ValueError("total must be finite")

    if not np.isfinite(rate) or rate <= 0:
        raise ValueError("rate must be positive and finite")

    if not np.isfinite(ramp) or ramp <= 0:
        raise ValueError("ramp must be positive and finite")

    if not np.isfinite(fs) or fs <= 0:
        raise ValueError("fs must be positive and finite")

    # Zero rotation: no angular displacement
    if total == 0:
        return np.zeros(1), 1

    # Adjust ramp if the requested angle is too small
    t_const = abs(total) / rate - ramp

    if t_const < 0:
        ramp = abs(total) / rate
        t_const = 0.0

    T = 2.0 * ramp + t_const

    n = max(1, int(round(T * fs)))
    t = np.arange(1, n + 1) / fs

    # Smooth acceleration and deceleration profile
    r = np.minimum(
        smoothstep(t / ramp),
        smoothstep((T - t) / ramp)
    )

    cumulative = np.cumsum(r)

    if not np.all(np.isfinite(cumulative)):
        raise ValueError("Generated angular profile is not finite")

    if cumulative[-1] <= 0:
        raise ValueError(
            "Angular profile is unresolved at this sampling rate"
        )

    angle = cumulative * (total / cumulative[-1])

    if not np.all(np.isfinite(angle)):
        raise ValueError("Generated angle contains non-finite values")

    return angle, n

