# UAV–IMU Vibration Suppression Project

**Real-time causal filtering of motor vibration from UAV IMU signals using RPM-guided dynamic notch filters.**

---

## 🎯 Project Overview

This project develops and evaluates **causal, real-time algorithms** that remove motor-induced vibration from gyroscope and accelerometer signals on a quadrotor UAV, while preserving low-frequency vehicle motion with minimal delay.

### Key Components

| Component | Description |
|-----------|-------------|
| **Data Generator** | 6-DOF rigid-body flight simulator (RK4, 2000 Hz) with cascaded controller. Produces synthetic IMU data with motor vibration harmonics and sensor white noise. |
| **Algorithm Suite** | RPM-guided dynamic harmonic notch filters (B3, Hybrid) + baselines (B0, B1). All strictly causal — no look-ahead. |
| **Evaluator** | Computes metrics M0 (bias), M1 (RMS error), M2 (delay), M3 (vibration attenuation) per competition interface 0.2.4. |
| **Web Viewer** | Local HTTP server with Plotly.js charts for interactive dataset exploration (no internet required). |

---

## 🚀 Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Generate baseline dataset (straight flight, 10 m out and back)
python -m src.data_generator.generate --config configs/traj/line.yaml

# 3. Run Hybrid algorithm (B3 notch + 110 Hz LPF) with frozen config
python -m src.algorithm.rpm_b3.hybrid \
  --data data/baseline \
  --out submissions/1B-hybrid \
  --config configs/algorithm/hybrid_rpm.json

# 4. Run official evaluation (requires evaluator from Team-01)
python -m unittest discover -s tests -p test_rpm_hybrid.py

# 5. Explore data in browser
python -m src.viewer.server
# Open http://localhost:8050
```

---

## 📊 Data Generation

### Pipeline
```
Trajectory YAML → trajectory.py (C2 path + feasibility) → controller.py (cascaded PID)
  → dynamics.py (6-DOF RK4) → imu.py (vibration + noise) → *_input.npz / *_truth.npz
```

### Trajectory File Format (`configs/traj/*.yaml`)

A trajectory file contains **only 5 keys** — vehicle/noise/sampling params are fixed in `configs/common.yaml`:

```yaml
name: my_trajectory          # output: data/baseline/my_trajectory_input.npz
seed: 100                    # noise seed; new seed = new noise, same trajectory
start: [0, 0, 1.0]           # initial position [x, y, z] metres (z = altitude)
start_yaw_deg: 0             # (optional) initial heading [deg], default 0 = +x

segments:                    # executed in order; each starts where previous ended
  - {type: hover, duration: 2.0}
  - {type: goto,  to: [5, 0, 1.0], duration: 4.0}
  - {type: circle, radius: 2.0, period: 5.0, turns: 1}
  - {type: hover, duration: 2.0}
```

**Rules:**
- Every segment starts/ends **at rest** (zero velocity & acceleration) → C2 continuity
- World frame: **z up** (altitude), angles in **degrees**
- Start with ≥ 1 s `hover` — algorithms may use for calibration
- Feasibility check: tilt ≤ 60°, thrust ≤ 85% of max

### 8 Segment Types

| Type | Required Params | Description |
|------|-----------------|-------------|
| `hover` | `duration` | Hold position |
| `goto` | `to` (xyz), `duration` | Straight line (quintic profile) |
| `waypoints` | `points` | Smooth path through points, stop at last |
| `circle` | `radius`, `period` | Horizontal circle, accel/decel ramp |
| `figure8` | `size`, `period` | Figure-eight, optional altitude oscillation |
| `yaw_spin` | `rate_dps` | Rotate in place |
| `random` | `duration` | Band-limited random motion, returns to start |
| `from_csv` | `file` | Path from CSV (t,x,y,z,yaw_deg) |

### Generation Commands

```bash
# Basic: generate from YAML (outputs to data/baseline/<name>_input.npz + _truth.npz)
python -m src.data_generator.generate --config configs/traj/line.yaml

# Override seed (same trajectory, different noise)
python -m src.data_generator.generate --config configs/traj/line.yaml --seed 5

# Custom output prefix
python -m src.data_generator.generate --config configs/traj/circle.yaml --out data/baseline/circle_s10

# Plot diagnostic figures (6 plots: trajectory, motors, IMU, vibration, PSD, spectrogram)
python -m src.data_generator.plot_signals --data data/baseline/line
# Outputs to artifacts/figures/line/fig1..fig6.png
```

### Example Trajectories (in `configs/traj/`)

| File | Description |
|------|-------------|
| `line.yaml` | 10 m straight out and back |
| `circle.yaml` | Horizontal circle, 2 m radius, 3 turns |
| `hover.yaml` | Extended hover (calibration) |
| `figure8.yaml` | Figure-eight with altitude variation |
| `csv_path.yaml` | Path from CSV file |
| `demo.yaml` | Combined: hover → goto → circle → figure8 → hover |

---

## ⚙️ Algorithm Suite

### Methods (Interface 0.2.4)

| Method | Description | Uses RPM | Key Params |
|--------|-------------|----------|------------|
| **B0** | Pass-through (raw input) | No | — |
| **B1** | 2nd-order Butterworth LPF (gyro 100 Hz, acc 50 Hz) | No | — |
| **B3** | Causal per-motor RPM notch, DF2T, 3 harmonics/motor | Yes | Q, H=3 |
| **B3_degraded** | B3 with 2 ms delayed + 1% noisy RPM | Yes | Q, H=3 |
| **Hybrid** | B3 + 2nd-order Butterworth LPF @ 110 Hz | Yes | Q=30, H=3, LPF=110 Hz |
| **Hybrid_degraded** | Hybrid with 2 ms delayed + 1% noisy RPM | Yes | Q=30, H=3, LPF=110 Hz |

> **Primary**: `src/algorithm/rpm_b3/` — B3 and Hybrid are the production algorithms.
> **Legacy**: `src/algorithm/filters/dynamic_notch.py` — A1 (36 biquads: 3 axes × 4 motors × 3 harmonics) retained for reference.

### B3 Core Algorithm (`src/algorithm/rpm_b3/core.py`)

- **Direct Form II Transposed (DF2T)** biquad per motor per harmonic
- **Causal**: output at sample `n` uses only inputs `≤ n`
- **Frequency update per sample**: `f₀ = k × |ω_motor| / 2π` for harmonic `k`
- **Nyquist guard**: skips frequencies outside (0, fs/2)
- **State reset on invalid RPM**: prevents transients from dropout

### Hybrid Algorithm (`src/algorithm/rpm_b3/hybrid.py`)

```
B3 (causal RPM notch cascade) → 2nd-order Butterworth LPF @ 110 Hz
```
- Frozen config: **Q=30, H=3, LPF=110 Hz, order=2**
- Config validated at runtime against `configs/algorithm/hybrid_rpm.json`
- Same degraded-RPM perturbation as B3 (2 ms delay + 1% Gaussian noise, seed 0)

### Frozen Configuration (`configs/algorithm/hybrid_rpm.json`)

```json
{
  "method": "Hybrid",
  "interface_version": "0.2.4",
  "q": 30,
  "h": 3,
  "lpf_order": 2,
  "lpf_hz": 110,
  "common_commit": "c470593...",
  "scorer_commit": "594a81c...",
  "status": "common_metrics_reproduced_and_validated"
}
```

---

## 🏃 Running Algorithms

All commands run from **repository root**. Input: directory of `*_input.npz` files. Output: submission `.npz` files with `gyro_filt`, `acc_filt`, `meta`.

### Hybrid (Primary)

```bash
# Normal RPM
python -m src.algorithm.rpm_b3.hybrid \
  --data data/baseline \
  --out submissions/1B-hybrid \
  --config configs/algorithm/hybrid_rpm.json

# Degraded RPM (required for official reporting)
python -m src.algorithm.rpm_b3.hybrid \
  --data data/baseline \
  --out submissions/1B-hybrid-degraded \
  --config configs/algorithm/hybrid_rpm.json \
  --method Hybrid_degraded
```

### B3 (Baseline RPM Notch)

```bash
# Normal
python -m src.algorithm.rpm_b3.core \
  --data data/baseline \
  --out submissions/1B-b3 \
  --config configs/algorithm/hybrid_rpm.json \
  --method B3

# Degraded
python -m src.algorithm.rpm_b3.core \
  --data data/baseline \
  --out submissions/1B-b3-degraded \
  --config configs/algorithm/hybrid_rpm.json \
  --method B3_degraded
```

### Baselines (B0, B1)

```bash
# B0 - pass-through
python -m src.algorithm.rpm_b3.core \
  --data data/baseline \
  --out submissions/1B-b0 \
  --config configs/algorithm/hybrid_rpm.json \
  --method B0

# B1 - Butterworth LPF
python -m src.algorithm.rpm_b3.core \
  --data data/baseline \
  --out submissions/1B-b1 \
  --config configs/algorithm/hybrid_rpm.json \
  --method B1
```

### Advanced / Exchanged Data

```bash
# Use advanced generator data (must have meta.case for tune/eval split)
python -m src.algorithm.rpm_b3.hybrid \
  --data data/advanced/tune \
  --out submissions/1B-hybrid-adv-tune \
  --config configs/algorithm/hybrid_rpm.json

# Separate output folders for every method — avoid duplicate names
```

---

## 📈 Evaluation

### Metrics (per sensor: gyro & acc)

| Metric | Name | Unit | Meaning |
|--------|------|------|---------|
| **M0** | Bias | °/s (gyro), m/s² (acc) | Mean error after 0.5 s edge trim |
| **M1** | RMS Error | °/s, m/s² | LPF80 error RMS after bias removal |
| **M2** | Delay | ms | Cross-correlation lag (LPF80, max 20 ms) |
| **M3** | Attenuation | dB | 10×log10(output/input power) in 100–1000 Hz band |

### Official Test Suite

```bash
# Run hybrid validation tests (causality, cascade equivalence, config validation)
python -m unittest discover -s tests -p test_rpm_hybrid.py

# Expected: 3 tests passed
# - test_exact_cascade_and_output
# - test_prefix_causality
# - test_case_layout_and_config
```

### Manual Evaluation (with Team-01 evaluator)

```bash
# 1. Generate submissions for each method
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B-hybrid --config configs/algorithm/hybrid_rpm.json
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B-hybrid-degraded --config configs/algorithm/hybrid_rpm.json --method Hybrid_degraded

# 2. Run official scorer (pinned commit) on each submission directory
# See Team-01 evaluator documentation for exact command
```

---

## 🌐 Web Viewer (Local Data Explorer)

```bash
# Start on LAN (accessible from other devices)
python -m src.viewer.server

# Start on localhost only
python -m src.viewer.server --host 127.0.0.1

# Custom port
python -m src.viewer.server --port 9000
```

**Features:**
- Load local `*_input.npz` / `*_truth.npz` from `data/baseline/` or upload via browser
- Time-domain plots (meas/true/vib/noise per axis)
- Welch PSD with configurable nperseg
- Spectrogram with motor RPM overlay
- Flight path & attitude (from truth)
- Motor RPM traces & statistics
- Metrics panel (M0–M3 per axis)
- Min-max downsampling preserves vibration envelope

---

## 📁 Project Structure

```
.
├── README.md                      # This file
├── requirements.txt               # numpy, scipy, pyyaml, matplotlib, plotly
├── CLAUDE.md                      # Guidance for Claude Code
├── AI_USAGE.md                    # AI usage declaration
├── GROUP_INFO.md                  # Team info (fill in)
├── TEST_AUDIT.md                  # Test inventory & classification
├── index.html                     # Static website entry (GitHub Pages)
│
├── configs/
│   ├── common.yaml                # IMMUTABLE: generator params (version-bumped on change)
│   ├── project.yaml               # Project metadata
│   ├── traj/                      # Trajectory definitions (YAML)
│   │   ├── line.yaml
│   │   ├── circle.yaml
│   │   ├── hover.yaml
│   │   ├── figure8.yaml
│   │   ├── csv_path.yaml
│   │   ├── demo.yaml
│   │   └── template.yaml          # Annotated template
│   ├── advanced/                  # Advanced generator config
│   │   ├── challenge_levels.yaml
│   │   └── suite.yaml
│   └── algorithm/
│       └── hybrid_rpm.json        # Frozen Hybrid config (Q=30, H=3, LPF=110 Hz)
│
├── src/
│   ├── data_generator/            # 6-DOF flight sim + noise injection
│   │   ├── generate.py            # CLI: YAML → *_input.npz + *_truth.npz
│   │   ├── dynamics.py            # RK4 6-DOF + motor dynamics
│   │   ├── controller.py          # Cascaded PID: pos → att → rate → motor
│   │   ├── imu.py                 # Vibration harmonics + white noise
│   │   ├── params.py              # Loads configs/common.yaml
│   │   ├── trajectory.py          # 8 segment types, C2 join, feasibility
│   │   ├── rotation.py            # Quaternion math, Euler conversion
│   │   ├── plot_signals.py        # 6 diagnostic figures
│   │   ├── extensions/            # Advanced: motor mismatch, validation
│   │   └── tests/
│   │       ├── test_physics.py            # 9 physics checks (ESSENTIAL)
│   │       └── test_trajectory_validation.py  # 6 validation tests (ESSENTIAL)
│   │
│   ├── algorithm/
│   │   ├── filters/
│   │   │   └── dynamic_notch.py   # Legacy A1: DynamicHarmonicNotch (36 biquads)
│   │   ├── rpm_b3/                # PRIMARY: Interface 0.2.4 algorithms
│   │   │   ├── core.py            # B3: causal per-motor RPM notch (DF2T)
│   │   │   ├── hybrid.py          # Hybrid: B3 + Butterworth LPF @ 110 Hz
│   │   │   ├── README.md          # B3 usage & API
│   │   │   └── README_HYBRID.md   # Hybrid details
│   │   ├── analysis/              # Welch PSD, STFT tracking, overlap metrics
│   │   └── experiments/           # (Empty, legacy)
│   │
│   ├── evaluator/                 # Evaluator stub (README only)
│   │
│   └── viewer/
│       └── server.py              # HTTP server + REST API + static Plotly UI
│
├── scripts/
│   ├── filter_tests/              # Algorithm validation (run on algo changes)
│   │   ├── test_single_notch.py
│   │   ├── test_dynamic_notch.py
│   │   └── test_cascade_notch.py
│   ├── analysis/                  # Analysis scripts (Welch, STFT, overlap, RPM)
│   │   ├── r2_1_welch.py
│   │   ├── r2_3_rpm_report.py
│   │   ├── r2_4_rpm_tracking.py
│   │   ├── r2_4_2_stft_tracking.py
│   │   ├── r2_4_3_tracking_metrics.py
│   │   ├── r2_5_motion_vibration_overlap.py
│   │   ├── r2_5b_stft_1024.py
│   │   ├── r2_5c_stft_512.py
│   │   ├── r2_5e_rpm_variation.py
│   │   ├── r2_5f_1024.py
│   │   ├── r2_5f_512.py
│   │   └── r2_5g_mask_comparison.py
│   ├── experiments/               # One-off evaluation runs (A1 sweeps, etc.)
│   │   ├── run_a1_*.py
│   │   ├── evaluate_a1_*.py
│   │   └── evaluate_demo_q_sweep.py
│   └── prepare_web_data.py        # Build demo data for website
│
├── tools/
│   └── build_demo_data.py         # Generates synthetic demo data for website
│
├── data/
│   ├── baseline/                  # Generated *_input.npz / *_truth.npz
│   ├── tests/                     # Versioned test fixtures (t11_test/)
│   │   └── README.md
│   └── advanced/                  # Advanced generator outputs
│       ├── advanced_dataset_cross_test.zip  # 73 MB
│       ├── advanced_web_data.json           # 10 MB
│       └── README.md
│
├── artifacts/
│   ├── experiments/               # Evaluation outputs (metrics, plots)
│   ├── figures/                   # Generated figures from plot_signals.py
│   └── rpm_b3/                    # B3/Hybrid COMMON comparison artifacts
│       ├── README.md
│       ├── Team1B_Common_Hybrid_Validation.csv
│       └── Team1B_Self_Stress_Validation.csv
│
├── assets/                        # Static website assets (for GitHub Pages)
│   ├── css/
│   ├── data/
│   ├── figures/
│   └── js/
│
├── docs/
│   ├── interface.md               # Data format & API spec (0.2.4)
│   ├── data-model.md              # Physics model, noise equations, vehicle parameters
│   ├── algorithm.md               # Algorithm design doc (RPM Dynamic Notch)
│   ├── data_generator.md          # Generator scenarios, profiles, file layout
│   ├── usage.md                   # Usage instructions (draft)
│   └── ALGORITHM_Hybrid_Report_Completed.md  # Hybrid validation report
│
├── experiment/                    # Experiment scripts & notebooks
│   ├── README.md
│   ├── evaluate.py
│   ├── generate_stress.py
│   ├── stress_trajectory.yaml
│   └── Team1B_RPM_COMMON_Q10_Q20_Q30.ipynb
│
├── logs/                          # Meeting & work logs
│   ├── meetings/
│   └── work/
│
├── reports/                       # Generated reports
│   └── 1B-UAV-IMU-Data-Generation.pdf
│
├── slides/                        # Presentation materials (README only)
│
└── tests/
    └── test_rpm_hybrid.py         # Official hybrid validation tests
```

---

## 🔒 Configuration

### Immutable Generator Params (`configs/common.yaml`)

**Do not edit directly.** Any change requires:
1. Bump `version` in `common.yaml`
2. Coordinate with evaluation pipeline
3. Re-generate all datasets

Key params (v1.0.0):
- **Sampling**: `fs_hz: 2000`
- **Drone**: 0.8 kg, 0.12 m arm, 150 Hz hover rotor (9000 RPM)
- **Vibration**: harmonics [1.0, 0.5, 0.25], gyro_amp 0.12 rad/s, acc_amp 1.5 m/s²
- **Sensor noise**: BMI270-class (gyro 0.008 °/s/√Hz, acc 160 µg/√Hz)

### Frozen Algorithm Config (`configs/algorithm/hybrid_rpm.json`)

Validated at runtime. Contains:
- `q: 30`, `h: 3`, `lpf_hz: 110`, `lpf_order: 2`
- Git commits for COMMON & scorer reproducibility
- `status: "common_metrics_reproduced_and_validated"`

---

## 🧪 Testing

### Core Regression (run on every change)
```bash
python -m src.data_generator.tests.test_physics          # 9 physics checks
python -m src.data_generator.tests.test_trajectory_validation  # 6 validation tests
```

### Algorithm Validation (run on algorithm changes)
```bash
python scripts/filter_tests/test_single_notch.py
python scripts/filter_tests/test_dynamic_notch.py
python scripts/filter_tests/test_cascade_notch.py
```

### Full Suite via pytest
```bash
pytest src/data_generator/tests/
pytest scripts/filter_tests/
pytest tests/test_rpm_hybrid.py
```

### Test Fixtures
- `data/tests/t11_test/` — **Versioned test fixture** (5 scenarios × input/truth). Do not move or flatten.

---

## 📚 References

| Document | Purpose |
|----------|---------|
| `docs/interface.md` | Complete data format & API specification (0.2.4) |
| `docs/data-model.md` | Physics model, noise equations, vehicle parameters |
| `docs/algorithm.md` | Algorithm design doc (RPM Dynamic Notch) |
| `docs/data_generator.md` | Generator scenarios, profiles, file layout |
| `docs/ALGORITHM_Hybrid_Report_Completed.md` | Hybrid validation report |
| `src/data_generator/README.md` | Trajectory writing guide (8 segment types) |
| `src/algorithm/rpm_b3/README.md` | B3 usage & API |
| `src/algorithm/rpm_b3/README_HYBRID.md` | Hybrid method details |
| `TEST_AUDIT.md` | Test inventory with execution commands |

---

## 📝 License & Team

Academic project. See `GROUP_INFO.md` for team details (fill in).
`AI_USAGE.md` documents AI usage per course policy.

---

**Generated datasets are synthetic** — not real UAV measurements. The 15 demo datasets in `assets/data/` are for website testing only (`DEMO` status, not `PASS`).