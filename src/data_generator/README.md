# Data generator (6-DOF): writing trajectories

Generates IMU data (gyroscope + accelerometer) corrupted by motor vibration, from a **user-written trajectory** in a YAML file. Vehicle, noise and sampling-rate parameters are fixed in [configs/common.yaml](../../configs/common.yaml).

```
YAML file ─► trajectory.py ─► feasibility check ─► controller.py + dynamics.py ─► imu.py ─► *_input.npz / *_truth.npz
            (reference path)  (thrust, tilt limits)  (closed-loop 6-DOF flight)    (noise added)
```

Run from the **repository root**:

```bash
python3 -m src.data_generator.generate --config configs/traj/line.yaml           # -> data/baseline/line_*.npz
python3 -m src.data_generator.generate --config configs/traj/line.yaml --seed 5  # same trajectory, new noise
python3 -m src.data_generator.plot_signals --data data/baseline/line             # -> artifacts/figures/line/fig1..fig6
python3 -m src.data_generator.tests.test_physics                                 # 9 physics checks
```

---

## 1. Structure of a trajectory file

```yaml
name: my_traj               # output file name: data/baseline/my_traj_input.npz
seed: 10                    # random seed; a new seed gives new noise, the trajectory is unchanged
start: [0, 0, 1.0]          # initial position [x, y, z] in metres (z = altitude)
start_yaw_deg: 0            # (optional) initial heading [deg], default 0 = nose along +x

segments:                   # list of SEGMENTS, executed from top to bottom
  - {type: hover, duration: 2.0}
  - {type: goto,  to: [5, 0, 1.0], duration: 4.0}
  - {type: hover, duration: 2.0}
```

A trajectory file may contain **only the 5 keys** `name`, `seed`, `start`, `start_yaw_deg`, `segments`. Any other key (e.g. `fs` or vehicle parameters) is rejected, because those are fixed in `configs/common.yaml`. An annotated template is available: [configs/traj/template.yaml](../../configs/traj/template.yaml).

General rules:
- **Each segment starts at the position and heading where the previous one ended.** No start point is given per segment.
- Every segment starts and ends **at rest** (zero velocity and acceleration), so consecutive segments join smoothly.
- Units: metres and seconds. **Angles are in degrees** (`yaw_deg`, `rate_dps`).
- World frame: x and y horizontal, **z up** (altitude).
- Start with at least 1 s of `hover`: algorithms are allowed to use it for calibration.
- A segment can be written on one line `{...}` or in block style:
  ```yaml
  - type: goto
    to: [5, 0, 1.0]
    duration: 4.0
  ```

## 2. Segment types (8)

Parameters in **bold** are required. Default values of optional parameters are given in brackets.

### `hover`: hold position
| Parameter | Meaning |
|---|---|
| **`duration`** | hover time [s] |

```yaml
- {type: hover, duration: 2.0}
```

### `goto`: straight line to a point
Straight-line motion with smooth acceleration and deceleration (quintic profile). Peak speed ≈ 1.9 × (distance / duration).

| Parameter | Meaning |
|---|---|
| **`to`** | **absolute** target point [x, y, z] (m) |
| **`duration`** | flight time [s] |
| `yaw_deg` | heading at the target [deg] (keep current heading) |

```yaml
- {type: goto, to: [10, 0, 1.0], duration: 5.0}            # 10 m straight along x
- {type: goto, to: [0, 0, 2.0], duration: 3.0, yaw_deg: 90} # fly while turning the nose 90° left
```

### `waypoints`: pass through several points without stopping
Smooth (C2) path through the points in order; the vehicle stops only at the last one.

| Parameter | Meaning |
|---|---|
| **`points`** | list of absolute points `[[x,y,z], ...]` |
| `speed` | desired average speed [m/s] (2.0), used when `durations` is not given |
| `durations` | time of each leg [s], one value per point |

```yaml
- {type: waypoints, points: [[3, 0, 1.5], [3, 3, 2.0], [0, 3, 1.5], [0, 0, 1.0]], speed: 2.0}
- {type: waypoints, points: [[2, 0, 1], [2, 2, 1]], durations: [3.0, 2.5]}
```

### `circle`: horizontal circle
The centre is placed so that the current position lies on the circle, on the +x side of the centre. The vehicle accelerates smoothly into the circle, decelerates out of it and stops at the starting point.

| Parameter | Meaning |
|---|---|
| **`radius`** | radius [m] |
| **`period`** | time per lap at constant speed [s] |
| `turns` | number of laps (1) |
| `direction` | `ccw` counter-clockwise or `cw` (`ccw`) |
| `ramp` | acceleration/deceleration time [s] (period/2) |
| `climb` | altitude gained over the segment [m], gives a helix (0) |

```yaml
- {type: circle, radius: 2.0, period: 5.0, turns: 3}
- {type: circle, radius: 1.5, period: 4.0, turns: 2, direction: cw, climb: 1.0}
```

### `figure8`: figure-eight
| Parameter | Meaning |
|---|---|
| **`size`** | width of the figure-eight along x [m]; the y extent is half of it |
| **`period`** | time per figure-eight [s] |
| `turns` | number of repetitions (1) |
| `dz` | altitude oscillation amplitude [m] (0) |
| `ramp` | acceleration/deceleration time [s] (period/3) |

```yaml
- {type: figure8, size: 4.0, period: 6.0}
```

### `yaw_spin`: rotate in place
| Parameter | Meaning |
|---|---|
| **`rate_dps`** | yaw rate [deg/s]; positive = counter-clockwise seen from above (to the left) |
| `turns` | number of revolutions (1); fractions allowed, e.g. 0.25 = 90° |
| `ramp` | yaw-rate ramp time [s] (1.0) |

```yaml
- {type: yaw_spin, rate_dps: 180, turns: 1}
```

### `random`: smooth random motion
Band-limited random motion around the current position, returning exactly to it. The amplitude is scaled down automatically if a limit is exceeded.

| Parameter | Meaning |
|---|---|
| **`duration`** | duration [s] |
| `amplitude` | typical excursion along [x, y, z] (m) ([1.5, 1.5, 0.5]) |
| `bandwidth_hz` | bandwidth of the motion [Hz]; higher = faster direction changes (0.8) |
| `max_speed` | speed limit [m/s] (none) |
| `max_acc` | acceleration limit [m/s²] (none) |
| `max_tilt_deg` | tilt limit [deg] (50) |
| `seed` | seed of this segment only (derived from the file seed) |
| `ramp` | smooth fade-in/fade-out time [s] (1.5) |

```yaml
- {type: random, duration: 10, amplitude: [2, 2, 0.5], bandwidth_hz: 0.8, max_speed: 6, max_acc: 10}
```

### `from_csv`: path from a CSV file
CSV file with header `t,x,y,z` (optionally `yaw_deg`), one point per row.
- The points are joined by a smooth (quintic spline) path that starts and ends at rest.
- Column `t` must be strictly increasing.
- The path of the file is relative to the folder of the YAML file.

| Parameter | Meaning |
|---|---|
| **`file`** | path of the CSV file |
| `relative` | (true) `true`: x, y, z **and yaw_deg** are offsets from the current position and heading, so the segment can be used anywhere. `false`: absolute values; the first row must match the current position and heading (more than 5 cm or 2° away raises an error; add a `goto` before it) |

```csv
t,x,y,z,yaw_deg
0,0,0,0,0
2,1,0,0.3,0
4,2,1,0.5,30
```
```yaml
- {type: from_csv, file: example_path.csv, relative: true}
```

Keep the points at least 1–2 s apart: points that are too dense or too far apart make the path too aggressive and it is rejected (section 3).

## 3. When the vehicle cannot fly the trajectory

The reference vehicle has a thrust-to-weight ratio of 2.5 and a 60° tilt limit. If a trajectory requires more, generation stops with:

```
ValueError: Trajectory infeasible:
  tilt [deg] peaks at 68.9 > 60.0 (t=36.65s, segment 6:waypoints)
  -> slow it down (longer duration/period) or reduce size.
```

Fix: increase `duration`/`period`, reduce `radius`/`size`/`amplitude`, or lower `speed`. Quick estimates:
- **circle:** centripetal acceleration = 4π²·R / period²; keep it below ~10 m/s² (e.g. R = 2 m → period ≥ 3 s);
- **goto:** allow ≥ 4 s for 10 m.

## 4. Files in this folder

| File | Content |
|---|---|
| `generate.py` | Entry point: reads the trajectory + `common.yaml`, runs everything, writes the npz files |
| `params.py` | Reads `configs/common.yaml`, builds the vehicle model and controller gains |
| `trajectory.py` | The 8 segment types, smooth joining, feasibility check |
| `controller.py` | Cascaded flight controller: position → attitude → body rate → 4 motors |
| `dynamics.py` | 6-DOF rigid-body equations, motor dynamics, RK4 integration |
| `rotation.py` | Quaternion and rotation-matrix helpers |
| `imu.py` | Adds the 2 noise types: motor vibration + white noise |
| `plot_signals.py` | Six static inspection figures |
| `tests/test_physics.py` | 9 physics checks |

Noise equations and parameter meaning: [docs/data-model.md](../../docs/data-model.md). Output file format: [docs/interface.md](../../docs/interface.md).
