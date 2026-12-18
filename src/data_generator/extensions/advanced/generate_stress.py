"""Generate all eight Team 1B self-stress datasets in one run.

Place this file in experiment/ (or src/data_generator/) of the Team 1B repo.
From the repository root: python experiment/generate_stress.py
The existing common 6-DOF simulator and configs/common.yaml are required.
No pre-generated NPZ, YAML trajectory file, or manual directory creation needed.
Output: experiment/data/stress/ (eight input/truth pairs).
Optional: --out PATH to choose another destination; --repo PATH if the file
is outside the repository. Relative --out paths are relative to repo root.
These are internal development cases, not official cross-team test datasets.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
from scipy import signal

EXPECTED_COMMON_SHA256 = "2da610561b7aa74096e1783dc14dabcdce5f172a74b6b9a7a62e6ef94572ff32"

# Same trajectory and seed as the archived self-stress experiment.
TRAJECTORY = {
    "name": "team1b_robustness_reference",
    "seed": 81234,
    "start": [0, 0, 1.5],
    "segments": [
        {"type": "hover", "duration": 1.5},
        {"type": "goto", "to": [2.5, 1.0, 1.8], "duration": 2.5},
        {"type": "circle", "radius": 1.2, "period": 3.6, "turns": 2},
        {"type": "yaw_spin", "rate_dps": 180, "turns": 1},
        {"type": "random", "duration": 5, "amplitude": [1.0, 1.1, 0.25],
         "bandwidth_hz": 0.9, "max_speed": 4, "max_acc": 7},
        {"type": "hover", "duration": 1.5},
    ],
}

def find_repo(explicit=None):
    candidates = [Path(explicit).resolve()] if explicit else [
        *Path(__file__).resolve().parents, Path.cwd(), *Path.cwd().parents]
    for root in candidates:
        if (root / "src/data_generator/generate.py").is_file() and (root / "configs/common.yaml").is_file():
            return root
    raise SystemExit("Team 1B repository not found. Place this file in the repository or use --repo PATH.")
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

def normalized(x, target):
    return x * (target / np.sqrt(np.mean(x*x)))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", help="Path to Team 1B repository root")
    parser.add_argument("--out", help="Output directory (default: experiment/data/stress)")
    args = parser.parse_args()
    root = find_repo(args.repo)
    output = root / (args.out or "experiment/data/stress")
    output.mkdir(parents=True, exist_ok=True)
    common_path = root / "configs/common.yaml"
    if hashlib.sha256(common_path.read_bytes()).hexdigest() != EXPECTED_COMMON_SHA256:
        print("WARNING: common.yaml differs from the archived experiment; results may differ.", flush=True)
    sys.path.insert(0, str(root))
    from src.data_generator.generate import generate, validate_traj
    validate_traj(TRAJECTORY, "embedded stress trajectory")
    print("[1/2] Generating reference from Team 1B common simulator...", flush=True)
    a, b, meta = generate(TRAJECTORY, base_dir=root, verbose=True)
    # Match the original generator's metadata serialization.
    meta = json.loads(json.dumps(meta, default=float, ensure_ascii=False))
    print("[2/2] Generating eight stress cases...", flush=True)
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
        path=output/name
        np.savez_compressed(str(path)+'_input.npz',meta=json.dumps(m),**inp)
        np.savez_compressed(str(path)+'_truth.npz',meta=json.dumps(m),**truth)
        print(name,len(t),flush=True)
    print(f'Done: {2*len(CASES)} NPZ files in {output}', flush=True)

if __name__=='__main__':main()
