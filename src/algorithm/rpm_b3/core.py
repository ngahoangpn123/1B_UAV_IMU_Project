"""Causal per-motor RPM notch; interface 0.2.4. No truth access."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy import signal

def lowpass_causal(x, fc, fs):
    sos = signal.butter(2, fc, fs=fs, output='sos')
    zi = signal.sosfilt_zi(sos)
    return np.column_stack([
        signal.sosfilt(sos, x[:, k], zi=zi*x[0,k])[0]
        for k in range(x.shape[1])
    ])

def dynamic_notch(x, motor_rad_s, fs, q=20.0, h=3):
    if not np.isfinite(q) or q <= 1 or h != 3:
        raise ValueError("Q > 1 and H = 3 required")
    y = np.asarray(x, dtype=float).copy()
    if y.ndim != 2 or len(y)==0 or not np.isfinite(y).all() or not np.isfinite(fs) or fs<=0:
        raise ValueError("Invalid signal or sampling rate")
    motor_hz = np.asarray(motor_rad_s, dtype=float)/(2*np.pi)
    assert motor_hz.shape == (len(y), 4)
    assert np.isfinite(motor_hz).all() and np.all(np.asarray(q) > 1)
    # Mỗi motor và mỗi hài là một khâu IIR nối tiếp.
    for m in range(4):
        for k in range(1, h + 1):
            f0 = k * motor_hz[:, m]
            valid = (f0 > 0) & (f0 < fs/2)
            safe = np.where(valid, f0, fs/4)
            qm = q
            gain = 1/(1+np.tan(np.pi*safe/(qm*fs)))
            b1 = -2*gain*np.cos(2*np.pi*safe/fs)
            a2 = 2*gain-1
            out = np.empty_like(y)
            x1 = x2 = y[0].copy()
            y1 = y2 = y[0].copy()
            for i, xi in enumerate(y):
                if valid[i]:
                    yi = gain[i]*(xi+x2)+b1[i]*(x1-y1)-a2[i]*y2
                else:
                    yi = xi.copy()  # bỏ qua tần số ngoài Nyquist
                    x1 = x2 = y1 = y2 = xi.copy()
                out[i] = yi
                x2, x1 = x1, xi
                y2, y1 = y1, yi
            y = out
    assert np.isfinite(y).all(), 'Dynamic notch numerical failure'
    return y

def degrade(motor,fs):
    d=int(round(.002*fs)); idx=np.maximum(np.arange(len(motor))-d,0)
    return motor[idx]*(1+.01*np.random.default_rng(0).standard_normal(motor.shape))


def filter_input(path, q, h, method="B3"):
    with np.load(path,allow_pickle=False) as z:
        fs=float(json.loads(str(z['meta']))['fs'])
        t=z['t']; x=np.column_stack([z['gyro_meas'],z['acc_meas']])
        motor=z['motor_speed']
    if x.shape!=(len(t),6) or motor.shape!=(len(t),4) or len(t)<2:
        raise ValueError("Invalid input shapes")
    if not np.isfinite(x).all() or not np.isfinite(motor).all() or not np.isfinite(t).all() or not np.isfinite(fs) or fs<=0 or not np.allclose(np.diff(t),1/fs):
        raise ValueError("Invalid input samples")
    if method=="B0": return x.copy()
    if method=="B1": return np.column_stack([lowpass_causal(x[:,:3],100,fs),lowpass_causal(x[:,3:],50,fs)])
    if method=="B3_degraded": motor=degrade(motor,fs)
    elif method!="B3": raise ValueError(method)
    return dynamic_notch(x,motor,fs,q,h)

def save_submission(path, input_path, q, h, method="B3", team="1B"):
    y=filter_input(input_path,q,h,method)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(path,gyro_filt=y[:,:3],acc_filt=y[:,3:],meta=json.dumps(dict(
        team=team,method_name=("RPM Dynamic Harmonic Notch" if method=="B3" else "RPM Dynamic Harmonic Notch (degraded RPM)" if method=="B3_degraded" else method),uses_rpm=method.startswith("B3"),interface_version="0.2.4",q=q,h=h)))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--config",type=Path,required=True,help="Frozen selected_config.json produced by tuning")
    p.add_argument("--method",choices=["B0","B1","B3","B3_degraded"],default="B3")
    a=p.parse_args()
    cfg=json.loads(a.config.read_text())
    inputs=sorted(a.data.glob("*_input.npz"))
    if not inputs: raise ValueError("No input files")
    for f in inputs:
        save_submission(a.out/(f.name.removesuffix("_input.npz")+".npz"),f,cfg["q"],cfg["h"],a.method)
if __name__=="__main__":
    main()
