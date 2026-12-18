# Test Audit Report

**Generated:** 2026-12-18  
**Project:** UAV IMU Vibration Suppression (1B_UAV_IMU_Project)  
**Branch:** enhanced-data-generation-1  

---

## Summary

| Category | Files | Keep | Move | Remove |
|----------|-------|------|------|--------|
| Essential Core Tests | 2 | 2 | 0 | 0 |
| Integration Tests | 0 | 0 | 0 | 0 |
| Experiment/One-off Tests | 3 | 0 | 3 | 0 |
| Redundant/Obsolete | 0 | 0 | 0 | 0 |
| **Total** | **5** | **2** | **3** | **0** |

---

## File-by-File Classification

### 1. `src/data_generator/tests/test_physics.py` — **Essential Core Test**
- **Purpose:** 9 physics sanity checks for the 6-DOF flight simulator and IMU noise model
- **What it tests:**
  - Hover equilibrium (position, acceleration, gyro)
  - Free-fall specific force = 0 (accelerometer reads zero in free fall)
  - Roll/pitch/yaw sign conventions (FLU frame)
  - Circle tracking accuracy & centripetal acceleration
  - Vibration peaks at rotor harmonics (150, 300, 450 Hz)
  - Measurement = true + vibration + white noise decomposition
  - CSV trajectory relative/absolute yaw handling
- **References/Execution:** 
  - Referenced in `README.md:54`, `src/data_generator/README.md:16,199`, `docs/interface.md:42`
  - Executed via `python -m src.data_generator.tests.test_physics`
  - Runs in ~1 minute, all 9 tests pass
- **Recommendation:** **KEEP** in place — core regression suite for data generator correctness

### 2. `src/data_generator/tests/test_trajectory_validation.py` — **Essential Core Test**
- **Purpose:** Unit tests for `validate_waypoints()` function in trajectory validation
- **What it tests:**
  - Valid waypoints with matching durations
  - Missing duration array
  - Zero/negative duration
  - Invalid point shape (2D vs 3D)
  - NaN in points
  - Empty points array
- **References/Execution:**
  - No external references found (not mentioned in docs)
  - Executed via `python -m src.data_generator.tests.test_trajectory_validation`
  - 6 test cases, all pass
- **Recommendation:** **KEEP** in place — validates trajectory input sanitization

### 3. `scripts/filter_tests/test_cascade_notch.py` — **Experiment/One-off Test**
- **Purpose:** Comprehensive test of the 12-notch cascade (4 motors × 3 harmonics) on synthetic 3-axis data with time-varying motor frequencies
- **What it tests:**
  - Motion preservation at 30 Hz (gain 0.95–1.05)
  - Vibration residual reduction across all axes
  - Numerical stability (finite output)
  - 4 motors with 140–160 Hz base frequencies + 0.15 Hz sinusoidal variation
  - 3 harmonics per motor with configurable amplitudes
- **References/Execution:**
  - No external references found
  - Executed via `python scripts/filter_tests/test_cascade_notch.py`
  - Uses synthetic data, not real datasets
  - Takes ~10 seconds to run
- **Recommendation:** **KEEP** in `scripts/filter_tests/` — valuable for filter algorithm validation, but not a core regression test

### 4. `scripts/filter_tests/test_dynamic_notch.py` — **Experiment/One-off Test**
- **Purpose:** Test single DynamicNotchBiquad with frequency sweep (145→155 Hz) vs fixed notch at 150 Hz
- **What it tests:**
  - Motion preservation at 30 Hz (gain 0.95–1.05)
  - Dynamic vs fixed notch residual comparison
  - Numerical stability
  - Linear frequency sweep input
- **References/Execution:**
  - No external references found
  - Executed via `python scripts/filter_tests/test_dynamic_notch.py`
  - Uses synthetic data, not real datasets
  - Takes ~2 seconds to run
- **Recommendation:** **KEEP** in `scripts/filter_tests/` — validates dynamic frequency tracking behavior

### 5. `scripts/filter_tests/test_single_notch.py` — **Experiment/One-off Test**
- **Purpose:** Test single DynamicNotchBiquad at fixed frequency (150 Hz) with motion (30 Hz) + vibration (150 Hz)
- **What it tests:**
  - Motion preservation (gain > 0.95)
  - Vibration reduction (gain < 0.1, attenuation in dB)
  - No NaN/Inf
- **References/Execution:**
  - No external references found
  - Executed via `python scripts/filter_tests/test_single_notch.py`
  - Uses synthetic data, not real datasets
  - Takes ~1 second to run
- **Recommendation:** **KEEP** in `scripts/filter_tests/` — basic unit test for biquad building block

---

## Duplicate Coverage Analysis

| Test Area | Covered By | Overlap |
|-----------|------------|---------|
| Single biquad behavior | `test_single_notch.py`, `test_dynamic_notch.py` | `test_dynamic_notch` extends `test_single_notch` with frequency sweep |
| Cascade behavior | `test_cascade_notch.py` | Unique — tests full 12-notch cascade |
| Physics simulation | `test_physics.py` | Unique — validates data generator itself |
| Trajectory validation | `test_trajectory_validation.py` | Unique — validates input sanitization |

**Finding:** The three filter tests form a natural progression:
1. `test_single_notch.py` — single fixed notch (building block)
2. `test_dynamic_notch.py` — single dynamic notch (frequency tracking)
3. `test_cascade_notch.py` — full 12-notch cascade (production config)

No true redundancy — each tests a different layer of the filter stack.

---

## Recommended Minimal Test Structure

```
src/
├── data_generator/
│   └── tests/
│       ├── __init__.py
│       ├── test_physics.py           # KEEP: 9 physics regression tests
│       └── test_trajectory_validation.py  # KEEP: 6 validation tests
│
scripts/
└── filter_tests/
    ├── __init__.py
    ├── test_single_notch.py          # KEEP: biquad unit test
    ├── test_dynamic_notch.py         # KEEP: dynamic frequency tracking
    └── test_cascade_notch.py         # KEEP: full cascade integration
```

### Execution Commands

```bash
# Core data generator regression (run on every change)
python -m src.data_generator.tests.test_physics
python -m src.data_generator.tests.test_trajectory_validation

# Filter algorithm validation (run on algorithm changes)
python scripts/filter_tests/test_single_notch.py
python scripts/filter_tests/test_dynamic_notch.py
python scripts/filter_tests/test_cascade_notch.py
```

---

## Data Preservation Note

The test dataset at `data/tests/t11_test/` (10 files: 5 scenarios × input/truth pairs) is **preserved** and used by:
- `src/algorithm/evaluation.py` (via `DATA_DIR = PROJECT_ROOT / "data" / "tests"`)
- All analysis scripts in `scripts/analysis/` (via `t11_test` subdirectory)
- Experiment scripts in `scripts/experiments/` (via `t11_test` subdirectory)

**Do not flatten or move `data/tests/t11_test/`** — it is a versioned test fixture required by multiple scripts.

---

## CI/CD Recommendation

Add a simple GitHub Actions workflow or pre-commit hook:

```yaml
# .github/workflows/test.yml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: '3.11'}
      - run: pip install -r requirements.txt
      - run: python -m src.data_generator.tests.test_physics
      - run: python -m src.data_generator.tests.test_trajectory_validation
      - run: python scripts/filter_tests/test_single_notch.py
      - run: python scripts/filter_tests/test_dynamic_notch.py
      - run: python scripts/filter_tests/test_cascade_notch.py
```

---

## Conclusion

**No files should be removed.** All 5 test files serve distinct purposes:

1. **2 core regression tests** in `src/data_generator/tests/` — protect data generator correctness
2. **3 filter validation tests** in `scripts/filter_tests/` — validate algorithm behavior at increasing complexity levels

The current structure after restructuring is clean and maintainable. The separation of core tests (data generator) from algorithm tests (filter_tests) follows the project's architectural boundaries.