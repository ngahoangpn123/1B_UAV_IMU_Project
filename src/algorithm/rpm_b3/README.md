# Team 1B — RPM-guided Dynamic Harmonic Notch (B3)
Causal per-motor, three-harmonic IIR notch. This is the **same core implementation** used in the executed COMMON Q comparison notebook (tan-based coefficients, not the A1 pole-radius variant).
The provisional branch configuration is Q=30, H=3. The CLI requires an explicit config file, so it cannot silently claim a final Q.

## Run from repository root
Requirements: Python 3.9+, NumPy, SciPy.
```bash
python -m src.algorithm.rpm_b3.core --data data/baseline --out submissions/1B --config artifacts/rpm_b3/common_q_comparison/provisional_config.json
```
For required degraded RPM reporting, use `--method B3_degraded` with a separate output directory. The filter reads only input NPZ. Official evaluation is separate.

## Actual COMMON exploratory results
| Variant | Mean gyro M1 | Max defined M2 (ms) | Mean M3 (dB) | Passed |
|---|---:|---:|---:|---:|
| B0 | 0.086289 | 0.000000 | 0.000000 | 0/4 |
| B1 | 0.194080 | 2.254656 | -9.220374 | 4/4 |
| B3_Q10 | 0.102058 | 0.838131 | -32.882725 | 4/4 |
| B3_Q20 | 0.080143 | 0.430104 | -29.487480 | 4/4 |
| B3_Q30 | 0.074303 | 0.294279 | -27.519515 | 4/4 |
Q=30 has the lowest mean gyro M1 and worst-case defined M2 among the three tested Q values; Q=10 has the strongest mean vibration attenuation. All three pass the four COMMON gyro gates. These are the actual displayed outputs from the executed notebook, not invented data. CSV files in artifacts are reconstructed from displayed values (rounded to six decimals); rerun the notebook for the original full-precision scorer CSV files.

## Finalisation
COMMON comparison is exploratory, not the official tuning dataset. Select Q on labelled team Tune data after the datagen is frozen, validate with the locked configuration on Test and COMMON, report degraded RPM, and only then mark final.
