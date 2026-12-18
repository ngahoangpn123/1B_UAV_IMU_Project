"""Controlled self-generated stress suite; same motion/noise for every case."""
import json
from pathlib import Path
import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parent
# Predetermined test parameters; never retune the filter from these cases.
CASES = {
    "reference": {},
    "delay_5ms": {"delay_ms": 5},
    "delay_15ms": {"delay_ms": 15},
    "delay_30ms": {"delay_ms": 30},
    "dropout": {"dropout_intervals_s": [[4, 4.4], [8, 8.4], [12, 12.4]]},
    "resonance_drift": {"resonance_hz": [135, 215], "drift_period_s": 6.5,
                        "gyro_rms": .20, "acc_rms": 2.0},
    "broadband": {"broadband_hz": [105, 450], "gyro_rms": .15, "acc_rms": 1.5},
    "combined": {"delay_ms": 15, "dropout_intervals_s": [[4, 4.4], [8, 8.4], [12, 12.4]],
                 "resonance_hz": [135, 215], "drift_period_s": 6.5,
                 "gyro_rms": .20, "acc_rms": 2.0}
}

def load(p):
    with np.load(p, allow_pickle=False) as z:
        return {k:z[k] for k in z.files}

def normalized(x, target):
    return x * (target / np.sqrt(np.mean(x*x)))

def main():
    base=ROOT/'base'/'stress_reference'
    a=load(str(base)+'_input.npz')
    b=load(str(base)+'_truth.npz')
    meta=json.loads(str(a.pop('meta'))); b.pop('meta')
    t=a['t'];fs=meta['fs']
    for name,cfg in CASES.items():
        inp={k:v.copy() for k,v in a.items()}
        truth={k:v.copy() for k,v in b.items()}
        truth['motor_speed_true']=a['motor_speed'].copy()
        if 'delay_ms' in cfg:
            d=int(round(cfg['delay_ms']*fs/1000))
            inp['motor_speed']=inp['motor_speed'][np.maximum(np.arange(len(t))-d,0)]
        for lo,hi in cfg.get('dropout_intervals_s',[]):
            inp['motor_speed'][(t>=lo)&(t<hi)]=0
        for sensor in ['gyro','acc']:
            added=np.zeros_like(truth[sensor+'_vib'])
            if 'resonance_hz' in cfg:
                lo,hi=cfg['resonance_hz']
                freq=(lo+hi)/2+(hi-lo)/2*np.sin(2*np.pi*t/cfg['drift_period_s'])
                phase=2*np.pi*np.cumsum(freq)/fs
                added=normalized(np.sin(phase[:,None]+np.array([0,.8,1.9])),
                                 cfg[sensor+'_rms'])
            elif 'broadband_hz' in cfg:
                rng=np.random.default_rng(11001 if sensor=='gyro' else 11002)
                sos=signal.butter(4,cfg['broadband_hz'],fs=fs,btype='bandpass',output='sos')
                added=normalized(signal.sosfilt(sos,rng.standard_normal(added.shape),axis=0),
                                 cfg[sensor+'_rms'])
            truth[sensor+'_vib']+=added
            inp[sensor+'_meas']=truth[sensor+'_true']+truth[sensor+'_vib']+truth[sensor+'_noise']
            assert np.allclose(inp[sensor+'_meas'],truth[sensor+'_true']+truth[sensor+'_vib']+truth[sensor+'_noise'])
        m=dict(meta,case='self_stress',group='development',name=name,
               stress_parameters=cfg,description="Controlled synthetic perturbation of independently regenerated Team 1B reference")
        path=ROOT/'data'/'stress'/name
        np.savez_compressed(str(path)+'_input.npz',meta=json.dumps(m),**inp)
        np.savez_compressed(str(path)+'_truth.npz',meta=json.dumps(m),**truth)
        print(name,len(t),flush=True)

if __name__=='__main__':main()
