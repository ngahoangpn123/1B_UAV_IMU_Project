# UAV–IMU Vibration Suppression Website

Static academic project website for the UAV-IMU vibration suppression project.

## Run

Open `index.html` in a modern browser. The data preview is loaded from local JavaScript bundles so the site can be opened through `file://` without a backend.

Plotly.js and KaTeX are loaded from CDN, so charts and rendered mathematics require an internet connection unless you replace the CDN references with local library files.

## Deploy

Upload the complete folder to GitHub Pages, Netlify, or another static host. Local paths use `./assets/...` and `./docs/...` to support deployment under a repository subpath.

## Current data status

- The 15 datasets are synthetic examples generated only to exercise the website.
- The NPZ downloads are synthetic and are not measurements from real UAV hardware.
- `generator_checks.csv` uses `DEMO` status; it is not a real PASS/FAIL report.
- COMMON B0/B1 reference values are copied from the supplied shared evaluation-kit document. The website applies the Interface 0.2.4 M2 skip rule for hover.
- Team / member / supervisor details and poster link are intentionally blank.
- RPM Dynamic Notch default parameters are intentionally blank.

## Regenerate sample data

```bash
pip install numpy scipy
python tools/build_demo_data.py
```
