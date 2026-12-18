# Team 1B — Hybrid RPM Dynamic Notch + Butterworth Low-pass

## Configuration
Q = 30, H = 3, LPF cutoff 110 Hz, second-order Butterworth, both gyro and accelerometer. Causal cascade. Input-only filtering; truth used by evaluator only. The original core.py and B3 are preserved. The main entry point for the revised method is hybrid.py; calling core.py directly still runs the original baseline method.

The fixed Hybrid configuration has completed COMMON reproduction and controlled self-stress validation. The four reproduced COMMON gyro cases pass in both Normal and Degraded modes. The local generator copy reproduced the archived upstream B0/B1/B3 metrics to six decimal places; this is not a byte-identity verification of upstream source. Do not label development tests as independent final cross-testing.

## Run from the repository root
Python 3.10+, NumPy, SciPy. Use the repository environment or install dependencies with `python -m pip install numpy scipy`. The evaluator also requires pandas and PyYAML. The commands assume paired NPZ files are already generated.

```bash
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B-hybrid --config configs/algorithm/hybrid_rpm.json
python -m src.algorithm.rpm_b3.hybrid --data data/baseline --out submissions/1B-hybrid-degraded --config configs/algorithm/hybrid_rpm.json --method Hybrid_degraded
```

Use a different data folder for advanced or exchanged inputs and separate output folders for every method. The runner reads input NPZ files recursively, outputs file names matching the official scorer (meta.case/name.npz; name.npz if no case). Avoid duplicate output names. Advanced inputs should have meta.case and a declared tune/eval split; missing case is interpreted as COMMON by the official scorer.

B0, B1, B3 and B3_degraded can also be run using --method. The degraded Hybrid uses the exact existing 2 ms / 1% Gaussian RPM perturbation (seed 0).

## Evaluation
Run the official Team-01 evaluator (interface 0.2.4, pinned commit in the config) on each submission directory and its corresponding dataset folder. Use separate directories for Normal and Degraded. Do not use the degraded result for the official gyro ranking.

```bash
python -m unittest discover -s tests -p test_rpm_hybrid.py
```

Tests verify the exact cascade, output shape/metadata, finite signals even with RPM dropout, and causal prefix equivalence. No truth file is needed by the filter. Three tests passed in the uploaded branch.

See [the completed Algorithm report](../../../docs/ALGORITHM_Hybrid_Report_Completed.md), [COMMON metrics](../../../artifacts/Team1B_Common_Hybrid_Validation.csv), [self-stress metrics](../../../artifacts/Team1B_Self_Stress_Validation.csv), and [experiment instructions](../../../experiment/README.md). No data generator or website files are changed by the Hybrid implementation.
