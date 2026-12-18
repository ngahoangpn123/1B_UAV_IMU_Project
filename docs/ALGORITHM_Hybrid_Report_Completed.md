# Team 1B — Algorithm Development and Evaluation
**UAV IMU Vibration Suppression | Digital Signal Processing | 18 December 2026**

**Selected design:** Hybrid RPM-guided dynamic harmonic notch + causal second-order Butterworth low-pass. Fixed parameters: Q = 30, H = 3, fc = 110 Hz (gyro and accelerometer). Candidate configuration selected after exploratory access to exchanged cases; fixed-configuration COMMON and controlled self-generated robustness checks have now been completed. This document combines the development history, algorithm definition, and measured results.

## 1. Problem and shared evaluation
The objective is to attenuate motor-related vibration in the measured six-axis IMU while preserving true motion and limiting delay. The work is software simulation only.

Input NPZ: t (N,), gyro_meas (N,3) in rad/s, acc_meas (N,3) in m/s² (specific force), motor_speed (N,4) in rad/s, and JSON meta containing fs. The sampling frequency is read from metadata. Output NPZ: gyro_filt and acc_filt (N,3), JSON meta with team, method_name, interface_version="0.2.4", uses_rpm=true. Ground truth is used only by the evaluator.

B0 is the unfiltered measurement. B1 is the fixed causal second-order Butterworth low-pass at 100 Hz (gyro), 50 Hz (acc). Neither baseline is tuned.

| Metric | Definition | Preferred |
|---|---|---|
| M0 | Mean error per axis after trimming | Near zero |
| M1 | RMS of mean-removed error after zero-phase LP80 (scoring only) and trimming | Smaller |
| M2 | Delay fitted against low-passed truth, over 0–20 ms; n/a for insufficient motion | Smaller |
| M3 | 10 log10(filtered/measured power), 100 Hz to min(1000 Hz, 0.9 fs/2) | More negative |

Trim first and last 0.5 s for scoring. Official ranking uses the four COMMON gyro cases: each must satisfy M3 <= B1 and M2 <= 3 ms where defined; eligible methods are ranked by mean gyro M1. Accelerometer and advanced team data are reported, not ranked. Degraded RPM is also reported, not ranked. It uses a delay d = round(0.002 fs) and Gaussian multiplicative noise (1 + 0.01 w), seed 0, applied to supplied telemetry, with first d samples held at the initial value.

Sources: shared-baseline (Interface 0.2.4, dated 16 Dec 2026), COMMON commit c47059396fa5ee0e4bf9a5efe253c481f34eb195, scorer commit 594a81c991d2c98b3048a2bc98f2747d5c3a8308.

## 2. Development history

### Stage 1 — Initial screening
The team explored unfiltered input, low-pass, fixed notch, RPM-guided dynamic notch and other spectral/adaptive variants. The rotor-synchronous notch was selected for further analysis because its centre frequency follows motor speed instead of staying fixed and because the early trials indicated low delay and motion error. This stage is exploratory, not a formal ranking of all eight candidates. As an example, the saved Custom5 benchmark notebook records five manoeuvres plus an aggregate row; its legacy summary should not be reused as a six-independent-case ranking. The subsequent tables use verified individual cases.

### Stage 2 — Parameter study
For each of four motors the fundamental is calculated from motor speed, and harmonics 1–3 are followed. With H = 3, Q = 10, 20, and 30 were compared on the same four original COMMON cases (line, circle, demo, hover) using the pinned official scorer. These values were recovered from the executed Team1B_RPM_COMMON_Q10_Q20_Q30 (1).ipynb and the exported comparison_summary_displayed.csv.

| Method | Mean gyro M1 (deg/s) | Max defined gyro M2 (ms) | Mean gyro M3 (dB) | Gate |
|---|---:|---:|---:|---:|
| B0 | 0.086289 | 0.000000 | 0.000000 | 0/4 |
| B1 | 0.194080 | 2.254656 | -9.220374 | 4/4 |
| B3 Q10 | 0.102058 | 0.838131 | -32.882725 | 4/4 |
| B3 Q20 | 0.080143 | 0.430104 | -29.487480 | 4/4 |
| B3 Q30 | 0.074303 | 0.294279 | -27.519515 | 4/4 |

Q30 had the lowest M1 and delay among these three eligible Q settings; Q10 attenuated more vibration. Q30 is a provisional engineering choice from this exploration, not a demonstrated global optimum or a selection on a predeclared Team 1B tune split. A separate earlier Q/H study also found H=1 insufficient under its gate and found that H=2 or H=3 could pass; H=3 retains coverage of the first three specified motor harmonics.

### Stage 3 — Cross-test of RPM notch alone
The unmodified core.py with Q30/H3 was run on all 20 exchanged cases with the pinned scorer: Ringdown (4), Team-01 resonance drift (8), and Team-01 RPM telemetry (8). Both Normal and Degraded were evaluated, with B0/B1 references. All outputs were finite and scored without errors.

| Challenge | Normal mean M1 | Normal max M2 | Normal mean M3 | Normal pass | Degraded pass |
|---|---:|---:|---:|---:|---:|
| Ringdown | 0.1480 | 0.2750 | -21.59 | 4/4 | 4/4 |
| Resonance drift | 1.1584 | 0.5230 | -11.21 | 0/8 | 0/8 |
| RPM telemetry | 1.2376 | 0.5126 | -7.10 | 0/8 | 0/8 |

Loss of M3 eligibility, not excessive gyro delay, explains all 16 failures. Resonance drift introduces vibration at frequencies unrelated to RPM. RPM telemetry combines 10 ms lag, 100 Hz updates, 1% noise and dropouts. Individual contributions were not isolated. The method remains effective against rotor-synchronous vibration, but is not sufficiently robust to these cases alone.

### Stage 4 — Hybrid improvement and cutoff study
The original Q30/H3 output was passed through a causal second-order Butterworth low-pass. Five common cutoffs were tested on both sensors without changing notch parameters. This is explicitly a **post-cross-test development experiment** on the same 20 already-seen cases, not an independent test of the revised method. The original failed results must remain in the report.

| Method | Mean gyro M1 | Max defined gyro M2 | Mean gyro M3 | Normal pass | Degraded pass |
|---|---:|---:|---:|---:|---:|
| B1 | 1.3560 | 2.5300 | -14.42 | 20/20 | — |
| RPM Q30 | 0.9880 | 0.5230 | -11.64 | 4/20 | 4/20 |
| + LPF 150 Hz | 1.2853 | 1.9959 | -17.75 | 11/20 | 11/20 |
| + LPF 120 Hz | 1.3814 | 2.3772 | -20.28 | 18/20 | 18/20 |
| + LPF 110 Hz | 1.4251 | 2.5487 | -21.40 | 20/20 | 20/20 |
| + LPF 105 Hz | 1.4501 | 2.6468 | -22.03 | 20/20 | 20/20 |
| + LPF 100 Hz | 1.4777 | 2.7557 | -22.72 | 20/20 | 20/20 |

110 Hz is the highest tested cutoff achieving a full pass under both telemetry conditions, and has the lowest mean M1 and maximum delay among those full-pass Hybrid variants. Relative to B1, it achieves 6.98 dB greater mean attenuation at the cost of about 5.1% higher mean M1. Relative to the notch alone, it adds delay and motion error but improves residual vibration and robustness.

| Challenge | Hybrid Normal M1 | Max M2 (ms) | Mean M3 (dB) | Normal / Degraded pass |
|---|---:|---:|---:|---:|
| Ringdown | 0.2442 | 2.3011 | -26.80 | 4/4; 4/4 |
| Resonance drift | 1.6870 | 2.5487 | -21.97 | 8/8; 8/8 |
| RPM telemetry | 1.7536 | 2.5383 | -18.14 | 8/8; 8/8 |

### Stage 5 — Test on Team 1B advanced dataset
The chosen configuration was kept unchanged and evaluated on the supplied advanced_dataset_cross_test.zip (5 input/truth pairs, 244,005 samples, 122 s, fs = 2000 Hz). The pairs satisfy measurement = truth + vibration + noise within 7.11e-15 maximum absolute numerical discrepancy. This was a fixed-configuration check on the supplied data; it is not a certified blind test. Normal gyro results:

| Case | M1 (deg/s) | M2 (ms) | M3 (dB) | Gate |
|---|---:|---:|---:|---:|
| None hover | 0.06584 | n/a | -46.48 | PASS |
| Easy hover | 0.12079 | n/a | -41.02 | PASS |
| Medium straight + roll | 1.01081 | 2.30457 | -21.20 | PASS |
| Hard aggressive mix | 1.66693 | 2.35658 | -18.48 | PASS |
| Motor mismatch | 0.06847 | 2.22365 | -44.33 | PASS |

| Method | Mean gyro M1 | Max gyro M2 | Mean gyro M3 | Pass |
|---|---:|---:|---:|---:|
| B1 | 0.54176 | 2.23518 | -9.19882 | 5/5 |
| RPM Q30 | 0.32966 | 0.33030 | -23.71219 | 5/5 |
| Hybrid Normal | 0.58657 | 2.35658 | -34.30299 | 5/5 |
| Hybrid Degraded | 0.60024 | 2.36098 | -29.58401 | 5/5 |

Accelerometer results are reported separately. On Team 1B, the maximum defined accel delay of Hybrid is 6.460 ms (Normal) and 6.989 ms (Degraded); these do not determine the gyro gate. Five advanced inputs lack case/group metadata and should be explicitly labelled before invoking the aggregate scorer, which otherwise treats missing case as COMMON. The archive contains data, not the final generator implementation. No claim of source-code verification or physical validation is made.

Across all 25 advanced cases, Hybrid achieved 25/25 for Normal and 25/25 for Degraded; the maximum gyro delay was 2.5514 ms. This is a combined development/check result, not the official COMMON ranking.

### Stage 6 — Controlled self-generated robustness experiment (post-selection confirmation)
An additional independent synthetic reference trajectory was generated using the Team 1B generator source archive, seed 81234, fs=2000 Hz, duration 22.5 s (45,001 samples). Segments: hover, goto, circle, yaw spin, random, hover. All eight stress conditions use identical motion, base vibration and sensor noise; only declared injected perturbations differ. This controlled experiment was executed after the Hybrid configuration was selected. It confirms mechanisms, not an earlier source of the cutoff choice.

- RPM delay: 5, 15, or 30 ms, with unchanged IMU vibration and first-sample padding.
- Dropout: RPM set to zero for 0.4 s at 4, 8, and 12 s.
- Resonance drift: sinusoidal varying instantaneous frequency 135–215 Hz, period 6.5 s; phase obtained by integrating frequency; added gyro RMS 0.20 rad/s, accel RMS 2.0 m/s².
- Broadband: synthetic Gaussian noise band-limited to 105–450 Hz, gyro RMS 0.15 rad/s, accel RMS 1.5 m/s², deterministic seeds.
- Combined: 15 ms delay, the three dropouts, and the drifting resonance.

All reference signals were regenerated from the group's source; no exchanged dataset arrays were used in these eight cases. Vibration injections were added to truth vibration before constructing the measured IMU. Both Normal and Degraded use the same fixed Q30/H3/110 Hz configuration.

| Condition | B3 M3 (dB) | B3 gate | Hybrid M3 (dB) | Hybrid M2 (ms) | Hybrid gate |
|---|---:|---|---:|---:|---|
| Reference | -17.08 | PASS | -24.78 | 2.319 | PASS |
| Delay 5 ms | -16.31 | PASS | -24.04 | 2.319 | PASS |
| Delay 15 ms | -14.10 | PASS | -21.99 | 2.319 | PASS |
| Delay 30 ms | -12.18 | PASS | -20.24 | 2.319 | PASS |
| Dropout | -11.06 | PASS | -18.84 | 2.309 | PASS |
| Resonance drift | -3.15 | FAIL | -11.91 | 2.317 | PASS |
| Broadband | -4.73 | FAIL | -15.49 | 2.302 | PASS |
| Combined | -2.74 | FAIL | -11.37 | 2.305 | PASS |

| Method | Mean M1 (deg/s) | Max M2 (ms) | Mean M3 (dB) | Gate |
|---|---:|---:|---:|---:|
| B1 | 0.617211 | 2.230939 | -9.658833 | 8/8 |
| B3 | 0.138715 | 0.283268 | -10.169557 | 5/8 |
| B3 Degraded | 0.150561 | 0.280860 | -9.882042 | 5/8 |
| Hybrid | 0.635786 | 2.318874 | -18.583319 | 8/8 |
| Hybrid Degraded | 0.637941 | 2.314926 | -18.329892 | 8/8 |

The isolated delay test weakens notch attenuation as lag increases but does not fail on this trajectory even at 30 ms. Dropout alone also passes, with reduced attenuation. Failure is reproduced for independent resonance drift, broadband and the combined perturbation. Do not claim delay alone caused failure in this experiment. The Hybrid preserves eligibility across all eight at the cost of increased M1 and delay.

## 3. Selected filter design
Flow: measured six-axis IMU → cascaded dynamic notch (4 motors × 3 harmonics) → causal second-order Butterworth LPF at 110 Hz → filtered six-axis IMU. Motor speed feeds the notch coefficient updates. No truth or future samples are used.

For motor m and harmonic k, f0[n] = k ω_m[n]/(2π), k = 1,2,3. For valid 0 < f0 < fs/2:

- θ = 2π f0/fs
- g = 1/(1 + tan(π f0/(Q fs)))
- b0 = b2 = g; b1 = a1 = −2g cos(θ); a2 = 2g − 1; a0 = 1.
- y[n] = g[n](x[n]+x[n−2]) + b1[n](x[n−1]−y[n−1]) − a2[n]y[n−2].

Each section and each axis keeps independent histories, initialized to its first sample. Invalid centres bypass that section and reset history. Coefficients follow supplied motor speed at each sample. Frozen-coefficient stability does not prove arbitrary time-varying stability; finite outputs were tested.

The LPF is designed using scipy.signal.butter(2, 110, fs=fs, output="sos") and applied with sosfilt, with sosfilt_zi(sos) multiplied by each axis' first sample. It is causal, not filtfilt. Both gyro and accelerometer use the same 110 Hz cutoff in this tested configuration. The input-only filter does not access truth. The additional low-pass attenuates residual high-frequency energy that may not coincide with harmonic notches.

## 4. Conclusion and final validation
The chosen Hybrid configuration prioritizes robustness and vibration attenuation while retaining gyro delay below the 3 ms gate on all observed advanced cases. It does not outperform B1 or the RPM notch alone on every metric. Low-frequency bias and drift are not targeted; broadband noise overlapping true motion remains difficult. No hardware performance or stability guarantee is inferred.

**Completed COMMON validation:** the 4 datasets were regenerated using the Team 1B source archive's COMMON configurations (local common.yaml SHA-256 2da610561b7aa74096e1783dc14dabcdce5f172a74b6b9a7a62e6ef94572ff32). Direct retrieval of the pinned upstream repository was unavailable. To validate equivalence, all 24 matching B0/B1/B3 gyro/acc rows were compared against the executed, pinned COMMON notebook: M0, M0_x/y/z, M1, M2 and M3 agreed within 5e-7 (the precision of the six-decimal archived scores), including identical missing M2 values. This verifies reproduction at reported metric precision, not byte identity with upstream source.

| COMMON case | Hybrid gyro M0 | M1 | M2 (ms) | M3 (dB) | Gate |
|---|---:|---:|---:|---:|---|
| line | -0.000203 | 0.117298 | 2.291202 | -33.909796 | PASS |
| circle | -0.002082 | 0.083499 | 2.320210 | -43.283869 | PASS |
| demo | 0.000120 | 0.518459 | 2.309637 | -25.263314 | PASS |
| hover | -0.001073 | 0.066969 | n/a | -48.761225 | PASS |

| Method | Mean gyro M1 | Max gyro M2 (ms) | Mean gyro M3 (dB) | Gate |
|---|---:|---:|---:|---:|
| B0 | 0.086289 | 0 | 0 | 0/4 |
| B1 | 0.194080 | 2.254656 | -9.220374 | 4/4 |
| B3 | 0.074303 | 0.294279 | -27.519515 | 4/4 |
| B3 Degraded | 0.096516 | 0.275484 | -24.380742 | 4/4 |
| Hybrid Normal | 0.196556 | 2.320210 | -37.804551 | 4/4 |
| Hybrid Degraded | 0.212013 | 2.308614 | -32.970952 | 4/4 |

The Hybrid is eligible for the gyro ranking on the reproduced four COMMON cases. It has slightly higher mean M1 than B1 (about 1.3%) and substantially higher mean M1 than B3. Therefore it should not be presented as the better COMMON-ranked method; it is selected to prioritize robustness and vibration attenuation over motion error. Maximum Hybrid acc delay on COMMON is 3.247 ms Normal and 3.500 ms Degraded, reported separately from the gyro gate.

If the final version had already been formally locked before cross-testing, present Hybrid as proposed improvement, not a replacement of the frozen entry. If a revised final commit is permitted, disclose the post-cross-test selection procedure and validate separately on new data. Retain both the original and improved results.

## Appendix — Reproduce the COMMON Hybrid run in the original Colab notebook
Open Team1B_RPM_COMMON_Q10_Q20_Q30 (1).ipynb. Run the setup, algorithm, generation and Q-comparison cells (through cell 8, zero-based). If the previous runtime is still alive, those results can be reused. Append the single cell below; it does not alter the old results or choose a new parameter. The cell reproduces the fixed cascade using the notebook’s pinned upstream generator; the above COMMON results were independently executed in Python from the local source archive, not via this exact Colab cell.

```python
from src.algorithm.rpm_b3.core import filter_input, lowpass_causal
from pathlib import Path
import json
import numpy as np
import pandas as pd

hybrid_frames = []
for label, mode in [('Hybrid_110', 'B3'),
                    ('Hybrid_110_degraded', 'B3_degraded')]:
    sub = work / 'submissions' / label
    sub.mkdir(parents=True, exist_ok=True)
    for name in common_names:
        inp = common_data / (name + '_input.npz')
        with np.load(inp, allow_pickle=False) as z:
            fs = float(json.loads(str(z['meta']))['fs'])
        y = lowpass_causal(filter_input(inp, 30, 3, mode), 110, fs)
        np.savez_compressed(
            sub / (name + '.npz'),
            gyro_filt=y[:, :3], acc_filt=y[:, 3:],
            meta=json.dumps(dict(team='1B', method_name=label,
                uses_rpm=True, interface_version='0.2.4',
                q=30, h=3, lpf_hz=110, lpf_order=2)))
    dest = work / 'scores' / (label + '.csv')
    dest.parent.mkdir(parents=True, exist_ok=True)
    run([sys.executable, '-m', 'src.evaluator.score',
         '--submission', sub, '--data', common_data, '--out', dest], scorer)
    r = pd.read_csv(dest)
    r = r[r.dataset.isin(common_names)].copy()
    assert len(r) == 8 and not r.duplicated(['dataset','sensor']).any()
    assert r.error.fillna('').eq('').all()
    r.insert(0, 'variant', label)
    r['Q'], r['H'] = 30, 3
    hybrid_frames.append(r)

hybrid_common = pd.concat(hybrid_frames, ignore_index=True)
all_common = pd.concat([result, hybrid_common], ignore_index=True)
gyro = all_common[all_common.sensor == 'gyro'].copy()
print(gyro[['variant','dataset','M0','M1','M2_ms','M3_db','eligible']])
display(gyro.groupby('variant').agg(
    M1_mean=('M1','mean'), M2_max_ms=('M2_ms','max'),
    M3_mean_db=('M3_db','mean'), passed=('eligible',lambda s:(s=='yes').sum())))
all_common.to_csv(work / 'common_hybrid_all_scores.csv', index=False)
```

## Evidence files
- [Executed original Q comparison notebook](../notebooks/Team1B_RPM_COMMON_Q10_Q20_Q30.ipynb) and [comparison summary](../artifacts/rpm_b3/common_q_comparison/comparison_summary_displayed.csv): original Q study.
- [Original exchanged-data experiment](../artifacts/rpm_b3/exploratory/Cross_Test_All_Metrics_Q30_H3.csv): 160 rows.
- [Exploratory cutoff study, all metrics](../artifacts/rpm_b3/exploratory/Cross_Test_Hybrid_LPF_All_Metrics.csv) and [summary](../artifacts/rpm_b3/exploratory/Cross_Test_Hybrid_LPF_Summary.csv): 560 rows including baselines, original RPM, Normal/Degraded and five LPF variants. These are exploratory results on already-seen exchanged data.
- [Team 1B advanced data metrics](../artifacts/rpm_b3/exploratory/Team1B_Hybrid_Test_Metrics.csv): 60 rows, all six variants/sensors across five Team 1B cases.
- [Team 1B advanced data integrity](../artifacts/rpm_b3/exploratory/Team1B_DataGen_Validation.csv): integrity report for five supplied pairs.
- [COMMON validation](../artifacts/Team1B_Common_Hybrid_Validation.csv): 48 rows (four cases, six variants, two sensors).
- [Controlled self-stress validation](../artifacts/Team1B_Self_Stress_Validation.csv): 96 rows (eight cases, six variants, two sensors).
- [Reproduction instructions](../experiment/README.md): controlled generator and evaluation scripts.

For the website/poster, also include shared required time plot, PSD plot with 0–80 Hz and M3 band marked, M2-vs-M3 gate figure, and per-sensor metrics. Keep old and improved versions separate.
