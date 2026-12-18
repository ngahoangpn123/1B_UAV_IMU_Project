"""Advanced (challenge) data generator extensions.

This module provides:
- scenarios: extra trajectory segments (combo, zigzag)
- challenge: disturbance injection (motor_mismatch, resonances, tones, broadband, impulses, noise_bursts, rpm_sensor)
- generate_advanced: generation pipeline combining baseline + challenges

All parameters for disturbances are defined in configs/advanced/challenge_levels.yaml
and reference configs/common.yaml (which is never modified).
"""