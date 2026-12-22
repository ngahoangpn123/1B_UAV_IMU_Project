# Algorithms

# UAV–IMU Vibration Suppression Algorithms

## Implemented methods

- B0: Unfiltered IMU measurements.
- B1: Second-order Butterworth low-pass filter.
- B3: RPM-tracking dynamic notch filter.
- Hybrid: RPM dynamic notch followed by a
  second-order Butterworth low-pass filter.

## Final configuration

- Quality factor: Q = 30
- Harmonics: H = 3
- Low-pass cutoff: 110 Hz

## Source code

- `filters/`: Initial dynamic notch implementation.
- `rpm_b3/core.py`: Baselines and RPM notch filtering.
- `rpm_b3/hybrid.py`: Final Hybrid implementation.

See [Hybrid documentation](rpm_b3/README_HYBRID.md)
for execution instructions.

The algorithm must read data according to the common interface, produce output in the required format, and be reproducible with a clearly documented command.
