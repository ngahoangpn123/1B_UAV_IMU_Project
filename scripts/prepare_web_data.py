"""Generate web data for index.html. Run from the repo root:  python scripts/prepare_web_data.py
Reads : artifacts/experiments/evaluation_all/metrics_all.csv, configs/common.yaml, PNG figures
Writes: assets/data/{metrics_all.json, metrics_all.js, common_config.js, figures.js}, assets/figures/*.png
"""
import csv, json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, FIG = ROOT / "assets/data", ROOT / "assets/figures"
DATA.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)

def num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in v and "e" not in v.lower() else f
    except (ValueError, TypeError):
        return v

# metrics: CSV -> JSON (for fetch) and JS (for file://)
csv_path = ROOT / "artifacts/experiments/evaluation_all/metrics_all.csv"
if csv_path.exists():
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = [{k: num(v) for k, v in r.items()} for r in csv.DictReader(f)]
    (DATA / "metrics_all.json").write_text(json.dumps(rows), encoding="utf-8")
    (DATA / "metrics_all.js").write_text("window.METRICS_ALL=" + json.dumps(rows) + ";", encoding="utf-8")
    print(f"metrics: {len(rows)} rows")
else:
    print("MISSING", csv_path)

# config: YAML -> JS object
yaml_path = ROOT / "configs/common.yaml"
if yaml_path.exists():
    try:
        import yaml
        cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    except ImportError:
        cfg = {"raw_yaml": yaml_path.read_text(encoding="utf-8")}
        print("pyyaml not installed (pip install pyyaml); embedded raw text instead")
    (DATA / "common_config.js").write_text("window.COMMON_CONFIG=" + json.dumps(cfg, default=str, indent=1) + ";", encoding="utf-8")
    print("config written")
else:
    print("MISSING", yaml_path)

# figures: copy PNGs and list them
names = []
for src in [ROOT / "artifacts/figures", ROOT / "artifacts/experiments/r2_1"]:
    for p in sorted(src.glob("*.png")) if src.exists() else []:
        shutil.copy2(p, FIG / p.name); names.append(p.name)
(DATA / "figures.js").write_text("window.FIGURE_LIST=" + json.dumps(names) + ";", encoding="utf-8")
print(f"figures: {len(names)} copied")
