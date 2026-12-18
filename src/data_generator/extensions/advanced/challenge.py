"""Disturbance injection ("challenge") on top of a normal generator output.

The common model in configs/common.yaml is NOT touched. We take the dataset it produced and
add realistic extra problems, all configured in configs/advanced/challenge_levels.yaml:

  motor_mismatch  rotors do not spin at exactly the same speed -> vibration lines of the 4
                  motors split apart instead of sitting on top of each other
  resonances      frame resonance: vibration is amplified near a FIXED frequency, so a line
                  that sweeps with RPM suddenly gets loud when it crosses it
  tones           fixed-frequency interference that does NOT follow RPM (ESC/PWM, gimbal)
  broadband       prop-wash / turbulence: band-limited noise that grows with throttle^2
  impulses        short damped shocks (landing gear tap, gust, bump)
  noise_bursts    short intervals where the white noise gets much stronger
  rpm_sensor      the RPM the algorithm RECEIVES is corrupted: update rate, delay, noise,
                  quantisation, dropouts, glitches. The exact RPM goes to the truth file.

Bookkeeping: meas = true + vib + noise still holds exactly.
  vib   = harmonic vibration (with mismatch) + resonance gain      (follows the rotors)
  noise = white + broadband + tones + impulses + bursts            (everything else)
Extra truth keys: gyro_inject / acc_inject (= this dataset minus the plain generate.py dataset
of the same seed; with motor_mismatch it includes the re-drawn vibration phases),
motor_speed_true (exact rotor speed), rpm_flag (N,4 bit0 = dropout, bit1 = glitch).
Approximation: mismatch changes the rotor speeds seen by vibration and by the RPM sensor only;
the flight itself is not re-simulated, so keep std_pct small (a few %).
"""
import numpy as np
from scipy.signal import butter, iirpeak, lfilter, sosfilt

from ...imu import motor_vibration
from ...params import build_models

SENS = ("gyro", "acc")
GUARD_S = 1.0        # no shocks/bursts in the first second: algorithms may calibrate on it


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def _band_noise(rng, shape, fs, lo, hi):
    """Unit-variance band-limited Gaussian noise."""
    sos = butter(4, [lo, hi], btype="bandpass", fs=fs, output="sos")
    x = sosfilt(sos, rng.standard_normal(shape), axis=0)
    return x / x.std(axis=0)


def _event_mask(N, fs, rate_per_s, dur_s, rng, guard_s=0.0):
    """Boolean mask of randomly placed events (Poisson arrivals, fixed length)."""
    mask = np.zeros(N, bool)
    L = max(1, int(round(dur_s * fs)))
    g = int(guard_s * fs)
    if N - L <= g:
        return mask
    for i0 in rng.integers(g, N - L, size=rng.poisson(rate_per_s * N / fs)):
        mask[i0:i0 + L] = True
    return mask


def _rpm_sensor(wm, fs, c, rng):
    """What an ESC telemetry link would deliver instead of the exact rotor speed."""
    N = len(wm)
    out, flag = wm.copy(), np.zeros(wm.shape, np.uint8)
    if not c:
        return out, flag
    if "rate_hz" in c:                                         # slow update, zero-order hold
        step = fs / c["rate_hz"]
        out = out[(np.floor(np.arange(N) / step) * step).astype(int)]
    d = int(round(c.get("delay_ms", 0.0) * fs / 1000))         # transport delay
    if d:
        out = np.vstack([np.repeat(out[:1], d, axis=0), out[:-d]])
    if "noise_hz" in c:
        out = out + rng.normal(0.0, c["noise_hz"] * 2 * np.pi, out.shape)
    if "quant_hz" in c:                                        # eRPM resolution
        q = c["quant_hz"] * 2 * np.pi
        out = np.round(out / q) * q
    clean = out.copy()
    for m in range(4):
        if "dropout" in c:                                     # link lost -> last value held
            mk = _event_mask(N, fs, c["dropout"]["rate_per_s"], c["dropout"]["dur_ms"] / 1000, rng)
            idx = np.maximum.accumulate(np.where(mk, 0, np.arange(N)))
            out[:, m] = out[idx, m]
            flag[mk, m] |= 1
        if "glitch" in c:                                      # corrupted frame -> wrong value
            mk = _event_mask(N, fs, c["glitch"]["rate_per_s"], c["glitch"]["dur_ms"] / 1000, rng)
            out[mk, m] = clean[mk, m] * (1 + rng.choice([-1, 1]) * c["glitch"]["mag_pct"] / 100)
            flag[mk, m] |= 2
    return out, flag


def apply_challenge(inp, truth, common, cfg, rng):
    """Modify `inp` / `truth` in place; return a dict of what was added (goes into meta)."""
    fs = float(common["sampling"]["fs_hz"])
    P, _ = build_models(common)
    vcfg, ncfg = common["vibration"], common["sensor_noise"]
    t, N = inp["t"], len(inp["t"])
    wm = inp["motor_speed"].copy()
    log = {}

    vib0 = {s: truth[f"{s}_vib"].copy() for s in SENS}
    noi0 = {s: truth[f"{s}_noise"].copy() for s in SENS}
    vib = {s: v.copy() for s, v in vib0.items()}
    noi = {s: v.copy() for s, v in noi0.items()}

    if "motor_mismatch" in cfg:                       # vibration re-synthesised at the true rotor speeds
        sig = cfg["motor_mismatch"]["std_pct"] / 100
        delta = np.clip(rng.normal(0.0, sig, size=4), -2 * sig, 2 * sig)   # no absurd outliers
        wm = wm * (1 + delta)
        for s in SENS:
            vib[s] = motor_vibration(wm, P.w_hover, vcfg[f"{s}_amp"], vcfg[f"{s}_axis_gain"],
                                     vcfg["harmonics"], fs, rng)
        log["motor_mismatch_pct"] = np.round(delta * 100, 3).tolist()

    drive = {s: v.copy() for s, v in vib.items()}     # what shakes the frame (before resonances)
    for r in cfg.get("resonances", []):               # peak filter (unity gain at f0) added in parallel
        b, a = iirpeak(r["f_hz"], r["q"], fs=fs)
        for s in SENS:
            vib[s] = vib[s] + r["gain"] * lfilter(b, a, drive[s], axis=0)

    if "broadband" in cfg:
        c = cfg["broadband"]
        level = ((wm.mean(axis=1) / P.w_hover) ** 2)[:, None]      # prop wash ~ throttle^2
        for s in SENS:
            noi[s] += _band_noise(rng, (N, 3), fs, c["f_lo_hz"], c["f_hi_hz"]) * c[f"{s}_rms"] * level

    for tn in cfg.get("tones", []):
        for s in SENS:
            noi[s] += tn[f"{s}_amp"] * np.sin(2 * np.pi * tn["f_hz"] * t[:, None] + rng.uniform(0, 2 * np.pi, 3))

    if "impulses" in cfg:
        c = cfg["impulses"]
        L = int(0.12 * fs)
        k = np.arange(L) / fs
        for _ in range(rng.poisson(c["rate_hz"] * N / fs)):
            i0 = int(rng.integers(int(GUARD_S * fs), N - L))
            kern = np.exp(-k / (c["decay_ms"] / 1000)) * np.sin(2 * np.pi * rng.uniform(*c["f_range_hz"]) * k)
            for s in SENS:
                amp = c[f"{s}_amp"] * rng.choice([-1, 1], 3) * rng.uniform(0.5, 1.0, 3)
                noi[s][i0:i0 + L] += kern[:, None] * amp

    if "noise_bursts" in cfg:
        c = cfg["noise_bursts"]
        for _ in range(rng.poisson(c["rate_per_min"] * N / fs / 60)):
            L = int(rng.uniform(*c["dur_s"]) * fs)
            i0 = int(rng.integers(int(GUARD_S * fs), max(int(GUARD_S * fs) + 1, N - L)))
            for s in SENS:
                sigma = ncfg[f"{s}_density"] * np.sqrt(fs / 2)
                noi[s][i0:i0 + L] += c["gain"] * sigma * rng.standard_normal((len(noi[s][i0:i0 + L]), 3))

    rpm, flag = _rpm_sensor(wm, fs, cfg.get("rpm_sensor"), rng)

    for s in SENS:
        inject = (vib[s] - vib0[s]) + (noi[s] - noi0[s])
        truth[f"{s}_vib"], truth[f"{s}_noise"], truth[f"{s}_inject"] = vib[s], noi[s], inject
        inp[f"{s}_meas"] = truth[f"{s}_true"] + vib[s] + noi[s]
        log[f"{s}_inject_rms"] = _rms(inject)
    inp["motor_speed"] = rpm
    truth["motor_speed_true"], truth["rpm_flag"] = wm, flag
    log["rpm_err_rms_hz"] = _rms(rpm - wm) / (2 * np.pi)
    return log