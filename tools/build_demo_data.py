from pathlib import Path
import json, csv, math, zipfile
import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi, welch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'assets' / 'data'
NPZ = DATA / 'npz'
NPZ.mkdir(parents=True, exist_ok=True)
FS = 2000.0
DURATION = 7.5
N = int(FS * DURATION)
T = np.arange(N, dtype=np.float64) / FS
STRIDE = 25

scenarios = [
    {'id':'1b_line_shake','group':'tune','seed':101,'motion':'Tịnh tiến thẳng mượt kết hợp dao động ngang 1 Hz'},
    {'id':'1b_line_yaw','group':'tune','seed':102,'motion':'Tịnh tiến thẳng, leo cao và quay yaw'},
    {'id':'1b_circle_climb','group':'tune','seed':103,'motion':'Bay xoắn ốc leo cao (helical flight)'},
    {'id':'1b_figure8','group':'test','seed':201,'motion':'Bay quỹ đạo số 8 có thay đổi độ cao'},
    {'id':'1b_complex','group':'test','seed':202,'motion':'Kết hợp tịnh tiến, yaw, vòng tròn, quay về và số 8'},
]
profiles = [
    {'id':'nominal','amplitude_gain':1.0,'motor_gain':[1,1,1,1],'harmonic_gain':[1,1,1]},
    {'id':'strong','amplitude_gain':1.6,'motor_gain':[1,1,1,1],'harmonic_gain':[1,1,1]},
    {'id':'uneven_harmonics','amplitude_gain':1.2,'motor_gain':[0.7,1,1.4,0.9],'harmonic_gain':[1,1.6,2.0]},
]

# Reference trajectories are deliberately simple, synthetic previews. Every route holds position for >= 2 s.
def trajectory(sid):
    u = np.maximum(T - 2.0, 0.0)
    dur = DURATION - 2.0
    q = np.clip(u / dur, 0, 1)
    active = (T >= 2.0).astype(float)
    if sid == '1b_line_shake':
        x = 1.8*q
        y = 0.20*np.sin(2*np.pi*1.0*u)*active
        z = 0.25 + 0.10*q
        yaw = 0.04*np.sin(2*np.pi*0.25*u)*active
    elif sid == '1b_line_yaw':
        x = 1.6*q; y = 0.15*q
        z = 0.25 + 0.85*q
        yaw = 0.75*q
    elif sid == '1b_circle_climb':
        th = 2*np.pi*0.75*q
        x = 0.9*np.cos(th)*active
        y = 0.9*np.sin(th)*active
        z = 0.25 + 0.9*q
        yaw = th*0.5
    elif sid == '1b_figure8':
        th = 2*np.pi*0.85*q
        x = 1.3*np.sin(th)*active
        y = 0.75*np.sin(2*th)*active
        z = 0.25 + 0.45*q + 0.08*np.sin(th)
        yaw = 0.25*np.sin(th)
    else:
        th = 2*np.pi*0.60*q
        x = (0.8*np.sin(th) + 0.35*np.sin(2*th))*active
        y = (0.7*np.sin(2*th) - 0.2*np.sin(th))*active
        z = 0.25 + 0.5*q + 0.12*np.sin(1.5*th)
        yaw = 0.45*np.sin(th) + 0.25*q
    # A smooth takeoff/landing envelope after the mandatory hover segment.
    return np.column_stack([x,y,z]), yaw

def derivative(x, dt, order=1):
    return np.gradient(x, dt, axis=0, edge_order=2) if order == 1 else np.gradient(np.gradient(x, dt, axis=0, edge_order=2), dt, axis=0, edge_order=2)

def sos_filter_initial(x, fc):
    sos = butter(2, fc, fs=FS, output='sos')
    out = np.empty_like(x)
    for ax in range(x.shape[1]):
        zi = sosfilt_zi(sos) * x[0, ax]
        out[:, ax], _ = sosfilt(sos, x[:, ax], zi=zi)
    return out

manifest = {
    'schema':'uav-imu-demo-manifest/1.0',
    'interface_version':'0.2.4',
    'generator_extension':'1B-advanced-motor-v1.0',
    'fs_hz':FS,
    'duration_s':DURATION,
    'hover_initial_s':2.0,
    'notice':'Synthetic illustrative data generated for website preview; not measurements from a real UAV.',
    'scenarios':scenarios,
    'profiles':profiles,
    'datasets':[]
}
checks=[]
preview={
    'schema':'uav-imu-demo-preview/1.0',
    'notice':'DEMO — synthetic signal samples for visualization only. Not validated generator output or a real UAV measurement.',
    'fs':FS,
    'datasets':{}
}

for si, sc in enumerate(scenarios):
    p_ref, yaw_ref = trajectory(sc['id'])
    # Slight tracking deviation is included to make p and p_ref distinguishable.
    active = (T >= 2.0).astype(float)
    p = p_ref.copy() + np.column_stack([
        0.012*np.sin(2*np.pi*0.7*T)*active,
        0.010*np.sin(2*np.pi*0.9*T + 0.4)*active,
        0.008*np.sin(2*np.pi*0.5*T + 0.8)*active
    ])
    dt = 1/FS
    vel = derivative(p_ref, dt)
    acc_linear = derivative(vel, dt)
    gyro_true = np.column_stack([
        0.018*np.sin(2*np.pi*0.35*T + si*0.1)*active,
        0.015*np.sin(2*np.pi*0.28*T + 0.3)*active,
        derivative(yaw_ref, dt)*active
    ])
    acc_true = np.column_stack([
        acc_linear[:,0], acc_linear[:,1], 9.81 + acc_linear[:,2]
    ])
    # Coarse segment IDs for visual grouping only.
    seg_id = np.where(T < 2.0, 0, np.minimum(3, 1 + ((T-2.0)/(DURATION-2.0)*3).astype(int))).astype(int)

    for pi, prof in enumerate(profiles):
        seed = int(sc['seed'] + 1000*pi)
        rng = np.random.default_rng(seed)
        amp = prof['amplitude_gain']
        motor_gain = np.array(prof['motor_gain'], dtype=float)
        harmonic_gain = np.array(prof['harmonic_gain'], dtype=float)
        motor_hz = np.zeros((N,4), dtype=np.float64)
        phase0 = np.array([0.0, 0.6, 1.2, 1.8])
        for m in range(4):
            motor_hz[:,m] = 150 + 9*np.sin(2*np.pi*(0.17+0.015*m)*T + phase0[m]) + 2.5*np.sin(2*np.pi*0.63*T+phase0[m]*0.3) + (m-1.5)*1.1
        motor_speed = 2*np.pi*motor_hz
        gyro_vib = np.zeros((N,3), dtype=np.float64)
        acc_vib = np.zeros((N,3), dtype=np.float64)
        for m in range(4):
            for k in (1,2,3):
                ph = 2*np.pi*k*np.cumsum(motor_hz[:,m])/FS + phase0[m] + k*0.37
                g_amp = 0.013 * amp * motor_gain[m] * harmonic_gain[k-1] / (k**0.45)
                a_amp = 0.075 * amp * motor_gain[m] * harmonic_gain[k-1] / (k**0.35)
                wave = np.sin(ph)
                gyro_vib += np.column_stack([wave, np.sin(ph+0.8), np.sin(ph+1.6)]) * g_amp
                acc_vib += np.column_stack([np.sin(ph+0.2), np.sin(ph+1.0), np.sin(ph+1.8)]) * a_amp
        gyro_noise = rng.normal(0, 0.0035, size=(N,3))
        acc_noise = rng.normal(0, 0.020, size=(N,3))
        gyro_meas = gyro_true + gyro_vib + gyro_noise
        acc_meas = acc_true + acc_vib + acc_noise
        meta = {
            'team':'',
            'method_name':'',
            'uses_rpm':True,
            'interface_version':'0.2.4',
            'fs':FS,
            'coordinate_frame':'FLU',
            'synthetic_demo':True,
            'scenario':sc['id'],
            'profile':prof['id'],
            'seed':seed
        }
        ident = f"{sc['id']}_{prof['id']}"
        in_name = f'{ident}_input.npz'
        tr_name = f'{ident}_truth.npz'
        np.savez_compressed(NPZ/in_name,
            t=T, gyro_meas=gyro_meas.astype(np.float32), acc_meas=acc_meas.astype(np.float32),
            motor_speed=motor_speed.astype(np.float32), meta=np.array(json.dumps(meta, ensure_ascii=False)))
        np.savez_compressed(NPZ/tr_name,
            gyro_true=gyro_true.astype(np.float32), acc_true=acc_true.astype(np.float32),
            gyro_vib=gyro_vib.astype(np.float32), acc_vib=acc_vib.astype(np.float32),
            gyro_noise=gyro_noise.astype(np.float32), acc_noise=acc_noise.astype(np.float32),
            p=p.astype(np.float32), p_ref=p_ref.astype(np.float32), yaw_ref=yaw_ref.astype(np.float32),
            seg_id=seg_id.astype(np.int16), meta=np.array(json.dumps({'synthetic_demo':True,'coordinate_frame':'FLU'})))

        gyro_b1 = sos_filter_initial(gyro_meas, 100)
        acc_b1 = sos_filter_initial(acc_meas, 50)
        # Basic preview validation checks the generated arrays; status remains DEMO rather than PASS.
        dt_err = float(np.max(np.abs(np.diff(T) - 1/FS)))
        finite = all(np.isfinite(a).all() for a in [T, gyro_meas, acc_meas, motor_speed, p, p_ref])
        add_err = float(max(np.max(np.abs(gyro_true+gyro_vib+gyro_noise-gyro_meas)), np.max(np.abs(acc_true+acc_vib+acc_noise-acc_meas))))
        row = {
            'dataset':ident, 'scenario':sc['id'], 'group':sc['group'], 'profile':prof['id'], 'seed':seed,
            'motor_hz_min':round(float(motor_hz.min()),6), 'motor_hz_max':round(float(motor_hz.max()),6),
            'gyro_vib_rms':round(float(np.sqrt(np.mean(gyro_vib**2))),8),
            'acc_vib_rms':round(float(np.sqrt(np.mean(acc_vib**2))),8),
            'finite_check':str(bool(finite)).lower(), 'dt_error_s':dt_err, 'additive_error':add_err,
            'status':'DEMO'
        }
        checks.append(row)
        manifest['datasets'].append({
            'id':ident, 'scenario':sc['id'], 'group':sc['group'], 'profile':prof['id'], 'seed':seed,
            'motion':sc['motion'], 'input_file':f'./assets/data/npz/{in_name}',
            'truth_file':f'./assets/data/npz/{tr_name}',
            'metadata_file':f'./assets/data/metadata/{ident}.json'
        })
        # Downsample only for interactive preview; NPZ files retain the original 2 kHz signals.
        ix = np.arange(0,N,STRIDE)
        # A short full-rate waveform window around the end of the initial hover.
        wix = np.arange(int(2.0*FS), int(3.0*FS), 2)  # 1 kHz preview, Nyquist 500 Hz
        # PSD is computed offline from the original 2 kHz signal, then compacted for the browser.
        psd_freq, psd_meas = welch(gyro_meas, fs=FS, nperseg=4096, axis=0)
        _, psd_b1 = welch(gyro_b1, fs=FS, nperseg=4096, axis=0)
        psd_ix = np.arange(0, len(psd_freq), 2)
        preview['datasets'][ident] = {
            'scenario':sc['id'],'group':sc['group'],'profile':prof['id'],'seed':seed,
            't':np.round(T[ix],5).tolist(),
            'p':np.round(p[ix],5).tolist(),'p_ref':np.round(p_ref[ix],5).tolist(),
            'seg_id':seg_id[ix].tolist(),'yaw_ref':np.round(yaw_ref[ix],5).tolist(),
            'gyro_true':np.round(gyro_true[ix],6).tolist(),'gyro_vib':np.round(gyro_vib[ix],6).tolist(),
            'gyro_noise':np.round(gyro_noise[ix],6).tolist(),'gyro_meas':np.round(gyro_meas[ix],6).tolist(),
            'gyro_b1':np.round(gyro_b1[ix],6).tolist(),
            'acc_true':np.round(acc_true[ix],5).tolist(),'acc_vib':np.round(acc_vib[ix],5).tolist(),
            'acc_noise':np.round(acc_noise[ix],5).tolist(),'acc_meas':np.round(acc_meas[ix],5).tolist(),
            'motor_speed':np.round(motor_speed[ix],4).tolist(),
            'wave_t':np.round(T[wix],6).tolist(),
            'wave_gyro_true':np.round(gyro_true[wix],6).tolist(), 'wave_gyro_vib':np.round(gyro_vib[wix],6).tolist(),
            'wave_gyro_noise':np.round(gyro_noise[wix],6).tolist(), 'wave_gyro_meas':np.round(gyro_meas[wix],6).tolist(),
            'wave_gyro_b1':np.round(gyro_b1[wix],6).tolist(),
            'wave_acc_true':np.round(acc_true[wix],5).tolist(), 'wave_acc_vib':np.round(acc_vib[wix],5).tolist(),
            'wave_acc_noise':np.round(acc_noise[wix],5).tolist(), 'wave_acc_meas':np.round(acc_meas[wix],5).tolist(),
            'gyro_psd_frequency':np.round(psd_freq[psd_ix],5).tolist(),
            'gyro_psd_meas':np.round(psd_meas[psd_ix,:],10).tolist(),
            'gyro_psd_b1':np.round(psd_b1[psd_ix,:],10).tolist(),
            'motor_hz_min':row['motor_hz_min'],'motor_hz_max':row['motor_hz_max'],
            'gyro_vib_rms':row['gyro_vib_rms'],'acc_vib_rms':row['acc_vib_rms'],
            'fs':FS, 'synthetic_demo':True
        }

(DATA/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
(DATA/'demo_scenarios.json').write_text(json.dumps(preview, ensure_ascii=False, separators=(',',':')), encoding='utf-8')
with (DATA/'generator_checks.csv').open('w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(checks[0].keys()))
    w.writeheader(); w.writerows(checks)

# JS payloads allow the site to work when index.html is opened directly with file://.
(DATA/'manifest.js').write_text('window.UAV_MANIFEST = '+json.dumps(manifest, ensure_ascii=False, separators=(',',':'))+';\n', encoding='utf-8')
(DATA/'checks.js').write_text('window.UAV_CHECKS = '+json.dumps(checks, ensure_ascii=False, separators=(',',':'))+';\n', encoding='utf-8')
(DATA/'demo_data.js').write_text('window.UAV_DEMO = '+json.dumps(preview, ensure_ascii=False, separators=(',',':'))+';\n', encoding='utf-8')

# Actual reference data from the supplied shared baseline document; M2 hover is n/a under the 0.2.4 rule.
reference = {
  'interface_version':'0.2.4',
  'source_note':'Shared evaluation kit document identifies 0.2.3 at the header and proposes the M2/RPM rules for 0.2.4 in section 8. Website follows the requested 0.2.4 rule set.',
  'datasets':[
    {'dataset':'line','m1_b0':0.0844,'m1_b1':0.1163,'m2_b1_ms':2.22,'m3_b1_db':-9.44},
    {'dataset':'circle','m1_b0':0.0838,'m1_b1':0.0844,'m2_b1_ms':2.25,'m3_b1_db':-9.03},
    {'dataset':'demo','m1_b0':0.0844,'m1_b1':0.5047,'m2_b1_ms':2.22,'m3_b1_db':-9.66},
    {'dataset':'hover','m1_b0':0.0926,'m1_b1':0.0710,'m2_b1_ms':None,'m3_b1_db':-8.75}
  ],
  'b0_m3_db':0.0,
  'theoretical_b1_gyro_delay_at_2khz_ms':2.23
}
(DATA/'baseline_reference.json').write_text(json.dumps(reference, ensure_ascii=False, indent=2), encoding='utf-8')
(DATA/'baseline_reference.js').write_text('window.UAV_BASELINE = '+json.dumps(reference, ensure_ascii=False, separators=(',',':'))+';\n', encoding='utf-8')

# Individual metadata JSON files for download.
md = ROOT/'assets'/'data'/'metadata'; md.mkdir(parents=True, exist_ok=True)
for d in manifest['datasets']:
    meta = {'dataset':d['id'],'scenario':d['scenario'],'group':d['group'],'profile':d['profile'],'seed':d['seed'],
            'interface_version':'0.2.4','generator_extension':'1B-advanced-motor-v1.0','fs':FS,
            'coordinate_frame':'FLU','initial_hover_s':2.0,'synthetic_demo':True,
            'notice':'Synthetic illustrative data only; not a measurement from real UAV hardware.'}
    (md/f"{d['id']}.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')

print(f'Generated {len(manifest["datasets"])} synthetic datasets, {len(checks)} checks, {N} samples per dataset at {FS} Hz.')
