# UAV–IMU Vibration Suppression Website

Static academic project website for Team 1B (`1B_UAV_IMU_Project`), synchronized with `src/algorithm/`, `src/data_generator/`, `artifacts/advanced19/`, and `artifacts/rpm_b3/`.

## Run

Open `index.html` (repository root) in a modern browser, or serve locally:

```bash
python -m http.server 8000
```

Data bundles are loaded from local JavaScript files (`./web/assets/data/*.js`) so the site also works under `file://`. Plotly.js and KaTeX are loaded from CDN.

## Data bundles

- `web/assets/data/artifacts_metrics.{json,js}` — compiled directly from `artifacts/advanced19/`, `artifacts/rpm_b3/`, `configs/common.yaml`, and `configs/advanced/challenge_levels.yaml`.
- `web/assets/data/manifest.{json,js}`, `checks.js`, `demo_data.js`, `baseline_reference.{json,js}`, `experiment_results.js`, `sensitivity.{json,js}`, `cross_test.{json,js}` — exported from generated datasets and validation CSVs via `tools/export_static_assets.py`.

## Notes

- `artifacts/advanced19/` is **internal advanced validation** (19 pairs, `meta.case` and `meta.group` absent; not formal COMMON ranking or blind cross-test).
- `artifacts/rpm_b3/common_q_comparison/` contains provisional exploratory Q comparison results (reconstructed from displayed notebook outputs rounded to 6 decimals).
