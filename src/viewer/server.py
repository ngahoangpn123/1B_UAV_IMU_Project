"""Web viewer for datasets made by the common data generator.

    python3 -m src.viewer.server                  # open http://<this-PC-IP>:8050 from any device on the LAN
    python3 -m src.viewer.server --port 9000
    python3 -m src.viewer.server --host 127.0.0.1 # this PC only

A small standard-library HTTP server: it loads .npz files (uploaded from the browser or taken
from data/baseline/), does the numerical work (downsampling, Welch PSD, spectrogram, statistics)
with numpy/scipy and returns JSON. The page (static/) draws the charts with Plotly.js, served
from the local `plotly` package, so no internet connection is needed.
"""
import argparse
import hashlib
import io
import json
import socket
import sys
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
from scipy.signal import spectrogram, welch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.data_generator.rotation import euler_from_quat  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
DATA_DIR = ROOT / "data" / "baseline"
MAX_UPLOAD = 300 * 1024 * 1024          # bytes
MAX_POINTS = 4000                       # points per trace after min-max downsampling
SENSORS = ("gyro", "acc")
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml"}

_store = OrderedDict()                  # id -> dict of arrays (+ "_name")
_spec_cache = {}
_lock = threading.Lock()


# ------------------------------------------------------------------ data store
def _put(raw: bytes, name: str):
    key = hashlib.sha1(raw).hexdigest()[:16]
    with _lock:
        if key not in _store:
            with np.load(io.BytesIO(raw), allow_pickle=False) as d:
                arrs = {k: d[k] for k in d.files}
            arrs["_name"] = name
            _store[key] = arrs
            while len(_store) > 8:
                old, _ = _store.popitem(last=False)
                for k in [k for k in _spec_cache if k[0] == old]:
                    del _spec_cache[k]
        _store.move_to_end(key)
        return key, _store[key]


def _kind(arrs):
    return "input" if "gyro_meas" in arrs else "truth" if "gyro_true" in arrs else None


def _get(key, required=True):
    if not key:
        if required:
            raise ValueError("no dataset loaded")
        return None
    with _lock:
        if key not in _store:
            raise ValueError("dataset expired, please load the file again")
        return _store[key]


# ------------------------------------------------------------------ numerics
def minmax(t, y, n=MAX_POINTS):
    """Keep the min and max of each bucket so the vibration envelope survives downsampling."""
    N = len(t)
    if N <= n:
        return t, y
    b = n // 2
    w = N // b
    blocks = y[: b * w].reshape(b, w)
    lo = blocks.argmin(axis=1) + np.arange(b) * w
    hi = blocks.argmax(axis=1) + np.arange(b) * w
    idx = np.sort(np.concatenate([lo, hi, [N - 1]]))
    return t[idx], y[idx]


def series(t, y, n=MAX_POINTS, digits=6):
    tt, yy = minmax(t, y, n)
    return {"t": np.round(tt, 5).tolist(), "y": np.round(yy, digits).tolist()}


def rms(x):
    return np.sqrt(np.mean(np.square(x), axis=0))


def window(t, q):
    t0 = float(q.get("t0", t[0]))
    t1 = float(q.get("t1", t[-1]))
    m = (t >= min(t0, t1)) & (t <= max(t0, t1))
    if m.sum() < 2:
        raise ValueError("time window contains fewer than 2 samples")
    return m


# ------------------------------------------------------------------ API
def api_local(q):
    out = []
    for p in sorted(DATA_DIR.glob("*_input.npz")):
        name = p.name[: -len("_input.npz")]
        tp = p.with_name(f"{name}_truth.npz")
        out.append({"name": name, "has_truth": tp.exists(),
                    "size_mb": round((p.stat().st_size + (tp.stat().st_size if tp.exists() else 0)) / 1e6, 1)})
    return {"datasets": out}


def api_open(q):
    name = q["name"]
    if "/" in name or "\\" in name or name.startswith("."):
        raise ValueError("invalid dataset name")
    ip = DATA_DIR / f"{name}_input.npz"
    if not ip.exists():
        raise ValueError(f"{ip.name} not found in data/baseline")
    inp, _ = _put(ip.read_bytes(), ip.name)
    tp = DATA_DIR / f"{name}_truth.npz"
    tru = _put(tp.read_bytes(), tp.name)[0] if tp.exists() else None
    return {"input": inp, "truth": tru, "name": name}


def api_overview(q):
    inp = _get(q.get("input"))
    tru = _get(q.get("truth"), required=False)
    meta = json.loads(str(inp["meta"]))
    t = inp["t"]
    warnings = []
    if tru is not None:
        if len(tru["t"]) != len(t):
            warnings.append("The truth file does not match the input file (different length); it is ignored.")
            tru = None
        elif json.loads(str(tru["meta"])).get("seed") != meta.get("seed"):
            warnings.append("Seed differs between input and truth file: they may come from different runs.")
    segments = []
    if tru is not None:
        seg = tru["seg_id"]
        for i, nm in enumerate(str(s) for s in tru["seg_names"]):
            idx = np.flatnonzero(seg == i)
            if len(idx):
                segments.append({"index": i, "type": nm.split(":", 1)[1], "t0": float(t[idx[0]]),
                                 "t1": float(t[idx[-1]])})
    arrays = [{"key": k, "file": "input", "shape": list(v.shape), "dtype": str(v.dtype)}
              for k, v in inp.items() if not k.startswith("_") and k != "meta"]
    if tru is not None:
        arrays += [{"key": k, "file": "truth", "shape": list(v.shape), "dtype": str(v.dtype)}
                   for k, v in tru.items() if not k.startswith("_") and k != "meta"]
    return {"meta": meta, "t0": float(t[0]), "t1": float(t[-1]), "has_truth": tru is not None,
            "input_name": inp["_name"], "truth_name": tru["_name"] if tru is not None else None,
            "segments": segments, "arrays": arrays, "warnings": warnings}


def api_flight(q):
    inp, tru = _get(q.get("input")), _get(q.get("truth"))
    t = inp["t"]
    p, pr = tru["p"], tru["p_ref"]
    k = max(1, len(t) // 3000)
    eul = euler_from_quat(tru["q"])
    eul[:, 2] = np.unwrap(eul[:, 2])                    # continuous yaw, no +-180 deg jumps
    eul = np.degrees(eul)
    return {
        "path": {"t": np.round(t[::k], 3).tolist(), "p": np.round(p[::k], 4).tolist(),
                 "p_ref": np.round(pr[::k], 4).tolist()},
        "pos": [series(t, p[:, i], 3000) for i in range(3)],
        "pos_ref": [series(t, pr[:, i], 3000) for i in range(3)],
        "att": [series(t, eul[:, i], 3000, 3) for i in range(3)],
        "speed": series(t, np.linalg.norm(tru["v"], axis=1), 3000),
        "err_cm": series(t, 100 * np.linalg.norm(p - pr, axis=1), 3000),
    }


def api_motors(q):
    inp = _get(q.get("input"))
    t, hz = inp["t"], inp["motor_speed"] / (2 * np.pi)
    meta = json.loads(str(inp["meta"]))
    return {"motors": [series(t, hz[:, i]) for i in range(4)],
            "hover_hz": meta["common"]["drone"]["hover_rotor_hz"],
            "stats": {"min": hz.min(0).round(2).tolist(), "mean": hz.mean(0).round(2).tolist(),
                      "max": hz.max(0).round(2).tolist()}}


def api_imu(q):
    inp, tru = _get(q.get("input")), _get(q.get("truth"), required=False)
    s = q.get("sensor", "gyro")
    if s not in SENSORS:
        raise ValueError("sensor must be gyro or acc")
    t = inp["t"]
    m = window(t, q)
    comps = {"meas": inp[f"{s}_meas"]}
    if tru is not None:
        comps.update(true=tru[f"{s}_true"], vib=tru[f"{s}_vib"], noise=tru[f"{s}_noise"])
    axes = [{c: series(t[m], a[m, i]) for c, a in comps.items()} for i in range(3)]
    return {"axes": axes, "samples": int(m.sum()), "downsampled": bool(m.sum() > MAX_POINTS)}


def _spectrogram(key, arrs, s, ax):
    ck = (key, s, ax)
    if ck not in _spec_cache:
        t, fs = arrs["t"], float(json.loads(str(arrs["meta"]))["fs"])
        f, ts, S = spectrogram(arrs[f"{s}_meas"][:, ax], fs=fs, nperseg=1024, noverlap=768)
        ts = ts + t[0]
        step = max(1, len(ts) // 500)
        z = 10 * np.log10(S[:, ::step] + 1e-14)
        motor = np.interp(ts[::step], t, (arrs["motor_speed"] / (2 * np.pi)).mean(axis=1))
        _spec_cache[ck] = {"t": np.round(ts[::step], 3).tolist(), "f": np.round(f, 2).tolist(),
                           "z": np.round(z, 1).tolist(), "motor_hz": np.round(motor, 2).tolist(),
                           "zmin": float(np.percentile(z, 30)), "zmax": float(z.max())}
    return _spec_cache[ck]


def api_spectrum(q):
    key = q.get("input")
    inp, tru = _get(key), _get(q.get("truth"), required=False)
    s, ax = q.get("sensor", "gyro"), int(q.get("axis", 1))
    if s not in SENSORS or ax not in (0, 1, 2):
        raise ValueError("bad sensor/axis")
    t, fs = inp["t"], float(json.loads(str(inp["meta"]))["fs"])
    m = window(t, q)
    nper = int(min(int(q.get("nperseg", 2048)), m.sum()))
    out = {"fs": fs, "motor_mean_hz": float((inp["motor_speed"][m] / (2 * np.pi)).mean()),
           "nperseg": nper, "psd": {}}
    if nper >= 64:
        comps = {"meas": inp[f"{s}_meas"]}
        if tru is not None:
            comps.update(true=tru[f"{s}_true"], vib=tru[f"{s}_vib"], noise=tru[f"{s}_noise"])
        for c, a in comps.items():
            f, P = welch(a[m, ax], fs=fs, nperseg=nper)
            out["psd"][c] = {"f": np.round(f, 3).tolist(), "p": [float(f"{v:.4e}") for v in np.maximum(P, 1e-30)]}
    out["spectrogram"] = _spectrogram(key, inp, s, ax)
    return out


def api_stats(q):
    inp, tru = _get(q.get("input")), _get(q.get("truth"))
    t = inp["t"]
    m = window(t, q)
    meta = json.loads(str(inp["meta"]))
    fs, nc = float(meta["fs"]), meta["common"]["sensor_noise"]
    out = {"samples": int(m.sum()), "sensors": {}}
    for s in SENSORS:
        tr, me = tru[f"{s}_true"][m], inp[f"{s}_meas"][m]
        err = rms(me - tr)
        sd = tr.std(axis=0)
        out["sensors"][s] = {
            "true_std": sd.round(5).tolist(), "vib_rms": rms(tru[f"{s}_vib"][m]).round(5).tolist(),
            "noise_rms": rms(tru[f"{s}_noise"][m]).round(5).tolist(),
            "noise_sigma_cfg": round(nc[f"{s}_density"] * np.sqrt(fs / 2), 5),
            "err_rms": err.round(5).tolist(),
            "snr_db": (20 * np.log10(np.maximum(sd, 1e-12) / np.maximum(err, 1e-12))).round(2).tolist()}
    return out


ROUTES = {"/api/local": api_local, "/api/open": api_open, "/api/overview": api_overview,
          "/api/flight": api_flight, "/api/motors": api_motors, "/api/imu": api_imu,
          "/api/spectrum": api_spectrum, "/api/stats": api_stats}


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "UAVIMUViewer/1.0"

    def log_message(self, fmt, *args):            # quieter console: only errors
        if args and str(args[1])[0] in "45":
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body: bytes, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if ctype.startswith("application/json") else "max-age=300")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, separators=(",", ":")).encode(), "application/json")

    def _file(self, path: Path):
        if not path.is_file():
            return self._json({"error": "not found"}, 404)
        self._send(200, path.read_bytes(), CONTENT_TYPES.get(path.suffix, "application/octet-stream"))

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ROUTES:
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                return self._json(ROUTES[url.path](q))
            except (KeyError, ValueError) as e:
                return self._json({"error": str(e)}, 400)
        if url.path in ("/", "/index.html"):
            return self._file(STATIC / "index.html")
        if url.path == "/vendor/plotly.min.js":
            try:
                import plotly
            except ImportError:
                return self._json({"error": "pip install plotly (provides plotly.min.js)"}, 500)
            return self._file(Path(plotly.__file__).parent / "package_data" / "plotly.min.js")
        if url.path.startswith("/static/"):
            p = (STATIC / url.path[len("/static/"):]).resolve()
            if STATIC.resolve() in p.parents:          # no path traversal
                return self._file(p)
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/upload":
            return self._json({"error": "not found"}, 404)
        n = int(self.headers.get("Content-Length", 0))
        if not 0 < n <= MAX_UPLOAD:
            return self._json({"error": f"file must be 1 B - {MAX_UPLOAD // 2**20} MB"}, 400)
        raw = self.rfile.read(n)
        name = Path(self.headers.get("X-Filename", "upload.npz")).name
        try:
            key, arrs = _put(raw, name)
        except Exception:                               # not a valid .npz
            return self._json({"error": f"{name}: not a valid .npz file"}, 400)
        kind = _kind(arrs)
        if kind is None:
            return self._json({"error": f"{name}: not a file produced by the data generator"}, 400)
        return self._json({"id": key, "kind": kind, "name": name})


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))           # no packet is sent
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = whole LAN (default), 127.0.0.1 = this PC only")
    ap.add_argument("--port", type=int, default=8050)
    a = ap.parse_args()
    httpd = ThreadingHTTPServer((a.host, a.port), Handler)
    print("UAV IMU data viewer", flush=True)
    print(f"  this PC : http://localhost:{a.port}")
    if a.host in ("0.0.0.0", ""):
        print(f"  LAN     : http://{lan_ip()}:{a.port}   (other devices on the same network)")
    print("  Ctrl+C to stop", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
