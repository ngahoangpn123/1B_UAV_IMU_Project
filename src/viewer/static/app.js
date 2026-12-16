/* UAV IMU Data Viewer: front-end. Data comes from the Python server (server.py) as JSON. */
"use strict";

const AX = ["x", "y", "z"];
const AX_COL = ["#2563eb", "#dc2626", "#16a34a"];
const MOTOR_COL = ["#2563eb", "#dc2626", "#16a34a", "#9333ea"];
const COMP = {
  meas:  { label: "measured",        color: "#9ca3af", width: 1.0 },
  true:  { label: "true",            color: "#2563eb", width: 2.2 },
  vib:   { label: "motor vibration", color: "#7c3aed", width: 1.0 },
  noise: { label: "white noise",     color: "#16a34a", width: 1.0 },
};
const SENS = { gyro: { label: "Gyroscope", unit: "rad/s" }, acc: { label: "Accelerometer", unit: "m/s²" } };
const SEG_COL = { hover: "#e2e8f0", goto: "#bfdbfe", waypoints: "#c7d2fe", circle: "#bbf7d0", figure8: "#fde68a",
                  yaw_spin: "#fbcfe8", random: "#fed7aa", from_csv: "#ddd6fe" };
const PCFG = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] };
const FONT = { family: getComputedStyle(document.body).getPropertyValue("--font") || "system-ui", size: 12, color: "#1f2937" };

const S = {
  input: null, truth: null, ov: null, win: null, tab: "overview", dirty: new Set(),
  imu: { sensor: "gyro", axes: [0, 1, 2], comps: ["meas", "true"] },
  sp: { sensor: "gyro", axis: 1, nperseg: 2048 },
  suppress: false, req: {},
};
const $ = (id) => document.getElementById(id);

/* ---------------------------------------------------------------- helpers */
async function api(path, params = {}) {
  const u = new URL(path, location.origin);
  Object.entries(params).forEach(([k, v]) => v !== null && v !== undefined && u.searchParams.set(k, v));
  const r = await fetch(u);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const ids = () => ({ input: S.input, truth: S.truth || "" });
const winParams = () => ({ t0: S.win[0], t1: S.win[1] });

function fmt(v, d = 3) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e5)) return v.toExponential(2);
  return Number(v.toFixed(d)).toString();
}
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

function table(headers, rows, numCols = []) {
  const th = headers.map((h, i) => `<th class="${numCols.includes(i) ? "num" : ""}">${h}</th>`).join("");
  const tr = rows.map((r) => "<tr>" + r.map((c, i) => `<td class="${numCols.includes(i) ? "num" : ""}">${c}</td>`).join("") + "</tr>").join("");
  return `<table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table>`;
}

function layout(extra = {}) {
  const base = {
    font: FONT, paper_bgcolor: "#fff", plot_bgcolor: "#fff", hovermode: "x unified",
    margin: { l: 70, r: 24, t: 36, b: 48 },
    legend: { orientation: "h", x: 0, y: 1.0, yanchor: "bottom", font: { size: 12 } },
    hoverlabel: { font: { family: FONT.family, size: 12 } },
  };
  return Object.assign(base, extra);
}
const axisStyle = (extra = {}) => Object.assign({ gridcolor: "#eef1f5", zerolinecolor: "#d7dce5", linecolor: "#cfd6e4",
  ticks: "outside", tickcolor: "#cfd6e4", automargin: true }, extra);

/* rows of stacked y-axes sharing one x-axis */
function stackedAxes(n, titles, gap = 0.06) {
  const h = (1 - gap * (n - 1)) / n;
  const lay = {};
  for (let i = 0; i < n; i++) {
    const top = 1 - i * (h + gap);
    lay[i === 0 ? "yaxis" : `yaxis${i + 1}`] = axisStyle({ domain: [top - h, top], anchor: "x",
      title: { text: titles[i], standoff: 8, font: { size: 12 } } });
  }
  lay.xaxis = axisStyle({ anchor: n === 1 ? "y" : `y${n}`, title: { text: "time [s]" } });
  return lay;
}
const yref = (i) => (i === 0 ? "y" : `y${i + 1}`);

function segmentShapes() {
  return (S.ov?.segments || []).filter((s) => s.index % 2 === 1).map((s) => ({
    type: "rect", xref: "x", yref: "paper", x0: s.t0, x1: s.t1, y0: 0, y1: 1,
    fillcolor: "rgba(148,163,184,0.13)", line: { width: 0 }, layer: "below" }));
}
function windowShape(color = "#0f172a") {
  return { type: "rect", xref: "x", yref: "paper", x0: S.win[0], x1: S.win[1], y0: 0, y1: 1,
           fillcolor: "rgba(0,0,0,0)", line: { width: 1.5, color, dash: "dot" }, layer: "above" };
}
const isFullWindow = () => S.win && S.ov && S.win[0] <= S.ov.t0 + 1e-9 && S.win[1] >= S.ov.t1 - 1e-9;

async function draw(el, data, lay) {
  S.suppress = true;
  try { await Plotly.react(el, data, lay, PCFG); } finally { setTimeout(() => (S.suppress = false), 0); }
}

/* ---------------------------------------------------------------- YAML-ish formatting */
function flow(v) {
  if (Array.isArray(v)) return "[" + v.map(flow).join(", ") + "]";
  if (v && typeof v === "object") return "{" + Object.entries(v).map(([k, x]) => `${k}: ${flow(x)}`).join(", ") + "}";
  return String(v);
}
function toYaml(obj, ind = "") {
  let out = "";
  for (const [k, v] of Object.entries(obj)) {
    if (Array.isArray(v) && v.some((x) => x && typeof x === "object")) {
      out += `${ind}${k}:\n` + v.map((x) => `${ind}  - ${flow(x)}\n`).join("");
    } else if (v && typeof v === "object" && !Array.isArray(v)) {
      out += `${ind}${k}:\n` + toYaml(v, ind + "  ");
    } else {
      out += `${ind}${k}: ${flow(v)}\n`;
    }
  }
  return out;
}

/* ---------------------------------------------------------------- loading */
function setStatus(msg, cls = "") { const el = $("load-status"); el.textContent = msg; el.className = "status " + cls; }

async function refreshLocal() {
  try {
    const { datasets } = await api("/api/local");
    const sel = $("local-select");
    sel.innerHTML = `<option value="">${datasets.length ? "Select a dataset…" : "data/baseline is empty"}</option>` +
      datasets.map((d) => `<option value="${esc(d.name)}">${esc(d.name)}${d.has_truth ? "" : " (no truth)"} · ${d.size_mb} MB</option>`).join("");
  } catch (e) { setStatus(e.message, "error"); }
}

async function openLocal(name) {
  if (!name) return;
  setStatus(`Loading ${name}…`);
  try {
    const r = await api("/api/open", { name });
    S.input = r.input; S.truth = r.truth;
    history.replaceState(null, "", `?file=${encodeURIComponent(name)}`);
    await loadDataset();
  } catch (e) { setStatus(e.message, "error"); }
}

async function uploadFiles(files) {
  if (!files.length) return;
  let newInput = null, newTruth = null;
  for (const f of files) {
    setStatus(`Uploading ${f.name} (${(f.size / 1e6).toFixed(1)} MB)…`);
    try {
      const r = await fetch("/api/upload", { method: "POST", headers: { "X-Filename": f.name }, body: f });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error);
      if (j.kind === "input") newInput = j.id; else newTruth = j.id;
    } catch (e) { setStatus(e.message, "error"); return; }
  }
  if (newInput) { S.input = newInput; S.truth = newTruth; }
  else if (newTruth) {
    if (!S.input) { setStatus("That was a _truth file. Please also load the matching _input file.", "error"); return; }
    S.truth = newTruth;
  }
  history.replaceState(null, "", location.pathname);
  $("local-select").value = "";
  await loadDataset();
}

async function loadDataset() {
  try {
    S.ov = await api("/api/overview", ids());
  } catch (e) { setStatus(e.message, "error"); return; }
  if (!S.ov.has_truth) S.truth = null;
  const ov = S.ov;
  setStatus(`Loaded ${ov.input_name}${ov.truth_name ? " + " + ov.truth_name : " (no truth file)"}`, "ok");
  $("file-label").textContent = `${ov.meta.name || ov.input_name} · seed ${ov.meta.seed} · ${fmt(ov.t1 - ov.t0, 2)} s`;
  const warns = [...ov.warnings];
  if (!ov.has_truth) warns.push("No <code>_truth.npz</code> loaded: only measured signals, motors and spectrum are available.");
  $("warn-panel").hidden = !warns.length;
  $("warn-panel").innerHTML = warns.map((w) => `<div>⚠ ${w}</div>`).join("");
  document.querySelectorAll(".needs-truth").forEach((el) => (el.hidden = ov.has_truth));
  ["win-t0", "win-t1", "win-apply", "win-full", "win-short"].forEach((id) => ($(id).disabled = false));
  $("empty").hidden = true;
  // components that need the truth file
  document.querySelectorAll("#imu-comps input").forEach((cb) => {
    const need = cb.value !== "meas";
    cb.disabled = need && !ov.has_truth;
    cb.parentElement.classList.toggle("disabled", cb.disabled);
  });
  S.win = [ov.t0, ov.t1];
  syncWindowInputs();
  renderTimeline();
  S.dirty = new Set(["overview", "flight", "motors", "imu", "spectrum", "stats"]);
  showTab(S.tab);
}

/* ---------------------------------------------------------------- time window */
function syncWindowInputs() {
  $("win-t0").value = S.win[0].toFixed(3);
  $("win-t1").value = S.win[1].toFixed(3);
  $("win-t0").min = $("win-t1").min = S.ov.t0;
  $("win-t0").max = $("win-t1").max = S.ov.t1;
}

function setWindow(a, b) {
  if (!S.ov) return;
  let t0 = Math.max(S.ov.t0, Math.min(a, b)), t1 = Math.min(S.ov.t1, Math.max(a, b));
  if (t1 - t0 < 0.005) t1 = Math.min(S.ov.t1, t0 + 0.005);
  if (S.win && Math.abs(S.win[0] - t0) < 1e-6 && Math.abs(S.win[1] - t1) < 1e-6) return;
  S.win = [t0, t1];
  syncWindowInputs();
  renderTimelineWindow();
  ["imu", "spectrum", "stats", "motors"].forEach((t) => S.dirty.add(t));
  if (["imu", "spectrum", "stats", "motors"].includes(S.tab)) renderTab(S.tab);
}

function renderTimeline() {
  const segs = S.ov.segments, T0 = S.ov.t0, T = S.ov.t1 - S.ov.t0;
  $("timeline-card").hidden = !segs.length;
  $("timeline").innerHTML = segs.map((s) => {
    const left = ((s.t0 - T0) / T) * 100, width = ((s.t1 - s.t0) / T) * 100;
    return `<div class="tl-seg" data-i="${s.index}" style="left:${left}%;width:${width}%;background:${SEG_COL[s.type] || "#e5e7eb"}"
      title="#${s.index} ${s.type}: ${fmt(s.t0, 2)}–${fmt(s.t1, 2)} s">${width > 4 ? s.type : ""}</div>`;
  }).join("") + `<div class="tl-win" id="tl-win"></div>`;
  $("tl-start").textContent = `${fmt(T0, 2)} s`;
  $("tl-end").textContent = `${fmt(S.ov.t1, 2)} s`;
  document.querySelectorAll(".tl-seg").forEach((el) => el.addEventListener("click", () => {
    const s = segs.find((x) => x.index === +el.dataset.i);
    setWindow(s.t0, s.t1);
  }));
  renderTimelineWindow();
}
function renderTimelineWindow() {
  const el = $("tl-win");
  if (!el || !S.ov) return;
  const T = S.ov.t1 - S.ov.t0;
  el.style.left = `${((S.win[0] - S.ov.t0) / T) * 100}%`;
  el.style.width = `${Math.max(0.4, ((S.win[1] - S.win[0]) / T) * 100)}%`;
  el.style.display = isFullWindow() ? "none" : "block";
}

/* ---------------------------------------------------------------- tabs */
function showTab(tab) {
  S.tab = tab;
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => (p.hidden = !S.ov || p.id !== `tab-${tab}`));
  $("timeline-card").hidden = !S.ov || tab === "overview" || !(S.ov.segments || []).length;
  if (S.ov) renderTab(tab);
}

async function renderTab(tab) {
  if (!S.dirty.has(tab)) return;
  S.dirty.delete(tab);
  const token = (S.req[tab] = (S.req[tab] || 0) + 1);       // ignore stale responses
  const stale = () => S.req[tab] !== token;
  try {
    await ({ overview: renderOverview, flight: renderFlight, motors: renderMotors, imu: renderImu,
             spectrum: renderSpectrum, stats: renderStats }[tab])(stale);
  } catch (e) {
    S.dirty.add(tab);
    setStatus(e.message, "error");
  }
}

/* ---------------------------------------------------------------- Overview */
function renderOverview() {
  const { meta } = S.ov, s = meta.summary;
  const m = [["Name", meta.name || "–"], ["Version", meta.version || "–"], ["Seed", meta.seed],
             ["Sampling rate", `${fmt(meta.fs, 0)} Hz`], ["Duration", `${fmt(s.duration_s, 2)} s`],
             ["Samples", s.samples.toLocaleString("en-US")]];
  $("ov-metrics").innerHTML = m.map(([l, v]) => `<div class="metric"><div class="label">${l}</div><div class="value" title="${esc(v)}">${esc(v)}</div></div>`).join("");
  const rows = [
    ["Tracking error (RMS)", `${fmt(100 * s.tracking_err_rms_m, 2)} cm`],
    ["Tracking error (max)", `${fmt(100 * s.tracking_err_max_m, 2)} cm`],
    ["Rotor speed (min / max)", `${fmt(s.motor_hz_min, 1)} / ${fmt(s.motor_hz_max, 1)} Hz`],
    ["Peak flight speed", `${fmt(s.speed_peak, 2)} m/s`],
    ["Peak tilt angle", `${fmt(s.tilt_peak_deg, 1)}°`],
    ["Peak total thrust", `${fmt(s.thrust_peak, 2)} N`],
    ["Gyro vibration (RMS)", `${fmt(s.gyro_vib_rms, 3)} rad/s`],
    ["Accel vibration (RMS)", `${fmt(s.acc_vib_rms, 3)} m/s²`],
    ["Simulation time", `${fmt(s.sim_seconds, 1)} s`],
  ];
  $("ov-summary").innerHTML = table(["Quantity", "Value"], rows, [1]);
  $("ov-arrays").innerHTML = table(["Key", "File", "Shape", "dtype"],
    S.ov.arrays.map((a) => [`<code>${esc(a.key)}</code>`, a.file, `(${a.shape.join(", ")})`, a.dtype]));
  $("ov-traj").textContent = toYaml(meta.trajectory);
  $("ov-common").textContent = toYaml(meta.common);
}

/* ---------------------------------------------------------------- Flight */
async function renderFlight(stale) {
  if (!S.ov.has_truth) { Plotly.purge("fl-3d"); Plotly.purge("fl-series"); return; }
  const d = await api("/api/flight", ids());
  if (stale()) return;
  const P = d.path, col = (a, i) => a.map((r) => r[i]);
  await draw("fl-3d", [
    { type: "scatter3d", mode: "lines", name: "reference", x: col(P.p_ref, 0), y: col(P.p_ref, 1), z: col(P.p_ref, 2),
      line: { color: "#111827", width: 3, dash: "dash" }, hoverinfo: "skip" },
    { type: "scatter3d", mode: "lines", name: "actual flight", x: col(P.p, 0), y: col(P.p, 1), z: col(P.p, 2),
      text: P.t.map((t) => `t = ${t.toFixed(2)} s`), hovertemplate: "%{text}<br>x %{x:.2f} m, y %{y:.2f} m, z %{z:.2f} m<extra></extra>",
      line: { color: P.t, colorscale: "Viridis", width: 6, colorbar: { title: { text: "time [s]" }, len: 0.6, thickness: 14 } } },
    { type: "scatter3d", mode: "markers", name: "start", x: [P.p[0][0]], y: [P.p[0][1]], z: [P.p[0][2]],
      marker: { size: 6, color: "#16a34a" } },
  ], layout({ hovermode: "closest", margin: { l: 0, r: 0, t: 10, b: 0 },
    scene: { aspectmode: "data", xaxis: { title: { text: "x [m]" } }, yaxis: { title: { text: "y [m]" } },
             zaxis: { title: { text: "z [m]" } }, camera: { eye: { x: 1.4, y: -1.6, z: 0.9 } } } }));

  const tr = [];
  d.pos.forEach((s, i) => tr.push({ x: s.t, y: s.y, name: `position ${AX[i]}`, line: { color: AX_COL[i], width: 1.6 }, yaxis: "y" }));
  d.pos_ref.forEach((s, i) => tr.push({ x: s.t, y: s.y, name: `reference ${AX[i]}`, showlegend: false,
    line: { color: AX_COL[i], width: 1, dash: "dash" }, yaxis: "y" }));
  ["roll", "pitch", "yaw"].forEach((nm, i) => tr.push({ x: d.att[i].t, y: d.att[i].y, name: nm,
    line: { color: ["#0891b2", "#ea580c", "#4f46e5"][i], width: 1.4 }, yaxis: "y2" }));
  tr.push({ x: d.speed.t, y: d.speed.y, name: "speed", line: { color: "#f59e0b", width: 1.4 }, yaxis: "y3" });
  tr.push({ x: d.err_cm.t, y: d.err_cm.y, name: "tracking error", line: { color: "#7c2d12", width: 1.4 }, yaxis: "y4" });
  tr.forEach((t) => (t.type = "scattergl"));
  await draw("fl-series", tr, layout(Object.assign(
    stackedAxes(4, ["position [m]", "attitude [°]", "speed [m/s]", "tracking error [cm]"]),
    { shapes: segmentShapes(), margin: { l: 80, r: 24, t: 40, b: 48 } })));
}

/* ---------------------------------------------------------------- Motors */
async function renderMotors(stale) {
  const d = await api("/api/motors", { input: S.input });
  if (stale()) return;
  const tr = d.motors.map((s, i) => ({ type: "scattergl", x: s.t, y: s.y, name: `motor ${i + 1}`,
    line: { color: MOTOR_COL[i], width: 1.2 } }));
  const shapes = segmentShapes().concat([{ type: "line", xref: "paper", x0: 0, x1: 1, y0: d.hover_hz, y1: d.hover_hz,
    line: { color: "#111827", width: 1, dash: "dot" } }]);
  if (!isFullWindow()) shapes.push(windowShape());
  await draw("mo-chart", tr, layout({
    xaxis: axisStyle({ title: { text: "time [s]" } }), yaxis: axisStyle({ title: { text: "rotor speed [rev/s = Hz]" } }),
    shapes, annotations: [{ xref: "paper", x: 1, y: d.hover_hz, yanchor: "bottom", xanchor: "right", showarrow: false,
      text: `hover: ${fmt(d.hover_hz, 0)} Hz`, font: { size: 11, color: "#374151" }, bgcolor: "rgba(255,255,255,.8)" }] }));
  const names = ["front-left", "front-right", "rear-right", "rear-left"];
  $("mo-table").innerHTML = table(["Motor", "Position", "Min [Hz]", "Mean [Hz]", "Max [Hz]"],
    names.map((n, i) => [`<i class="sw" style="background:${MOTOR_COL[i]}"></i> ${i + 1}`, n,
      fmt(d.stats.min[i], 1), fmt(d.stats.mean[i], 1), fmt(d.stats.max[i], 1)]), [2, 3, 4]);
}

/* ---------------------------------------------------------------- IMU */
async function renderImu(stale) {
  const { sensor, axes, comps } = S.imu;
  const unit = SENS[sensor].unit;
  $("imu-title").textContent = `${SENS[sensor].label} · t = ${fmt(S.win[0], 3)}–${fmt(S.win[1], 3)} s`;
  if (!axes.length || !comps.length) { Plotly.purge("imu-chart"); $("imu-note").textContent = "Select at least one axis and one component."; return; }
  const d = await api("/api/imu", Object.assign(ids(), winParams(), { sensor }));
  if (stale()) return;
  const tr = [];
  axes.forEach((ai, r) => comps.filter((c) => d.axes[ai][c]).forEach((c) => {
    const s = d.axes[ai][c];
    tr.push({ type: "scattergl", x: s.t, y: s.y, name: COMP[c].label, legendgroup: c, showlegend: r === 0,
      line: { color: COMP[c].color, width: COMP[c].width }, yaxis: yref(r) });
  }));
  const lay = layout(Object.assign(stackedAxes(axes.length, axes.map((a) => `${AX[a]} [${unit}]`), 0.07),
    { shapes: segmentShapes() }));
  lay.xaxis.range = [S.win[0], S.win[1]];
  const el = $("imu-chart");
  el.style.height = `${Math.max(320, 230 * axes.length + 90)}px`;
  await draw(el, tr, lay);
  if (!el.dataset.bound) {
    el.dataset.bound = "1";
    el.on("plotly_relayout", (ev) => {
      if (S.suppress) return;
      if (ev["xaxis.range[0]"] !== undefined) setWindow(+ev["xaxis.range[0]"], +ev["xaxis.range[1]"]);
      else if (ev["xaxis.autorange"]) setWindow(S.ov.t0, S.ov.t1);
    });
  }
  $("imu-note").textContent = d.downsampled
    ? `${d.samples.toLocaleString("en-US")} samples in the window, drawn as min/max envelope (${(4000).toLocaleString("en-US")} points per trace). Zoom in to see every sample.`
    : `${d.samples.toLocaleString("en-US")} samples, all drawn.`;
}

/* ---------------------------------------------------------------- Spectrum */
async function renderSpectrum(stale) {
  const { sensor, axis, nperseg } = S.sp;
  const lab = `${SENS[sensor].label} ${AX[axis]}`, unit = SENS[sensor].unit;
  const d = await api("/api/spectrum", Object.assign(ids(), winParams(), { sensor, axis, nperseg }));
  if (stale()) return;
  $("sp-motor").textContent = `${fmt(d.motor_mean_hz, 1)} Hz`;
  $("sp-psd-title").textContent = `Power spectral density · ${lab} · t = ${fmt(S.win[0], 2)}–${fmt(S.win[1], 2)} s`;
  $("sp-spec-title").textContent = `Spectrogram of measured ${lab} (whole file)`;
  const comps = Object.keys(d.psd);
  if (!comps.length) {
    Plotly.purge("sp-psd");
    $("sp-note").textContent = "The time window is too short for a spectrum (needs at least 64 samples ≈ 0.03 s).";
  } else {
    const tr = comps.map((c) => ({ type: "scatter", x: d.psd[c].f, y: d.psd[c].p, name: COMP[c].label,
      line: { color: COMP[c].color, width: c === "true" ? 1.8 : 1.2 }, visible: ["meas", "true"].includes(c) ? true : "legendonly" }));
    const shapes = [1, 2, 3].map((k) => ({ type: "line", xref: "x", yref: "paper", x0: k * d.motor_mean_hz, x1: k * d.motor_mean_hz,
      y0: 0, y1: 1, line: { color: "#111827", width: 1, dash: "dot" } }));
    const ann = [1, 2, 3].map((k) => ({ xref: "x", yref: "paper", x: k * d.motor_mean_hz, y: 1, yanchor: "bottom",
      showarrow: false, text: `${k}×`, font: { size: 11, color: "#374151" } }));
    await draw("sp-psd", tr, layout({ hovermode: "x unified", shapes, annotations: ann,
      legend: { orientation: "h", x: 1, xanchor: "right", y: 1.0, yanchor: "bottom" },
      xaxis: axisStyle({ title: { text: "frequency [Hz]" }, range: [0, d.fs / 2] }),
      yaxis: axisStyle({ title: { text: `PSD [(${unit})²/Hz]` }, type: "log", exponentformat: "power" }) }));
    $("sp-note").textContent = `Welch: nperseg = ${d.nperseg} samples → frequency resolution ${fmt(d.fs / d.nperseg, 2)} Hz.`;
  }
  const sg = d.spectrogram;
  const lines = [1, 2, 3].map((k) => ({ type: "scatter", mode: "lines", x: sg.t, y: sg.motor_hz.map((v) => k * v),
    name: `${k} × rotor speed`, showlegend: k === 1, line: { color: "#ffffff", width: 1.2, dash: "dash" }, hoverinfo: "skip" }));
  await draw("sp-spec", [{ type: "heatmap", x: sg.t, y: sg.f, z: sg.z, colorscale: "Viridis", zmin: sg.zmin, zmax: sg.zmax,
      colorbar: { title: { text: "dB" }, thickness: 14 }, hovertemplate: "t %{x:.2f} s<br>f %{y:.0f} Hz<br>%{z:.1f} dB<extra></extra>" },
    ...lines],
    layout({ hovermode: "closest", legend: { orientation: "h", x: 0, y: 1.0, yanchor: "bottom" },
      shapes: isFullWindow() ? [] : [windowShape("#ffffff")],
      xaxis: axisStyle({ title: { text: "time [s]" }, range: [sg.t[0], sg.t[sg.t.length - 1]] }),
      yaxis: axisStyle({ title: { text: "frequency [Hz]" }, range: [0, d.fs / 2] }) }));
}

/* ---------------------------------------------------------------- Statistics */
async function renderStats(stale) {
  if (!S.ov.has_truth) { $("st-tables").innerHTML = ""; return; }
  const d = await api("/api/stats", Object.assign(ids(), winParams()));
  if (stale()) return;
  $("st-title").textContent = `Noise statistics · t = ${fmt(S.win[0], 2)}–${fmt(S.win[1], 2)} s (${d.samples.toLocaleString("en-US")} samples)`;
  $("st-tables").innerHTML = Object.entries(d.sensors).map(([s, v]) => {
    const u = SENS[s].unit;
    const rows = AX.map((a, i) => [a, fmt(v.true_std[i], 4), fmt(v.vib_rms[i], 4), fmt(v.noise_rms[i], 4),
      fmt(v.noise_sigma_cfg, 4), fmt(v.err_rms[i], 4), fmt(v.snr_db[i], 1)]);
    return `<div class="table-title">${SENS[s].label} [${u}]</div>` + table(
      ["Axis", "True signal std", "Vibration RMS", "White-noise RMS", "Configured σ", "RMS(measured − true)", "SNR [dB]"],
      rows, [1, 2, 3, 4, 5, 6]);
  }).join("");
}

/* ---------------------------------------------------------------- wiring */
function segControl(id, onChange) {
  document.querySelectorAll(`#${id} button`).forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(`#${id} button`).forEach((x) => x.classList.toggle("active", x === b));
    onChange(b.dataset.v);
  }));
}

function init() {
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
  const drop = $("drop"), fi = $("file-input");
  fi.addEventListener("change", () => { uploadFiles([...fi.files]); fi.value = ""; });
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); uploadFiles([...e.dataTransfer.files]); });
  $("local-select").addEventListener("change", (e) => openLocal(e.target.value));

  $("win-apply").addEventListener("click", () => setWindow(+$("win-t0").value, +$("win-t1").value));
  $("win-full").addEventListener("click", () => setWindow(S.ov.t0, S.ov.t1));
  $("win-short").addEventListener("click", () => { const a = +$("win-t0").value; setWindow(a, a + 0.3); });
  ["win-t0", "win-t1"].forEach((id) => $(id).addEventListener("keydown", (e) => e.key === "Enter" && $("win-apply").click()));

  const rerender = (tab) => { S.dirty.add(tab); if (S.tab === tab) renderTab(tab); };
  segControl("imu-sensor", (v) => { S.imu.sensor = v; rerender("imu"); });
  document.querySelectorAll("#imu-axes input").forEach((cb) => cb.addEventListener("change", () => {
    S.imu.axes = [...document.querySelectorAll("#imu-axes input:checked")].map((x) => +x.value); rerender("imu"); }));
  document.querySelectorAll("#imu-comps input").forEach((cb) => cb.addEventListener("change", () => {
    S.imu.comps = [...document.querySelectorAll("#imu-comps input:checked")].map((x) => x.value); rerender("imu"); }));
  segControl("sp-sensor", (v) => { S.sp.sensor = v; rerender("spectrum"); });
  segControl("sp-axis", (v) => { S.sp.axis = +v; rerender("spectrum"); });
  $("sp-nperseg").addEventListener("change", (e) => { S.sp.nperseg = +e.target.value; rerender("spectrum"); });

  refreshLocal().then(() => {
    const f = new URLSearchParams(location.search).get("file");
    if (f) { $("local-select").value = f; openLocal(f); }
  });
}

if (typeof Plotly === "undefined") {
  document.addEventListener("DOMContentLoaded", () => setStatus("Plotly.js failed to load (is the 'plotly' package installed?)", "error"));
} else {
  init();
}
