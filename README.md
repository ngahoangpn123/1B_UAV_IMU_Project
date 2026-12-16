# UAV IMU Vibration Suppression: common data generator (v1.0.0)

**Shared baseline data generator** for the teams working on *UAV IMU Vibration Suppression* (Digital Signal Processing course). This repository only produces data. Each team develops its filtering algorithm and evaluation in its own repository.

```
Trajectory (written by a team) ──► 6-DOF flight simulation ──► clean IMU ──► + motor vibration + white noise ──► .npz files
configs/traj/*.yaml                 parameters: configs/common.yaml   *_true        parameters: configs/common.yaml       data/baseline/
```

- **6-DOF simulation** (six degrees of freedom): the vehicle is modelled as a rigid body with 3 translational (x, y, z) and 3 rotational (roll, pitch, yaw) degrees of freedom. The equations of motion are integrated every 0.5 ms, with a flight controller and 4 motors in the loop.
- **Clean IMU signals (ground truth)**: what the gyroscope (angular rate, rad/s) and the accelerometer (specific force including gravity, m/s²) would read without any noise.
- **Measured signals** = clean signals + 2 noise types. This is the input of the filtering algorithms.

## 1. Repository layout

```
├── README.md                 ← start here
├── requirements.txt
├── configs/
│   ├── common.yaml           ← ALL common parameters (vehicle, noise, sampling rate): do not edit
│   └── traj/                 ← trajectory files: teams add their own here
│       ├── template.yaml     ← annotated template, copy it to write a new trajectory
│       └── hover / line / circle / demo / csv_path .yaml (+ example_path.csv)
├── src/data_generator/       ← generator code (do not edit) + README on writing trajectories
├── src/viewer/               ← web viewer (server.py + static HTML/CSS/JS)
├── docs/
│   ├── data-model.md         ← model equations and meaning of every parameter
│   └── interface.md          ← data file format
├── data/baseline/            ← generated datasets (.npz)
└── artifacts/                ← static figures (PNG)
```

## 2. Installation and usage

Python ≥ 3.10. Run every command from the **repository root**.

```bash
python3 -m venv .venv && source .venv/bin/activate     # recommended: isolated environment
pip install -r requirements.txt

python3 -m src.data_generator.generate --config configs/traj/line.yaml    # generate -> data/baseline/line_*.npz
python3 -m src.viewer.server                                              # web viewer -> http://<PC-IP>:8050
python3 -m src.data_generator.plot_signals --data data/baseline/line      # static PNG figures -> artifacts/line/
python3 -m src.data_generator.tests.test_physics                          # self-test (9 checks, ~1 min)
```

Same trajectory, different noise realisation:

```bash
python3 -m src.data_generator.generate --config configs/traj/line.yaml --seed 5 --out data/baseline/line_s5
```

Generating 1 s of data takes about 1 s.

### Web viewer

```bash
python3 -m src.viewer.server              # whole LAN:  http://<this-PC-IP>:8050 (address printed at start-up)
python3 -m src.viewer.server --port 9000  # another port
python3 -m src.viewer.server --host 127.0.0.1   # this PC only
```

Open the printed address in a browser (any device on the same network). Then drop `<name>_input.npz` and `<name>_truth.npz` into the upload box, or pick a dataset from `data/baseline/`. A dataset can be opened directly with `?file=<name>`, e.g. `http://192.168.0.10:8050/?file=line`. No internet connection is needed: Plotly.js is served from the local `plotly` package.

| Tab | Content |
|---|---|
| Overview | name, version, seed, sampling rate, duration; run summary; arrays in the files; input trajectory and common parameters used |
| Flight | rotatable 3-D trajectory; position, attitude (roll/pitch/yaw), speed and tracking error vs time |
| Motors | rotor speed of the 4 motors (= fundamental vibration frequency) |
| IMU signals | gyroscope/accelerometer, 3 axes; toggle measured / true / motor vibration / white noise; drag-zoom |
| Spectrum | Welch PSD of the selected time window with 1×, 2×, 3× rotor-speed markers; spectrogram of the whole file |
| Statistics | vibration RMS, white-noise RMS, configured σ and SNR per axis |

The **time window** (sidebar) applies to the IMU signals, Spectrum and Statistics tabs. It can be typed in, set by drag-zooming the IMU chart, or set by clicking a segment in the trajectory timeline.

If another device cannot reach the viewer, allow the port in the firewall (e.g. `sudo ufw allow 8050/tcp`).

## 3. Common parameters: `configs/common.yaml`

**Every parameter shared by all teams is defined in this file, and only here.** The code reads it directly. Trajectory files cannot override it.

| Section | Main values |
|---|---|
| `sampling` | fs = **2000 Hz**, one common time base for gyroscope and accelerometer |
| `drone` | X-configuration quadrotor, **0.8 kg**, 0.12 m arm, **4 motors, 2-blade propellers**, rotor speed **150 rev/s at hover** |
| `controller`, `limits` | controller gains; max tilt 60°, max 85 % of total thrust |
| `vibration` | **Noise 1, motor vibration:** harmonics 1, 2, 3 × rotor speed (150/300/450 Hz at hover), relative amplitudes 1 : 0.5 : 0.25 |
| `sensor_noise` | **Noise 2, white noise:** σ ≈ 0.0044 rad/s (gyroscope), 0.05 m/s² (accelerometer) |

Meaning and justification of every value: [docs/data-model.md](docs/data-model.md).

**How the noise is added:** after the whole flight has been simulated, the noise is added **sample by sample**:

```
gyro_meas[n] = gyro_true[n] + vibration[n] + white_noise[n]        (n = every sample of the flight)
```

- The **vibration** is computed from the rotor speeds at each sample, so it follows the trajectory: faster motors give stronger, higher-frequency vibration.
- The **white noise** is a new random value at every sample.
- The accelerometer is handled in the same way.

**Seed**: initial value of the random number generator (initial phases of the vibration, white noise, shape of `random` segments). Same code + same trajectory file + same seed gives an **identical dataset**, so sharing the YAML file is enough for another team to regenerate the data.

## 4. Writing a trajectory

Copy [configs/traj/template.yaml](configs/traj/template.yaml), rename it and edit it. A trajectory file has only 5 keys:

```yaml
name: my_trajectory
seed: 100
start: [0, 0, 1.0]           # initial position [x, y, z] in metres, z = altitude
start_yaw_deg: 0             # (optional)
segments:                    # executed in order
  - {type: hover,  duration: 2.0}
  - {type: goto,   to: [5, 0, 1.0], duration: 4.0}
  - {type: circle, radius: 2.0, period: 5.0, turns: 1}
  - {type: hover,  duration: 2.0}
```

Eight segment types:

| Segment | Motion | Required |
|---|---|---|
| `hover` | hold position | `duration` |
| `goto` | straight line to a point | `to`, `duration` |
| `waypoints` | smooth path through several points without stopping | `points` |
| `circle` | horizontal circle | `radius`, `period` |
| `figure8` | figure-eight | `size`, `period` |
| `yaw_spin` | rotate in place about the vertical axis | `rate_dps` |
| `random` | smooth band-limited random motion, returns to the start | `duration` |
| `from_csv` | path read from a CSV file | `file` |

All parameters and examples: **[src/data_generator/README.md](src/data_generator/README.md)**.

A trajectory the vehicle cannot fly is rejected with `Trajectory infeasible`, together with the time and segment at fault. Give it more time or make it smaller.

## 5. Output files

Each run writes two files to `data/baseline/`:

**`<name>_input.npz`: measured data; filtering algorithms may read only this file**

| Key | Shape | Unit | Content |
|---|---|---|---|
| `t` | (N,) | s | time, 0.5 ms step |
| `gyro_meas` | (N,3) | rad/s | measured angular rate, axes x, y, z |
| `acc_meas` | (N,3) | m/s² | measured specific force (≈ [0, 0, 9.81] at rest) |
| `motor_speed` | (N,4) | rad/s | rotor speed of the 4 motors; divided by 2π it gives rev/s, i.e. the fundamental vibration frequency |
| `meta` | JSON | | version, fs, seed, trajectory, full `common.yaml` |

**`<name>_truth.npz`: ground truth:** `gyro_true`, `acc_true` (clean signals), `gyro_vib`, `acc_vib` (added vibration), `gyro_noise`, `acc_noise` (added white noise), plus position, reference trajectory and attitude. Details: [docs/interface.md](docs/interface.md).

```python
import numpy as np, json
d = np.load("data/baseline/line_input.npz")
fs   = json.loads(str(d["meta"]))["fs"]        # 2000.0
gyro = d["gyro_meas"]                          # (N, 3)
```

Conventions:
- body frame **FLU**: x forward, y left, z up;
- the IMU is located at the vehicle's centre of mass, with its axes aligned with the body frame;
- SI units;
- motor order: 1 front-left, 2 front-right, 3 rear-right, 4 rear-left.

## 6. Rules for the shared code

1. **Do not edit** `configs/common.yaml` or `src/data_generator/`. Teams only add files to `configs/traj/`.
2. Changes to parameters or code go through the repository maintainer. Each change bumps `version` in `common.yaml`; the version is recorded in the `meta` of every generated file.
3. When sharing a dataset, include the trajectory YAML so other teams can regenerate and verify it.
