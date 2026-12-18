"""Plot a generated dataset to inspect the signals.

    python3 -m src.data_generator.plot_signals --data data/baseline/line
    -> artifacts/figures/line/fig1_trajectory.png ... fig6_spectrogram.png
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.signal import spectrogram, welch  # noqa: E402

AX = ["x", "y", "z"]
C = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd"]


def shade_segments(ax, t, seg, n_seg):
    for i in range(1, n_seg, 2):
        m = np.flatnonzero(seg == i)
        if len(m):
            ax.axvspan(t[m[0]], t[m[-1]], color="0.92", zorder=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="prefix, e.g. data/baseline/line")
    ap.add_argument("--out", help="output folder (default artifacts/figures/<name>)")
    ap.add_argument("--zoom", type=float, help="start time [s] of the 0.3 s zoom window")
    a = ap.parse_args()

    inp, tru = np.load(f"{a.data}_input.npz"), np.load(f"{a.data}_truth.npz")
    meta = json.loads(str(inp["meta"]))
    fs, f_hover = meta["fs"], meta["common"]["drone"]["hover_rotor_hz"]
    out = Path(a.out or f"artifacts/figures/{Path(a.data).name}")
    out.mkdir(parents=True, exist_ok=True)

    t = inp["t"]
    gm, am, gt, at = inp["gyro_meas"], inp["acc_meas"], tru["gyro_true"], tru["acc_true"]
    wm = inp["motor_speed"] / (2 * np.pi)                    # rotor frequency [Hz]
    seg, names = tru["seg_id"], [str(s) for s in tru["seg_names"]]
    zi = int(np.argmax(gt.std(axis=0)))                      # gyro axis with the most motion

    # fig1: trajectory
    p, pr = tru["p"], tru["p_ref"]
    fig, axs = plt.subplots(1, 3, figsize=(16, 4.6))
    axs[0].plot(pr[:, 0], pr[:, 1], "k--", lw=1, label="reference (p_ref)")
    axs[0].plot(p[:, 0], p[:, 1], C[0], lw=1.2, label="actual flight (p)")
    axs[0].set(xlabel="x [m]", ylabel="y [m]", title="Top view")
    axs[0].axis("equal"); axs[0].legend(fontsize=8)
    for i in range(3):
        axs[1].plot(t, p[:, i], color=C[i], label=AX[i])
        axs[1].plot(t, pr[:, i], "k--", lw=0.7)
    axs[1].set(xlabel="time [s]", ylabel="position [m]", title="Position vs time (dashed = reference)")
    axs[1].legend(fontsize=8)
    axs[2].plot(t, 100 * np.linalg.norm(p - pr, axis=1), C[3])
    axs[2].set(xlabel="time [s]", ylabel="error [cm]", title="Trajectory tracking error")
    for ax in axs[1:]:
        shade_segments(ax, t, seg, len(names))
    fig.tight_layout(); fig.savefig(out / "fig1_trajectory.png", dpi=120); plt.close(fig)

    # fig2: motor speeds
    fig, ax = plt.subplots(figsize=(14, 4))
    shade_segments(ax, t, seg, len(names))
    for i in range(4):
        ax.plot(t, wm[:, i], color=C[i], lw=0.9, label=f"motor {i + 1}")
    ax.axhline(f_hover, color="k", ls=":", lw=0.8)
    ax.set(xlabel="time [s]", ylabel="rotor speed [rev/s = Hz]",
           title="Rotor speed of the 4 motors = fundamental vibration frequency (grey bands = trajectory segments)")
    ax.legend(ncol=4, fontsize=8, loc="lower right")
    y = ax.get_ylim()[1]
    for i, n in enumerate(names):
        m = np.flatnonzero(seg == i)
        if len(m):
            ax.text(t[m[len(m) // 2]], y, n.split(":")[1], ha="center", va="bottom", fontsize=8)
    fig.tight_layout(); fig.savefig(out / "fig2_motors.png", dpi=120); plt.close(fig)

    # fig3 / fig4: full-length signals
    for fname, meas, true, unit, title in (("fig3_gyro.png", gm, gt, "rad/s", "Gyroscope"),
                                           ("fig4_acc.png", am, at, "m/s²", "Accelerometer (specific force incl. gravity)")):
        fig, axs = plt.subplots(3, 1, figsize=(14, 8), sharex=True)
        for i in range(3):
            shade_segments(axs[i], t, seg, len(names))
            axs[i].plot(t, meas[:, i], color="0.6", lw=0.4, label="measured")
            axs[i].plot(t, true[:, i], color=C[i], lw=1.2, label="true")
            axs[i].set_ylabel(f"{AX[i]} [{unit}]")
        axs[0].legend(loc="upper right", fontsize=8)
        axs[0].set_title(f"{title}: measured (grey) and true (colour) signals")
        axs[-1].set_xlabel("time [s]")
        fig.tight_layout(); fig.savefig(out / fname, dpi=120); plt.close(fig)

    # fig5: zoom 0.3 s
    t0 = a.zoom if a.zoom is not None else max(t[0], t[np.argmax(np.abs(gt[:, zi]))] - 0.15)
    m = (t >= t0) & (t <= t0 + 0.3)
    fig, axs = plt.subplots(2, 2, figsize=(15, 7), sharex=True)
    for col, (meas, true, vib, noise, unit, nm) in enumerate((
            (gm, gt, tru["gyro_vib"], tru["gyro_noise"], "rad/s", f"gyro {AX[zi]}"),
            (am, at, tru["acc_vib"], tru["acc_noise"], "m/s²", f"acc {AX[zi]}"))):
        axs[0, col].plot(t[m], meas[m, zi], color="0.6", lw=0.8, label="measured = true + vibration + white noise")
        axs[0, col].plot(t[m], true[m, zi], color=C[0], lw=2, label="true")
        axs[0, col].set(ylabel=f"{nm} [{unit}]", title=f"{nm}: 0.3 s zoom")
        axs[0, col].legend(fontsize=8)
        axs[1, col].plot(t[m], vib[m, zi], color=C[3], lw=0.9, label="noise 1: motor vibration")
        axs[1, col].plot(t[m], noise[m, zi], color=C[2], lw=0.9, label="noise 2: white noise")
        axs[1, col].set(xlabel="time [s]", ylabel=unit, title="The two added noise components")
        axs[1, col].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "fig5_zoom.png", dpi=120); plt.close(fig)

    # fig6: power spectrum + spectrogram
    fig, axs = plt.subplots(1, 2, figsize=(16, 5))
    for sig, lab, col in ((gm[:, zi], "measured", "0.4"), (gt[:, zi], "true", C[0])):
        f, Pxx = welch(sig, fs=fs, nperseg=4096)
        axs[0].semilogy(f, Pxx, color=col, lw=1, label=lab)
    for k in (1, 2, 3):
        axs[0].axvline(k * f_hover, color="k", ls=":", lw=0.7)
    axs[0].set(xlabel="frequency [Hz]", ylabel="PSD [(rad/s)²/Hz]", xlim=(0, fs / 2),
               title=f"Power spectral density, gyro {AX[zi]} (dotted: 1, 2, 3 × {f_hover:.0f} Hz)")
    axs[0].legend(fontsize=8)
    f, ts, S = spectrogram(gm[:, zi], fs=fs, nperseg=1024, noverlap=768)
    SdB = 10 * np.log10(S + 1e-12)
    axs[1].pcolormesh(ts, f, SdB, shading="auto", cmap="magma", vmin=np.percentile(SdB, 30))
    for k in (1, 2, 3):
        axs[1].plot(t[::200], k * wm.mean(axis=1)[::200], color="cyan", lw=0.8, ls="--")
    axs[1].set(xlabel="time [s]", ylabel="frequency [Hz]", ylim=(0, fs / 2),
               title="Spectrogram (dashed: k × rotor speed)")
    fig.tight_layout(); fig.savefig(out / "fig6_spectrum.png", dpi=120); plt.close(fig)
    print(f"  figures -> {out}/")


if __name__ == "__main__":
    main()
