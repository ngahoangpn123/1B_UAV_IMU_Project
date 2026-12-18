# AI usage declaration

Teams may use AI during development, but they must verify the results and take responsibility for the submitted work.

| Date | Tool/model | Purpose | Affected part | How the team verified it |
|---|---|---|---|---|
| 2026-12-09 | ChatGPT / Claude | Assisted with baseline generator integration, trajectory YAML setup, and signal analysis scripts | `src/data_generator/`, `scripts/analysis/` | Verified with `test_physics.py` (9/9 passed), `test_trajectory_validation.py` (6/6 passed), and PSD/STFT plots |
| 2026-12-16 | ChatGPT / Gemini | Assisted with candidate algorithm prototyping (`A4_Harmonic_LMS`, `A4_Harmonic_NLMS`, RPM notch sweeps) | Branch `a4-harmonic-lms-nlms`, `experiment/` | Verified causality prefix tests, finite outputs, parameter sweeps, and official Team-01 scorer (`0.2.4`) |
| 2026-12-18 | ChatGPT / Claude | Assisted with Hybrid RPM + LPF implementation, local evaluator adapter, advanced generator extensions, and static web scaffolding | `src/algorithm/rpm_b3/`, `src/evaluator/`, `src/data_generator/extensions/`, `index.html` | Verified via `test_rpm_hybrid.py`, `test_local_evaluator.py`, COMMON & Advanced19 scorer CSVs |
| 2026-12-18 | Gemini | Assisted with repository documentation cleanup (`README.md`, `docs/usage.md`, `GROUP_INFO.md`, logs) and privacy audit | `README.md`, `docs/usage.md`, `GROUP_INFO.md`, `logs/` | Cross-checked all paths, commands, and member details directly against repository contents on `main` |

## Team declaration

The team confirms that all submitted source code, data, results, and reasoning have been checked, understood, and can be explained during the presentation and individual questioning.

Team representative: Phan Đăng Đức Quang
Last updated: 2026-12-18
