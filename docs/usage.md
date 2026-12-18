# Usage instructions

Run all commands from the repository root with Python 3.10+.

## Installation

```bash
pip install -r requirements.txt
```

## Data generation

### Baseline (UAV-IMU-COMMON v1.0.0)

```bash
# Generate baseline dataset (writes data/baseline/<name>_input.npz and _truth.npz)
python -m src.data_generator.generate --config configs/traj/line.yaml

# Optional: override seed or output prefix
python -m src.data_generator.generate --config configs/traj/circle.yaml --seed 5 --out data/baseline/circle_s5

# Plot diagnostic figures (saved to artifacts/figures/<name>/)
python -m src.data_generator.plot_signals --data data/baseline/line
```

### Advanced (Team 1B challenge suite)

```bash
# List available advanced scenarios
python -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml --list

# Generate full advanced suite
python -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml

# Generate a single scenario
python -m src.data_generator.extensions.advanced.generate_advanced --suite configs/advanced/suite.yaml --only adv_zigzag_short --seed 7 --out data/advanced
```

## Running the algorithm

### Hybrid (selected final method: B3 RPM notch + 110 Hz Butterworth LPF)

```bash
# Normal RPM
python -m src.algorithm.rpm_b3.hybrid \
  --data data/baseline \
  --out submissions/1B-hybrid \
  --config configs/algorithm/hybrid_rpm.json

# Degraded RPM (2 ms delay + 1% Gaussian noise)
python -m src.algorithm.rpm_b3.hybrid \
  --data data/baseline \
  --out submissions/1B-hybrid-degraded \
  --config configs/algorithm/hybrid_rpm.json \
  --method Hybrid_degraded
```

### Reference methods (`B0`, `B1`, `B3`, `B3_degraded`)

```bash
python -m src.algorithm.rpm_b3.core \
  --data data/baseline \
  --out submissions/1B-b3 \
  --config configs/algorithm/hybrid_rpm.json \
  --method B3
```

*(Replace `--method B3` with `B0`, `B1`, or `B3_degraded`, and use a separate `--out` directory per method.)*

## Evaluation

### Unit & regression tests

```bash
python -m src.data_generator.tests.test_physics
python -m src.data_generator.tests.test_trajectory_validation
python -m unittest discover -s tests -p test_rpm_hybrid.py
python -m unittest discover -s tests -p test_local_evaluator.py
```

### Local validation & official scoring (`M0–M3`, Interface `0.2.4`)

See `src/evaluator/README.md` for cloning the pinned Team-01 scorer (`594a81c991d2c98b3048a2bc98f2747d5c3a8308`):

```bash
# Validate input/submission file contract
python -m src.evaluator.validator --data data/baseline --submission submissions/1B-hybrid

# Run official Team-01 scorer via local adapter
python -m src.evaluator.evaluator \
  --data data/baseline \
  --submission submissions/1B-hybrid \
  --scorer-root ../official-uav-scorer \
  --out reports/hybrid_scores.csv
```

### Static project website

Open `index.html` in a modern browser (or serve via GitHub Pages).
