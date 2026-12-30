(function () {
  'use strict';

  let manifest = window.UAV_MANIFEST || { datasets: [], scenarios: [], profiles: [] };
  let checks = window.UAV_CHECKS || [];
  let demo = window.UAV_DEMO || { datasets: {} };
  let baseline = window.UAV_BASELINE || { datasets: [] };
  let experiments = window.UAV_EXPERIMENTS || { common: [], stress: [], advanced: [] };
  let sensitivity = window.UAV_SENSITIVITY || [];
  let artifactsMetrics = window.UAV_ARTIFACTS_METRICS || null;

  let checkById = new Map(checks.map(x => [x.dataset, x]));
  let dataById = demo.datasets || {};
  let selectedDataset = manifest.datasets[0]?.id || Object.keys(dataById)[0] || '';
  let motorUnit = 'Hz';
  let crossVariant = 'all';
  let metricsVariant = 'all';
  let levelPresetProfiles = null;

  const plotIds = [
    'trajectory-chart', 'motor-chart', 'gyro-chart', 'acc-chart', 'profile-compare-chart',
    'sandbox-response', 'sandbox-time', 'sandbox-psd',
    'result-time-chart', 'result-psd-chart', 'result-gate-chart', 'result-heatmap-chart'
  ];
  const plotConfig = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ['lasso2d', 'select2d', 'toImage'] };
  const baseLayout = {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: 'Inter, sans-serif', size: 10, color: '#75869b' },
    margin: { l: 48, r: 16, t: 14, b: 42 },
    xaxis: { gridcolor: '#edf1f5', zerolinecolor: '#e6edf4', linecolor: '#e6edf4', ticks: 'outside', tickfont: { size: 9 } },
    yaxis: { gridcolor: '#edf1f5', zerolinecolor: '#e6edf4', linecolor: '#e6edf4', ticks: 'outside', tickfont: { size: 9 } },
    legend: { orientation: 'h', y: 1.13, x: 0, font: { size: 9 } },
    hovermode: 'x unified'
  };
  const colors = {
    blue: '#3477c5',
    teal: '#159b8a',
    amber: '#d39a43',
    violet: '#8374c6',
    red: '#c66565',
    slate: '#8194aa',
    green: '#30936b'
  };

  function el(id) { return document.getElementById(id); }
  const IS_ROOT_PAGE = Boolean(document.querySelector('link[href*="web/assets/css/styles.css"]'));
  function assetUrl(path) {
    if (!path) return path;
    if (IS_ROOT_PAGE && path.startsWith('./assets/')) return './web/' + path.slice(2);
    if (!IS_ROOT_PAGE && path.startsWith('./artifacts/')) return '../' + path.slice(2);
    return path;
  }
  function safeNumber(v, digits = 3) {
    if (v === null || v === undefined || v === '') return '—';
    const n = Number(v);
    return Number.isFinite(n) ? n.toFixed(digits) : '—';
  }
  function current() { return dataById[selectedDataset] || null; }
  function toast(msg) {
    const node = el('toast');
    if (!node) return;
    node.textContent = msg;
    node.classList.add('show');
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => node.classList.remove('show'), 2200);
  }
  function csvEscape(v) {
    const s = String(v ?? '');
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function downloadBlob(name, content, type = 'text/plain;charset=utf-8') {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 500);
  }
  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }
  function plot(id, traces, layout = {}) {
    const node = el(id);
    if (!node || !window.Plotly) return;
    node.querySelectorAll('.empty-state').forEach(e => e.remove());
    node.classList.remove('empty-plot');
    Plotly.react(node, traces, { ...baseLayout, ...layout }, plotConfig);
  }
  function emptyPlot(id, message) {
    const node = el(id);
    if (!node) return;
    if (window.Plotly) { try { Plotly.purge(node); } catch (_) {} }
    node.innerHTML = '<div class="empty-state"></div>';
    node.firstElementChild.textContent = message;
    node.classList.add('empty-plot');
  }
  function resizePlots() {
    if (!window.Plotly) return;
    plotIds.forEach(id => {
      const node = el(id);
      if (node && node.data) { try { Plotly.Plots.resize(node); } catch (_) {} }
    });
  }
  function activateTab(id) {
    document.querySelectorAll('.tab-button').forEach(btn => {
      const active = btn.dataset.tab === id;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    document.querySelectorAll('.tab-panel').forEach(p => {
      const active = p.id === 'panel-' + id;
      p.classList.toggle('active', active);
      p.hidden = !active;
    });
    try { history.replaceState(null, '', '#' + id); } catch (_) {}
    setTimeout(() => {
      resizePlots();
      if (id === 'generator') renderGeneratorPlots();
      if (id === 'results') renderResults();
    }, 100);
  }

  document.querySelectorAll('.tab-button').forEach(btn => btn.addEventListener('click', () => activateTab(btn.dataset.tab)));
  document.querySelectorAll('[data-go-tab],[data-tab-link]').forEach(node => {
    node.addEventListener('click', ev => {
      ev.preventDefault();
      activateTab(node.dataset.goTab || node.dataset.tabLink);
    });
  });

  function allEvalRows(suite = 'all') {
    if (suite === 'rpm_b3_common_q') {
      return (artifactsMetrics?.rpm_b3?.common_q_all || []).map(r => ({
        ...r,
        suite: 'rpm_b3_common_q',
        method: r.variant || r.method
      }));
    }
    if (suite === 'rpm_b3_hybrid_test') {
      return (artifactsMetrics?.rpm_b3?.hybrid_test_metrics || []).map(r => ({
        ...r,
        suite: 'rpm_b3_hybrid_test',
        method: r.variant || r.method
      }));
    }
    if (Array.isArray(experiments)) return experiments;
    return [
      ...(experiments.common || []),
      ...(experiments.stress || []),
      ...(experiments.advanced || [])
    ];
  }

  function renderBaseline() {
    const tbody = el('baseline-table')?.querySelector('tbody');
    if (tbody) {
      tbody.innerHTML = (baseline.datasets || []).map(d =>
        `<tr><td>${escapeHtml(d.dataset)}</td><td>${safeNumber(d.m1_b0, 4)}</td><td>${safeNumber(d.m1_b1, 4)}</td><td>${d.m2_b1_ms === null ? '<span class="pill pill-neutral">n/a</span>' : safeNumber(d.m2_b1_ms, 2)}</td><td>${safeNumber(d.m3_b1_db, 2)}</td></tr>`
      ).join('');
    }
    renderArtifactsTables();
  }

  function renderArtifactsTables() {
    if (!artifactsMetrics) return;

    // 1. rpm_b3 COMMON Q comparison table (Interface & Metrics tab)
    const qBody = el('rpm-b3-q-table-baseline')?.querySelector('tbody');
    if (qBody) {
      const qRows = artifactsMetrics.rpm_b3?.common_q_summary || [];
      qBody.innerHTML = qRows.map(r => {
        const passOk = Number(r.passed) === Number(r.total);
        return `<tr>
          <td>${escapeHtml(r.variant)}</td>
          <td>${r.Q === null || r.Q === undefined ? '—' : escapeHtml(String(Number(r.Q)))}</td>
          <td>${safeNumber(r.M1_mean, 6)}</td>
          <td>${safeNumber(r.M2_max_ms, 6)}</td>
          <td>${safeNumber(r.M3_mean_db, 6)}</td>
          <td><span class="pill ${passOk ? 'pill-green' : 'pill-red'}">${Number(r.passed)}/${Number(r.total)}</span></td>
        </tr>`;
      }).join('');
    }

    // 2. Advanced19 Gyro Summary snapshot cards (Interface & Metrics tab)
    const advCards = el('adv19-snapshot-cards');
    if (advCards) {
      const rows = artifactsMetrics.advanced19?.gyro_summary || [];
      const mean = (arr) => arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null;
      const b1M3 = mean(rows.map(r => Number(r.B1_M3_db)));
      const hM1 = mean(rows.map(r => Number(r.Hybrid_M1)));
      const hM2Vals = rows.map(r => r.Hybrid_M2_ms).filter(v => v !== null && v !== undefined).map(Number);
      const hM2Max = hM2Vals.length ? Math.max(...hM2Vals) : null;
      const hM3 = mean(rows.map(r => Number(r.Hybrid_M3_db)));
      const dM3 = mean(rows.map(r => Number(r.Hybrid_degraded_M3_db)));
      const extraMean = mean(rows.map(r => Number(r.Hybrid_extra_attenuation_vs_B1_db)));
      const meta = artifactsMetrics.advanced19?.meta || {};
      const cards = [
        ['Datasets', `${meta.pairs || rows.length}`, `${meta.total_samples?.toLocaleString() || '—'} samples`],
        ['Hybrid Gate', meta.gate_pass?.Hybrid || '19/19', `B1 ${meta.gate_pass?.B1 || '19/19'} · Deg ${meta.gate_pass?.Hybrid_degraded || '19/19'}`],
        ['Hybrid M1 Mean', safeNumber(hM1, 4), '°/s'],
        ['Hybrid M2 Max', hM2Max !== null ? `${hM2Max.toFixed(3)} ms` : 'n/a', `${hM2Vals.length}/${rows.length} defined`],
        ['Hybrid M3 Mean', `${safeNumber(hM3, 2)} dB`, `B1 ${safeNumber(b1M3, 2)} dB (+${safeNumber(extraMean, 2)})`],
        ['Degraded M3 Mean', `${safeNumber(dM3, 2)} dB`, '2 ms + 1%']
      ];
      advCards.innerHTML = cards.map(c =>
        `<div class="summary-card"><span>${escapeHtml(c[0])}</span><strong>${escapeHtml(c[1])}</strong><small>${escapeHtml(c[2])}</small></div>`
      ).join('');
    }

    // 3. Cross-Test Hybrid LPF Summary table (Evaluation & Results tab)
    renderCrossLpfSummary();
  }

  function matchesVariant(name, variant) {
    if (!variant || variant === 'all') return true;
    const v = String(name || '');
    if (variant === 'B0') return v === 'B0';
    if (variant === 'B1') return v === 'B1';
    if (variant === 'B3') {
      if (v.includes('_LP')) return false;
      return v === 'B3' || v.startsWith('B3_');
    }
    if (variant === 'Hybrid') {
      return v === 'Hybrid' || v.startsWith('Hybrid_') || v.includes('_LP');
    }
    return v === variant;
  }

  function renderCrossLpfSummary() {
    const body = el('cross-lpf-summary-table')?.querySelector('tbody');
    if (!body || !artifactsMetrics) return;
    const scopeSel = el('cross-lpf-scope')?.value || 'key';
    const allRows = artifactsMetrics.rpm_b3?.cross_lpf_summary || [];
    const keyVars = new Set(['B0', 'B1', 'B3', 'B3_LP110', 'B3_degraded', 'B3_degraded_LP110']);
    const rows = allRows.filter(r => {
      const inScope = scopeSel === 'key'
        ? keyVars.has(r.variant)
        : scopeSel === 'all_cases'
          ? r.scope === 'all_cases'
          : (r.scope === 'by_challenge' && r.challenge === scopeSel);
      return inScope && matchesVariant(r.variant, crossVariant);
    });
    body.innerHTML = rows.map(r => {
      const passOk = Number(r.passed) === Number(r.n);
      return `<tr>
        <td>${escapeHtml(r.scope)}</td>
        <td>${escapeHtml(r.challenge || 'ALL')}</td>
        <td>${escapeHtml(r.variant)}</td>
        <td><span class="pill ${passOk ? 'pill-green' : 'pill-red'}">${Number(r.passed)}/${Number(r.n)}</span></td>
        <td>${safeNumber(r.M0, 5)}</td>
        <td>${safeNumber(r.M1, 4)}</td>
        <td>${safeNumber(r.M2_max, 3)}</td>
        <td>${safeNumber(r.M3, 2)}</td>
      </tr>`;
    }).join('') || '<tr><td colspan="8">No rows match the active Variant / Scope filter.</td></tr>';
  }

  function renderSummary() {
    checkById = new Map(checks.map(x => [x.dataset, x]));
    dataById = demo.datasets || {};
    if (!dataById[selectedDataset]) {
      selectedDataset = manifest.datasets[0]?.id || Object.keys(dataById)[0] || '';
    }

    const baseCnt = manifest.datasets.filter(d => d.group === 'baseline').length;
    const advCnt = manifest.datasets.filter(d => d.group === 'advanced').length;
    const tuneCnt = manifest.datasets.filter(d => d.group === 'tune').length;
    const testCnt = manifest.datasets.filter(d => d.group === 'test').length;
    const subCnt = manifest.datasets.filter(d => d.has_hybrid_submission).length;
    const firstStatus = checks[0]?.status || 'SOURCE';

    const cards = [
      ['Datasets', manifest.datasets.length, `${subCnt}/${manifest.datasets.length} Hybrid`],
      ['Scenarios', manifest.scenarios.length, '5 Base + 19 Adv'],
      ['Levels', manifest.profiles.length, manifest.profiles.map(p => p.id).join(', ')],
      [baseCnt || advCnt ? 'Baseline' : 'Tune', baseCnt || tuneCnt, ''],
      [baseCnt || advCnt ? 'Advanced19' : 'Test', advCnt || testCnt, ''],
      ['Status', firstStatus, '']
    ];
    el('generator-summary').innerHTML = cards.map((c, i) =>
      `<div class="summary-card ${i === 5 && firstStatus === 'DEMO' ? 'alert' : ''}"><span>${escapeHtml(c[0])}</span><strong>${escapeHtml(c[1])}</strong>${c[2] ? `<small>${escapeHtml(c[2])}</small>` : ''}</div>`
    ).join('');

    if (artifactsMetrics?.challenge_levels) {
      const lv = artifactsMetrics.challenge_levels;
      const c = artifactsMetrics.common_yaml || {};
      const cards = [
        {
          id: 'none / nominal',
          rows: [
            ['Harmonics [k=1,2,3]', (c.vibration?.harmonics || [1, 0.5, 0.25]).join(' · ')],
            ['Gyro / Accel amp', `${c.vibration?.gyro_amp ?? 0.12} rad/s · ${c.vibration?.acc_amp ?? 1.5} m/s²`],
            ['Axis gain (G / A)', `[${(c.vibration?.gyro_axis_gain || [1,1,0.5]).join(',')}] · [${(c.vibration?.acc_axis_gain || [0.7,0.7,1]).join(',')}]`],
            ['White noise density', `${c.sensor_noise?.gyro_density ?? 1.4e-4} · ${c.sensor_noise?.acc_density ?? 1.6e-3}`]
          ]
        },
        ...['mild', 'medium', 'hard'].map(k => {
          const x = lv[k] || {};
          const res = (x.resonances || []).map(r => `${r.f_hz}Hz(Q${r.q},×${r.gain})`).join(', ') || 'None';
          const tones = (x.tones || []).map(t => `${t.f_hz}Hz`).join(', ') || 'None';
          const rpm = x.rpm_sensor || {};
          return {
            id: k,
            rows: [
              ['Motor mismatch σ', `${x.motor_mismatch?.std_pct ?? 0}%`],
              ['Broadband (G / A rms)', `${x.broadband?.gyro_rms ?? 0} / ${x.broadband?.acc_rms ?? 0} (${x.broadband?.f_lo_hz}–${x.broadband?.f_hi_hz} Hz)`],
              ['Resonances / Tones', `${res} | ${tones}`],
              ['RPM sensor', `${rpm.rate_hz ?? 2000} Hz · ${rpm.delay_ms ?? 0} ms lag · ±${rpm.noise_hz ?? 0} Hz`]
            ]
          };
        })
      ];
      el('profile-cards').innerHTML = cards.map(card =>
        `<article class="profile-card"><h3>${escapeHtml(card.id)}</h3><div class="profile-params">${card.rows.map(([k, v]) => `<div><span>${escapeHtml(k)}</span><b>${escapeHtml(v)}</b></div>`).join('')}</div></article>`
      ).join('');
    } else {
      el('profile-cards').innerHTML = manifest.profiles.map(p =>
        `<article class="profile-card"><h3>${escapeHtml(p.id)}</h3><div class="profile-params"><div><span>Amplitude gain</span><b>${safeNumber(p.amplitude_gain, 1)}</b></div><div><span>Motor gain M1–M4</span><b>${(p.motor_gain || []).join(' · ')}</b></div><div style="grid-column:1/-1"><span>Harmonic gain k = 1, 2, 3</span><b>${(p.harmonic_gain || []).join(' · ')}</b></div></div></article>`
      ).join('');
    }

    const grpSel = el('filter-group');
    const curGrp = grpSel.value || 'all';
    const groups = [...new Set(manifest.datasets.map(d => d.group).filter(Boolean))];
    grpSel.innerHTML = '<option value="all">All</option>' + groups.map(g => `<option value="${escapeHtml(g)}">${escapeHtml(g)}</option>`).join('');
    if (groups.includes(curGrp)) grpSel.value = curGrp;

    const scSel = el('filter-scenario');
    const curSc = scSel.value || 'all';
    scSel.innerHTML = '<option value="all">All scenarios</option>' + manifest.scenarios.map(s => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.id)}</option>`).join('');
    if (manifest.scenarios.some(s => s.id === curSc)) scSel.value = curSc;

    const profSel = el('filter-profile');
    const curProf = profSel.value || 'all';
    const profList = [...new Set(manifest.datasets.map(d => d.profile).filter(Boolean))];
    profSel.innerHTML = '<option value="all">All</option>' + profList.map(p => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join('');
    if (profList.includes(curProf)) profSel.value = curProf;

    const stSel = el('filter-status');
    const curSt = stSel.value || 'all';
    const statuses = [...new Set(checks.map(c => c.status).filter(Boolean))];
    stSel.innerHTML = '<option value="all">All</option>' + statuses.map(s => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join('');
    if (statuses.includes(curSt)) stSel.value = curSt;

    const compare = el('compare-scenario');
    compare.innerHTML = manifest.scenarios.map(s => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.id)}</option>`).join('');

    const dsSelect = el('selected-dataset');
    const fig1Select = el('fig1-dataset');
    const fig2Select = el('fig2-dataset');
    const opts = manifest.datasets.map(d => `<option value="${escapeHtml(d.id)}">${escapeHtml(d.id)} (${escapeHtml(d.group)})</option>`).join('');
    const prevFig1 = fig1Select?.value;
    const prevFig2 = fig2Select?.value;
    dsSelect.innerHTML = opts;
    if (fig1Select) fig1Select.innerHTML = opts;
    if (fig2Select) fig2Select.innerHTML = opts;
    if (selectedDataset) dsSelect.value = selectedDataset;
    if (fig1Select) fig1Select.value = manifest.datasets.some(d => d.id === prevFig1) ? prevFig1 : selectedDataset;
    if (fig2Select) fig2Select.value = manifest.datasets.some(d => d.id === prevFig2) ? prevFig2 : selectedDataset;
  }

  function filteredDatasets() {
    const group = el('filter-group').value;
    const scenario = el('filter-scenario').value;
    const profile = el('filter-profile').value;
    const status = el('filter-status').value;
    const search = el('filter-search').value.toLowerCase().trim();
    return manifest.datasets.filter(d => {
      const c = checkById.get(d.id) || {};
      const matchProfile = levelPresetProfiles
        ? levelPresetProfiles.includes(d.profile)
        : (profile === 'all' || d.profile === profile);
      return (group === 'all' || d.group === group)
        && (scenario === 'all' || d.scenario === scenario)
        && matchProfile
        && (status === 'all' || (c.status || 'SOURCE') === status)
        && (!search || d.id.toLowerCase().includes(search));
    });
  }

  function statusPill(status) {
    const s = String(status || 'SOURCE');
    const cls = (s === 'PASS' || s === 'SOURCE' || s === 'yes') ? 'pill-green' : (s === 'FAIL' || s === 'no') ? 'pill-red' : 'pill-amber';
    return `<span class="pill ${cls}">${escapeHtml(s)}</span>`;
  }

  function renderDatasetTable() {
    const rows = filteredDatasets();
    el('dataset-count').textContent = `${rows.length} / ${manifest.datasets.length} datasets`;
    const tbody = el('dataset-table-body');
    tbody.innerHTML = rows.map(d => {
      const c = checkById.get(d.id) || {};
      const motorStr = c.motor_hz_min !== null && c.motor_hz_min !== undefined
        ? `${safeNumber(c.motor_hz_min, 2)}–${safeNumber(c.motor_hz_max, 2)} Hz`
        : (c.duration_s ? `${c.duration_s} s · ${c.samples || '—'} pts` : '—');
      const gCol = c.gyro_vib_rms !== null && c.gyro_vib_rms !== undefined
        ? safeNumber(c.gyro_vib_rms, 4)
        : (c.hybrid_m1 !== null && c.hybrid_m1 !== undefined ? `M1=${safeNumber(c.hybrid_m1, 3)}` : '—');
      const aCol = c.acc_vib_rms !== null && c.acc_vib_rms !== undefined
        ? safeNumber(c.acc_vib_rms, 4)
        : (c.hybrid_m3_db !== null && c.hybrid_m3_db !== undefined ? `M3=${safeNumber(c.hybrid_m3_db, 1)}dB` : '—');
      return `<tr data-id="${escapeHtml(d.id)}"><td>${escapeHtml(d.id)}</td><td>${escapeHtml(d.scenario)}</td><td><span class="pill ${d.group === 'baseline' || d.group === 'tune' ? 'pill-blue' : 'pill-neutral'}">${escapeHtml(d.group)}</span></td><td>${escapeHtml(d.profile)}</td><td>${escapeHtml(d.seed)}</td><td>${motorStr}</td><td>${gCol}</td><td>${aCol}</td><td>${statusPill(c.status)}</td><td><button class="row-action" data-open-dataset="${escapeHtml(d.id)}">Open</button></td></tr>`;
    }).join('') || '<tr><td colspan="10">No dataset matches the active filters.</td></tr>';
    tbody.querySelectorAll('[data-open-dataset]').forEach(btn => btn.addEventListener('click', () => selectDataset(btn.dataset.openDataset)));
  }

  function selectDataset(id) {
    selectedDataset = id;
    el('selected-dataset').value = id;
    renderDatasetTable();
    renderGeneratorPlots();
  }

  function plotTrajectory(d) {
    if (!d || !window.Plotly || !d.p) return;
    const projection = el('trajectory-projection')?.value || '3d';
    const segs = [...new Set(d.seg_id)];
    const traces = [];
    if (projection === '3d') {
      segs.forEach((seg, i) => {
        const ix = d.seg_id.map((v, j) => v === seg ? j : -1).filter(j => j >= 0);
        const segLabel = d.seg_names?.[seg] || `Segment ${seg}`;
        traces.push({
          type: 'scatter3d', mode: 'lines', name: segLabel,
          x: ix.map(j => d.p[j][0]), y: ix.map(j => d.p[j][1]), z: ix.map(j => d.p[j][2]),
          line: { width: 5, color: [colors.slate, colors.blue, colors.teal, colors.violet, colors.amber][i % 5] },
          hovertemplate: 'x=%{x:.2f} m<br>y=%{y:.2f} m<br>z=%{z:.2f} m<extra>p</extra>'
        });
      });
      if (el('show-pref').checked && d.p_ref) {
        traces.push({
          type: 'scatter3d', mode: 'lines', name: 'p_ref',
          x: d.p_ref.map(p => p[0]), y: d.p_ref.map(p => p[1]), z: d.p_ref.map(p => p[2]),
          line: { width: 3, color: '#a0aaba', dash: 'dash' }
        });
      }
      traces.push({
        type: 'scatter3d', mode: 'markers', name: 'Start / End',
        x: [d.p[0][0], d.p.at(-1)[0]], y: [d.p[0][1], d.p.at(-1)[1]], z: [d.p[0][2], d.p.at(-1)[2]],
        marker: { size: 5, color: ['#20a47e', '#d38b3d'], symbol: ['circle', 'diamond'] },
        text: ['Start', 'End']
      });
      plot('trajectory-chart', traces, {
        margin: { l: 0, r: 0, t: 6, b: 0 },
        scene: {
          xaxis: { title: 'X (m)', gridcolor: '#e9eef4', backgroundcolor: 'rgba(0,0,0,0)' },
          yaxis: { title: 'Y (m)', gridcolor: '#e9eef4', backgroundcolor: 'rgba(0,0,0,0)' },
          zaxis: { title: 'Z (m)', gridcolor: '#e9eef4', backgroundcolor: 'rgba(0,0,0,0)' },
          camera: { eye: { x: 1.55, y: 1.55, z: 1.15 } }
        },
        legend: { orientation: 'h', y: 1.03 }
      });
    } else {
      const yi = projection === 'xy' ? 1 : 2;
      const ytitle = projection === 'xy' ? 'Y (m)' : 'Z (m)';
      segs.forEach((seg, i) => {
        const ix = d.seg_id.map((v, j) => v === seg ? j : -1).filter(j => j >= 0);
        traces.push({
          type: 'scatter', mode: 'lines', name: d.seg_names?.[seg] || `Segment ${seg}`,
          x: ix.map(j => d.p[j][0]), y: ix.map(j => d.p[j][yi]),
          line: { width: 2, color: [colors.slate, colors.blue, colors.teal, colors.violet, colors.amber][i % 5] }
        });
      });
      if (el('show-pref').checked && d.p_ref) {
        traces.push({
          type: 'scatter', mode: 'lines', name: 'p_ref',
          x: d.p_ref.map(p => p[0]), y: d.p_ref.map(p => p[yi]),
          line: { width: 2, color: '#a0aaba', dash: 'dash' }
        });
      }
      traces.push({
        type: 'scatter', mode: 'markers', name: 'Start / End',
        x: [d.p[0][0], d.p.at(-1)[0]], y: [d.p[0][yi], d.p.at(-1)[yi]],
        marker: { size: 8, color: ['#20a47e', '#d38b3d'], symbol: ['circle', 'diamond'] },
        text: ['Start', 'End']
      });
      plot('trajectory-chart', traces, {
        xaxis: { ...baseLayout.xaxis, title: 'X (m)' },
        yaxis: { ...baseLayout.yaxis, title: ytitle, scaleanchor: projection === 'xy' ? 'x' : undefined },
        margin: { l: 50, r: 12, t: 12, b: 42 }
      });
    }
  }

  function plotMotor(d) {
    if (!d || !d.motor_speed) return;
    const x = d.t;
    const traces = [];
    for (let m = 0; m < 4; m++) {
      const vals = d.motor_speed.map(r => motorUnit === 'Hz' ? r[m] / (2 * Math.PI) : r[m]);
      traces.push({
        type: 'scatter', mode: 'lines', name: `Motor ${m + 1}`, x, y: vals,
        line: { width: 1.5, color: [colors.blue, colors.teal, colors.amber, colors.violet][m] }
      });
    }
    plot('motor-chart', traces, {
      xaxis: { ...baseLayout.xaxis, title: 'Time (s)' },
      yaxis: { ...baseLayout.yaxis, title: motorUnit },
      margin: { l: 55, r: 12, t: 15, b: 40 }
    });
    const st = el('motor-stats');
    st.innerHTML = Array.from({ length: 4 }, (_, m) => {
      const vals = d.motor_speed.map(r => motorUnit === 'Hz' ? r[m] / (2 * Math.PI) : r[m]);
      return `<span class="motor-stat">M${m + 1} <b>${Math.min(...vals).toFixed(1)}–${Math.max(...vals).toFixed(1)}</b></span>`;
    }).join('');
  }

  function drawComponent(sensor) {
    const d = current();
    if (!d) return;
    const axis = Number(el(sensor + '-axis').value);
    const toggles = Array.from(document.querySelectorAll(`.component-toggles[data-sensor="${sensor}"] input:checked`)).map(x => x.value);
    const prefix = sensor === 'gyro' ? 'wave_gyro_' : 'wave_acc_';
    const xArr = d.wave_t || d.t;
    const traces = [];
    const palette = { true: colors.teal, vib: colors.amber, noise: colors.violet, meas: colors.blue };
    toggles.forEach(key => {
      const values = d[prefix + key] || d[sensor + '_' + key];
      if (values) {
        traces.push({
          type: 'scatter', mode: 'lines', name: key, x: xArr, y: values.map(v => v[axis]),
          line: { width: key === 'meas' ? 1.8 : 1.25, color: palette[key] }
        });
      }
    });
    plot(sensor + '-chart', traces, {
      xaxis: { ...baseLayout.xaxis, title: 'Time (s)' },
      yaxis: { ...baseLayout.yaxis, title: sensor === 'gyro' ? 'rad/s' : 'm/s²' },
      margin: { l: 55, r: 12, t: 15, b: 40 }
    });
  }

  function renderProfileCompare() {
    const scenario = el('compare-scenario').value || manifest.scenarios[0]?.id;
    const selDs = manifest.datasets.find(x => x.id === scenario) || manifest.datasets[0];
    const grp = selDs?.group || 'baseline';
    if (grp === 'advanced') {
      const rows = manifest.datasets.filter(d => d.group === 'advanced').map(d => {
        const c = checkById.get(d.id) || {};
        return {
          label: d.id.replace(/^adv_/, ''),
          m1: Number(c.hybrid_m1 ?? 0),
          m3: Number(c.hybrid_m3_db ?? 0)
        };
      });
      plot('profile-compare-chart', [
        { type: 'bar', name: 'Hybrid M1 (°/s)', x: rows.map(r => r.label), y: rows.map(r => r.m1), marker: { color: colors.blue }, yaxis: 'y' },
        { type: 'bar', name: 'Hybrid M3 (dB)', x: rows.map(r => r.label), y: rows.map(r => r.m3), marker: { color: colors.teal }, yaxis: 'y2' }
      ], {
        barmode: 'group',
        yaxis: { ...baseLayout.yaxis, title: 'Hybrid M1 (°/s)' },
        yaxis2: { title: 'Hybrid M3 (dB)', overlaying: 'y', side: 'right', showgrid: false, tickfont: { size: 9 } },
        xaxis: { ...baseLayout.xaxis, title: 'Advanced19 Scenarios' },
        margin: { l: 55, r: 55, t: 17, b: 84 }
      });
      return;
    }

    const sameScenarioDs = manifest.datasets.filter(x => x.scenario === scenario);
    const list = sameScenarioDs.length > 1 ? sameScenarioDs : manifest.datasets.filter(d => d.group === grp);
    const xTitle = sameScenarioDs.length > 1 ? `Profile (${scenario})` : `Scenarios (${grp})`;
    const rows = list.map(d => {
      const c = checkById.get(d.id) || {};
      const val = dataById[d.id];
      return {
        label: sameScenarioDs.length > 1 ? d.profile : d.id,
        gyro: c.gyro_vib_rms ?? val?.gyro_vib_rms ?? 0,
        acc: c.acc_vib_rms ?? val?.acc_vib_rms ?? 0
      };
    });
    plot('profile-compare-chart', [
      { type: 'bar', name: 'Gyro vib RMS (rad/s)', x: rows.map(r => r.label), y: rows.map(r => r.gyro), marker: { color: colors.blue }, yaxis: 'y' },
      { type: 'bar', name: 'Accel vib RMS (m/s²)', x: rows.map(r => r.label), y: rows.map(r => r.acc), marker: { color: colors.teal }, yaxis: 'y2' }
    ], {
      barmode: 'group',
      yaxis: { ...baseLayout.yaxis, title: 'Gyro RMS (rad/s)' },
      yaxis2: { title: 'Accel RMS (m/s²)', overlaying: 'y', side: 'right', showgrid: false, tickfont: { size: 9 } },
      xaxis: { ...baseLayout.xaxis, title: xTitle },
      margin: { l: 55, r: 55, t: 17, b: 68 }
    });
  }

  function renderValidation(d, item) {
    const c = checkById.get(selectedDataset) || {};
    if (!d) {
      const sourceAdd = Number(c.additive_error);
      const items = [
        ['Dataset / Level', `${selectedDataset} (${item?.profile || c.profile || 'advanced'})`],
        ['Samples / Duration', `${c.samples || '—'} @ ${c.fs || 2000} Hz (${c.duration_s || '—'} s)`],
        ['Truth identity max', Number.isFinite(sourceAdd) ? sourceAdd.toExponential(2) : '—'],
        ['Hybrid Gyro M1 / M2', `${safeNumber(c.hybrid_m1, 4)} °/s · ${c.hybrid_m2_ms === null ? 'n/a' : safeNumber(c.hybrid_m2_ms, 2) + ' ms'}`],
        ['Hybrid Gyro M3', `${safeNumber(c.hybrid_m3_db, 2)} dB`],
        ['Source status', c.status || 'PASS']
      ];
      el('validation-summary').innerHTML = items.map(([a, b]) => `<div class="validation-item"><span>${escapeHtml(a)}</span><b>${escapeHtml(b)}</b></div>`).join('');
      return;
    }
    const finite = d.t.every(Number.isFinite) && d.gyro_meas.every(r => r.every(Number.isFinite)) && d.acc_meas.every(r => r.every(Number.isFinite));
    const shapeOK = d.t.length === d.gyro_meas.length && d.t.length === d.acc_meas.length && d.t.length === d.motor_speed.length && d.p.length === d.p_ref.length;
    let maxErr = 0;
    for (let i = 0; i < d.t.length; i++) {
      for (let ax = 0; ax < 3; ax++) {
        maxErr = Math.max(maxErr, Math.abs(d.gyro_true[i][ax] + d.gyro_vib[i][ax] + d.gyro_noise[i][ax] - d.gyro_meas[i][ax]));
      }
    }
    const sourceDt = Number(c.dt_error_s);
    const sourceAdd = Number(c.additive_error);
    const sourceFinite = String(c.finite_check).toLowerCase() === 'true';
    const items = [
      ['Source finite check', c.finite_check ? (sourceFinite ? 'OK (true)' : 'Warning') : (finite ? 'Preview OK' : 'Warning')],
      ['Source Δt vs 1/fs', Number.isFinite(sourceDt) ? (sourceDt < 1e-9 ? `OK (${sourceDt.toExponential(1)} s)` : `${sourceDt.toExponential(2)} s`) : 'Not supplied'],
      ['Preview sampling', d.is_downsampled ? `${d.downsampling_method || 'downsampled'} (${d.t.length} / ${d.source_samples || d.t.length})` : `${d.fs} Hz`],
      ['Array shapes', shapeOK ? 'OK' : 'Warning'],
      ['Source additive error', Number.isFinite(sourceAdd) ? `${sourceAdd.toExponential(1)} (preview rounded: ${maxErr.toExponential(1)})` : `${maxErr.toExponential(2)}`],
      ['Hybrid submission', d.has_hybrid_submission ? 'Loaded (1B)' : 'Missing'],
      ['Source status', c.status || 'SOURCE']
    ];
    el('validation-summary').innerHTML = items.map(([a, b]) => `<div class="validation-item"><span>${escapeHtml(a)}</span><b>${escapeHtml(b)}</b></div>`).join('');
  }

  function renderDownloads() {
    const item = manifest.datasets.find(x => x.id === selectedDataset);
    if (!item) return;
    const cards = [];
    if (item.input_file) cards.push(`<a class="download-card" href="${escapeHtml(assetUrl(item.input_file))}" download><span>Input <small>${escapeHtml(item.id)}_input.npz</small></span><b>↓</b></a>`);
    if (item.truth_file) cards.push(`<a class="download-card" href="${escapeHtml(assetUrl(item.truth_file))}" download><span>Truth <small>${escapeHtml(item.id)}_truth.npz</small></span><b>↓</b></a>`);
    if (item.filtered_file) cards.push(`<a class="download-card" href="${escapeHtml(assetUrl(item.filtered_file))}" download><span>Hybrid Output <small>${escapeHtml(item.id)}_filtered_hybrid.npz</small></span><b>↓</b></a>`);
    if (item.figure_file) cards.push(`<a class="download-card" href="${escapeHtml(assetUrl(item.figure_file))}" target="_blank" rel="noopener"><span>Figure <small>${escapeHtml(item.id)}.png</small></span><b>↗</b></a>`);
    if (item.metadata_file) cards.push(`<a class="download-card" href="${escapeHtml(assetUrl(item.metadata_file))}" download><span>Metadata <small>${escapeHtml(item.id)}.json</small></span><b>↓</b></a>`);
    el('dataset-downloads').innerHTML = cards.join('');
  }

  function renderFigureImage(divId, figPath, altText) {
    const node = el(divId);
    if (!node) return;
    if (window.Plotly) { try { Plotly.purge(node); } catch (_) {} }
    node.classList.remove('empty-plot');
    node.innerHTML = `<div style="height:100%;display:flex;align-items:center;justify-content:center;overflow:hidden"><img src="${escapeHtml(assetUrl(figPath))}" alt="${escapeHtml(altText)}" style="max-width:100%;max-height:100%;object-fit:contain;border-radius:8px"></div>`;
  }

  function renderGeneratorPlots() {
    const item = manifest.datasets.find(x => x.id === selectedDataset);
    const d = current();
    renderValidation(d, item);
    renderDownloads();
    if (!d) {
      if (item?.figure_file) renderFigureImage('trajectory-chart', item.figure_file, item.id);
      else emptyPlot('trajectory-chart', 'No preview');
      emptyPlot('motor-chart', 'No preview');
      el('motor-stats').innerHTML = '';
      emptyPlot('gyro-chart', 'No preview');
      emptyPlot('acc-chart', 'No preview');
      if (window.Plotly) renderProfileCompare();
      return;
    }
    if (!window.Plotly) return;
    plotTrajectory(d);
    plotMotor(d);
    drawComponent('gyro');
    drawComponent('acc');
    renderProfileCompare();
  }

  function renderHeatmap() {
    const metric = el('heatmap-metric')?.value || 'M3_db';
    const sub = sensitivity.filter(s => s.metric === metric);
    if (!sub.length || !window.Plotly) {
      emptyPlot('result-heatmap-chart', 'No sensitivity sweep data (Q, H) available');
      return;
    }
    const qVals = [...new Set(sub.map(s => Number(s.Q)))].sort((a, b) => a - b);
    const hVals = [...new Set(sub.map(s => Number(s.H)))].sort((a, b) => a - b);
    const z = hVals.map(h => qVals.map(q => {
      const f = sub.find(s => Number(s.Q) === q && Number(s.H) === h);
      return f ? Number(f.value) : null;
    }));
    const text = z.map(row => row.map(v => v === null ? '' : v.toFixed(metric === 'M1_deg_s' ? 4 : 2)));
    plot('result-heatmap-chart', [{
      type: 'heatmap',
      x: qVals.map(q => `Q=${q}`),
      y: hVals.map(h => `H=${h}`),
      z,
      text,
      texttemplate: '%{text}',
      colorscale: metric === 'M3_db' ? 'Blues' : 'YlOrRd',
      reversescale: metric === 'M3_db'
    }], {
      xaxis: { ...baseLayout.xaxis, title: 'Quality Factor Q' },
      yaxis: { ...baseLayout.yaxis, title: 'Harmonics H' },
      margin: { l: 60, r: 24, t: 16, b: 44 },
      hovermode: 'closest'
    });
  }

  function renderFig1() {
    if (!window.Plotly) return;
    const resId = el('fig1-dataset')?.value || selectedDataset;
    const resItem = manifest.datasets.find(x => x.id === resId);
    const d = dataById[resId] || null;
    const axis = Number(el('results-axis')?.value ?? 2);
    const variant = el('fig1-variant')?.value || 'all';
    if (d) {
      const timeTraces = [];
      if (d.wave_gyro_true) timeTraces.push({ type: 'scatter', mode: 'lines', name: 'Truth', x: d.wave_t, y: d.wave_gyro_true.map(r => r[axis]), line: { width: 1.6, color: colors.teal } });
      if (d.wave_gyro_meas) timeTraces.push({ type: 'scatter', mode: 'lines', name: variant === 'B0' ? 'Measured (B0)' : 'Measured', x: d.wave_t, y: d.wave_gyro_meas.map(r => r[axis]), line: { width: 1, color: '#b7c2d0' } });
      if (d.wave_gyro_b1 && matchesVariant('B1', variant)) timeTraces.push({ type: 'scatter', mode: 'lines', name: 'B1 (LPF 100 Hz)', x: d.wave_t, y: d.wave_gyro_b1.map(r => r[axis]), line: { width: 1.5, color: colors.amber } });
      if (d.wave_gyro_b3 && matchesVariant('B3', variant)) timeTraces.push({ type: 'scatter', mode: 'lines', name: 'B3 (Dynamic Notch)', x: d.wave_t, y: d.wave_gyro_b3.map(r => r[axis]), line: { width: 1.7, color: '#17becf' } });
      if (d.wave_gyro_hybrid && matchesVariant('Hybrid', variant)) timeTraces.push({ type: 'scatter', mode: 'lines', name: 'Hybrid (Q30, H3, LPF110)', x: d.wave_t, y: d.wave_gyro_hybrid.map(r => r[axis]), line: { width: 2.1, color: colors.blue } });
      if (d.wave_gyro_hybrid_degraded && matchesVariant('Hybrid_degraded', variant)) timeTraces.push({ type: 'scatter', mode: 'lines', name: 'Hybrid_degraded', x: d.wave_t, y: d.wave_gyro_hybrid_degraded.map(r => r[axis]), line: { width: 1.4, color: colors.violet, dash: 'dot' } });
      const timeAnnotations = (variant === 'B3' && !d.wave_gyro_b3)
        ? [{ x: 0.99, y: 0.99, xref: 'paper', yref: 'paper', xanchor: 'right', yanchor: 'top', text: 'B3 waveform not exported (showing Truth & Measured)', showarrow: false, font: { size: 9, color: '#8795a7' } }]
        : [];
      plot('result-time-chart', timeTraces, {
        xaxis: { ...baseLayout.xaxis, title: 'Time (s)' },
        yaxis: { ...baseLayout.yaxis, title: 'Angular rate (rad/s)' },
        annotations: timeAnnotations,
        margin: { l: 60, r: 15, t: 18, b: 42 }
      });
    } else if (resItem?.figure_file) {
      renderFigureImage('result-time-chart', resItem.figure_file, resItem.id);
    } else {
      emptyPlot('result-time-chart', 'No preview');
    }
  }

  function renderFig2() {
    if (!window.Plotly) return;
    const resId = el('fig2-dataset')?.value || selectedDataset;
    const d = dataById[resId] || null;
    const axis = 2;
    const variant = el('fig2-variant')?.value || 'all';
    if (d) {
      const freq = d.gyro_psd_frequency || [];
      const toLogY = (arr) => arr.map(r => (r[axis] > 0 && Number.isFinite(r[axis])) ? r[axis] : null);
      const psdTraces = [];
      let yMax = 0;
      let measMin = Infinity;
      const trackBounds = (vals, isMeas = false) => {
        for (const v of vals) {
          if (v !== null && v > 0 && Number.isFinite(v)) {
            if (v > yMax) yMax = v;
            if (isMeas && v < measMin) measMin = v;
          }
        }
      };
      if (d.gyro_psd_meas) {
        const y = toLogY(d.gyro_psd_meas);
        trackBounds(y, true);
        psdTraces.push({ type: 'scatter', mode: 'lines', name: variant === 'B0' ? 'Measured (B0) PSD' : 'Measured PSD', x: freq, y, line: { width: 1.2, color: '#aebac8' } });
      }
      if (d.gyro_psd_b1 && matchesVariant('B1', variant)) {
        const y = toLogY(d.gyro_psd_b1);
        trackBounds(y);
        psdTraces.push({ type: 'scatter', mode: 'lines', name: 'B1 PSD', x: freq, y, line: { width: 1.5, color: colors.amber } });
      }
      if (d.gyro_psd_b3 && matchesVariant('B3', variant)) {
        const y = toLogY(d.gyro_psd_b3);
        trackBounds(y);
        psdTraces.push({ type: 'scatter', mode: 'lines', name: 'B3 PSD', x: freq, y, line: { width: 1.7, color: '#17becf' } });
      }
      if (d.gyro_psd_hybrid && matchesVariant('Hybrid', variant)) {
        const y = toLogY(d.gyro_psd_hybrid);
        trackBounds(y);
        psdTraces.push({ type: 'scatter', mode: 'lines', name: 'Hybrid PSD', x: freq, y, line: { width: 2.0, color: colors.blue } });
      }
      if (d.gyro_psd_hybrid_degraded && matchesVariant('Hybrid_degraded', variant)) {
        const y = toLogY(d.gyro_psd_hybrid_degraded);
        trackBounds(y);
        psdTraces.push({ type: 'scatter', mode: 'lines', name: 'Hybrid_degraded PSD', x: freq, y, line: { width: 1.3, color: colors.violet, dash: 'dot' } });
      }
      if (d.gyro_psd_true) {
        const y = toLogY(d.gyro_psd_true);
        trackBounds(y);
        psdTraces.push({ type: 'scatter', mode: 'lines', name: 'Truth PSD', x: freq, y, line: { width: 1.2, color: colors.teal, dash: 'dash' } });
      }
      const psdAnnotations = [
        { x: 40, y: 1, yref: 'paper', text: '0–80 Hz', showarrow: false, font: { size: 8, color: '#5d83ac' } },
        { x: 500, y: 1, yref: 'paper', text: '100–900 Hz', showarrow: false, font: { size: 8, color: '#ae8749' } }
      ];
      if (variant === 'B3' && !d.gyro_psd_b3) {
        psdAnnotations.push({ x: 0.99, y: 0.92, xref: 'paper', yref: 'paper', xanchor: 'right', yanchor: 'top', text: 'B3 PSD not exported (showing Truth & Measured)', showarrow: false, font: { size: 9, color: '#8795a7' } });
      }
      const yHi = yMax > 0 ? Math.ceil(Math.log10(yMax * 2)) : 0;
      const yLoBase = Number.isFinite(measMin) ? Math.floor(Math.log10(measMin)) - 2 : yHi - 9;
      const yLo = Math.max(-12, Math.min(yLoBase, yHi - 4));
      plot('result-psd-chart', psdTraces, {
        xaxis: { ...baseLayout.xaxis, title: 'Frequency (Hz)', range: [0, 1000], autorange: false, minallowed: 0, maxallowed: 1000 },
        yaxis: { ...baseLayout.yaxis, title: 'PSD ((rad/s)²/Hz)', type: 'log', exponentformat: 'power', showexponent: 'all', range: [yLo, yHi], autorange: false },
        shapes: [
          { type: 'rect', xref: 'x', yref: 'paper', x0: 0, x1: 80, y0: 0, y1: 1, fillcolor: 'rgba(42,121,193,.07)', line: { width: 0 } },
          { type: 'rect', xref: 'x', yref: 'paper', x0: 100, x1: 900, y0: 0, y1: 1, fillcolor: 'rgba(218,160,67,.055)', line: { width: 0 } }
        ],
        annotations: psdAnnotations,
        margin: { l: 68, r: 12, t: 26, b: 42 }
      });
    } else {
      emptyPlot('result-psd-chart', 'No PSD data');
    }
  }

  function renderFig3() {
    if (!window.Plotly) return;
    const suite = el('fig3-suite')?.value || 'all';
    const variant = el('fig3-variant')?.value || 'all';
    const evalAll = allEvalRows(suite);
    const gateRows = evalAll.filter(r =>
      (suite === 'all' || r.suite === suite) &&
      String(r.sensor).toLowerCase() === 'gyro' &&
      matchesVariant(r.method || r.variant, variant) &&
      r.M2_ms !== null && r.M2_ms !== undefined &&
      r.M3_db !== null && r.M3_db !== undefined
    );
    const methodOrder = ['B0', 'B1', 'B3', 'B3_degraded', 'B3_Q10', 'B3_Q20', 'B3_Q30', 'Hybrid', 'Hybrid_degraded'];
    const mColors = {
      B0: colors.slate,
      B1: colors.amber,
      B3: colors.teal,
      B3_degraded: '#6ea8a1',
      B3_Q10: '#2ca02c',
      B3_Q20: '#17becf',
      B3_Q30: colors.teal,
      Hybrid: colors.blue,
      Hybrid_degraded: colors.violet
    };
    const gateTraces = methodOrder.map(m => {
      const sub = gateRows.filter(r => (r.method || r.variant) === m);
      if (!sub.length) return null;
      return {
        type: 'scatter', mode: 'markers', name: m,
        x: sub.map(r => Number(r.M2_ms)),
        y: sub.map(r => Number(r.M3_db)),
        text: sub.map(r => `${r.dataset} (${m})<br>M1=${safeNumber(r.M1, 4)} °/s`),
        marker: { size: m.startsWith('Hybrid') ? 10 : 8, color: mColors[m] || colors.blue },
        hovertemplate: '%{text}<br>M2=%{x:.2f} ms<br>M3=%{y:.2f} dB<extra></extra>'
      };
    }).filter(Boolean);

    if (gateTraces.length) {
      plot('result-gate-chart', gateTraces, {
        xaxis: { ...baseLayout.xaxis, title: 'M2 delay (ms)' },
        yaxis: { ...baseLayout.yaxis, title: 'M3 residual vibration (dB)' },
        shapes: [
          { type: 'rect', xref: 'x', yref: 'paper', x0: 0, x1: 3, y0: 0, y1: 1, fillcolor: 'rgba(42,150,105,.07)', line: { width: 0 } },
          { type: 'line', xref: 'x', yref: 'paper', x0: 3, x1: 3, y0: 0, y1: 1, line: { color: '#c58b39', dash: 'dash', width: 1.2 } }
        ],
        annotations: [{ x: 1.45, y: 0.04, yref: 'paper', text: 'M2 ≤ 3 ms', showarrow: false, font: { size: 8, color: '#4a9a7c' } }],
        margin: { l: 60, r: 12, t: 16, b: 44 },
        hovermode: 'closest'
      });
    } else {
      emptyPlot('result-gate-chart', 'No M2/M3 scatter data available');
    }
  }

  function renderMetricsTable() {
    const view = el('metrics-view')?.value || 'detail';
    const suite = el('metrics-suite')?.value || 'all';
    const sensor = el('metrics-sensor')?.value || 'gyro';
    const variant = metricsVariant;
    const rows = allEvalRows(suite).filter(r =>
      (suite === 'all' || r.suite === suite) &&
      String(r.sensor).toLowerCase() === sensor &&
      matchesVariant(r.variant || r.method, variant)
    );
    const table = el('results-metrics-table');
    const thead = table?.querySelector('thead');
    const out = table?.querySelector('tbody');
    if (!out || !thead) return;

    if (view === 'summary') {
      thead.innerHTML = '<tr><th>Suite</th><th>Method</th><th>Sensor</th><th>Passed</th><th>Mean M0</th><th>Mean M1</th><th>Max M2 (ms)</th><th>Mean M3 (dB)</th></tr>';
      const methodOrder = ['B0', 'B1', 'B3', 'B3_degraded', 'B3_Q10', 'B3_Q20', 'B3_Q30', 'Hybrid', 'Hybrid_degraded'];
      const sortMethods = list => list.sort((a, b) => {
        const ia = methodOrder.indexOf(a), ib = methodOrder.indexOf(b);
        return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib) || a.localeCompare(b);
      });
      const meanOf = (arr, key) => {
        const vals = arr.map(r => r[key]).filter(v => v !== null && v !== undefined && Number.isFinite(Number(v))).map(Number);
        return vals.length ? vals.reduce((s, v) => s + v, 0) / vals.length : null;
      };
      const maxOf = (arr, key) => {
        const vals = arr.map(r => r[key]).filter(v => v !== null && v !== undefined && Number.isFinite(Number(v))).map(Number);
        return vals.length ? Math.max(...vals) : null;
      };
      const summarizeGroup = (scopeLabel, items) => {
        const methods = sortMethods([...new Set(items.map(r => r.variant || r.method || ''))]);
        return methods.map(m => {
          const sub = items.filter(r => (r.variant || r.method || '') === m);
          const n = sub.length;
          const passed = sub.filter(r => r.eligible === 'yes').length;
          return {
            scope: scopeLabel,
            method: m,
            sensor,
            n,
            passed,
            m0: meanOf(sub, 'M0'),
            m1: meanOf(sub, 'M1'),
            m2Max: maxOf(sub, 'M2_ms'),
            m3: meanOf(sub, 'M3_db')
          };
        });
      };
      const summaryRows = [];
      if (suite === 'all') {
        summaryRows.push(...summarizeGroup('ALL', rows));
        for (const sName of ['common', 'stress', 'advanced']) {
          const sItems = rows.filter(r => r.suite === sName);
          if (sItems.length) summaryRows.push(...summarizeGroup(sName === 'advanced' ? 'advanced19' : sName, sItems));
        }
      } else {
        summaryRows.push(...summarizeGroup(suite === 'advanced' ? 'advanced19' : suite, rows));
      }
      el('results-table-subtitle').textContent = variant === 'all'
        ? `${summaryRows.length} summary rows`
        : `${summaryRows.length} summary rows · Variant: ${variant}`;
      out.innerHTML = summaryRows.map(r => {
        const isDeg = r.method.toLowerCase().includes('degraded');
        const passCell = sensor === 'acc'
          ? `<span class="pill pill-neutral">report (${r.n})</span>`
          : `<span class="pill ${r.passed === r.n ? 'pill-green' : 'pill-red'}">${r.passed}/${r.n}</span>`;
        return `<tr>
          <td>${escapeHtml(r.scope)}</td>
          <td>${escapeHtml(r.method)} ${isDeg ? '<span class="pill pill-amber">ROBUSTNESS</span>' : ''}</td>
          <td>${escapeHtml(r.sensor)}</td>
          <td>${passCell}</td>
          <td>${safeNumber(r.m0, 5)}</td>
          <td>${safeNumber(r.m1, 4)}</td>
          <td>${r.m2Max === null ? '<span class="pill pill-neutral">n/a</span>' : safeNumber(r.m2Max, 3)}</td>
          <td>${safeNumber(r.m3, 2)}</td>
        </tr>`;
      }).join('') || '<tr><td colspan="8">No evaluation metrics available.</td></tr>';
      return;
    }

    thead.innerHTML = '<tr><th>Dataset</th><th>Method</th><th>Sensor</th><th>M0</th><th>M1</th><th>M2 (ms)</th><th>M3 (dB)</th><th>Gate</th></tr>';
    el('results-table-subtitle').textContent = variant === 'all' ? `${rows.length} rows` : `${rows.length} rows · Variant: ${variant}`;
    out.innerHTML = rows.map(r => {
      const m = r.variant || r.method || '';
      const isDeg = m.toLowerCase().includes('degraded');
      const elig = r.eligible || (sensor === 'acc' ? 'report' : '—');
      const gatePill = elig === 'yes' ? '<span class="pill pill-green">PASS</span>'
        : elig === 'no' ? '<span class="pill pill-red">FAIL</span>'
        : `<span class="pill pill-neutral">${escapeHtml(elig)}</span>`;
      return `<tr>
        <td>${escapeHtml(r.dataset)}</td>
        <td>${escapeHtml(m)} ${isDeg ? '<span class="pill pill-amber">ROBUSTNESS</span>' : ''}</td>
        <td>${escapeHtml(r.sensor)}</td>
        <td>${safeNumber(r.M0, 6)}</td>
        <td>${safeNumber(r.M1, 4)}</td>
        <td>${r.M2_ms === null || r.M2_ms === undefined ? '<span class="pill pill-neutral">n/a</span>' : safeNumber(r.M2_ms, 2)}</td>
        <td>${safeNumber(r.M3_db, 2)}</td>
        <td>${gatePill}</td>
      </tr>`;
    }).join('') || '<tr><td colspan="8">No evaluation metrics available.</td></tr>';
  }

  function renderNominalDegradedSummary() {
    const gyroAll = allEvalRows().filter(r => String(r.sensor).toLowerCase() === 'gyro');
    const calcSummary = (methodName) => {
      const sub = gyroAll.filter(r => (r.method || r.variant) === methodName);
      if (!sub.length) return null;
      const m1Mean = sub.reduce((a, r) => a + Number(r.M1 || 0), 0) / sub.length;
      const m2Vals = sub.map(r => r.M2_ms).filter(v => v !== null && v !== undefined).map(Number);
      const m2Max = m2Vals.length ? Math.max(...m2Vals) : null;
      const m3Mean = sub.reduce((a, r) => a + Number(r.M3_db || 0), 0) / sub.length;
      const passCnt = sub.filter(r => r.eligible === 'yes').length;
      return { n: sub.length, passCnt, m1Mean, m2Max, m3Mean };
    };
    const nom = calcSummary('Hybrid');
    const deg = calcSummary('Hybrid_degraded');
    if (nom) {
      el('nominal-summary-text').textContent = `M1 = ${nom.m1Mean.toFixed(4)} °/s · Max M2 = ${nom.m2Max !== null ? nom.m2Max.toFixed(3) + ' ms' : 'n/a'} · M3 = ${nom.m3Mean.toFixed(2)} dB`;
      el('nominal-summary-pill').textContent = `${nom.passCnt} / ${nom.n} PASS`;
      el('nominal-summary-pill').className = `pill ${nom.passCnt === nom.n ? 'pill-green' : 'pill-amber'}`;
    }
    if (deg) {
      el('degraded-summary-text').textContent = `M1 = ${deg.m1Mean.toFixed(4)} °/s · Max M2 = ${deg.m2Max !== null ? deg.m2Max.toFixed(3) + ' ms' : 'n/a'} · M3 = ${deg.m3Mean.toFixed(2)} dB`;
      el('degraded-summary-pill').textContent = `${deg.passCnt} / ${deg.n} PASS`;
      el('degraded-summary-pill').className = `pill ${deg.passCnt === deg.n ? 'pill-green' : 'pill-amber'}`;
    }
  }

  function renderResults() {
    renderCrossLpfSummary();
    renderFig1();
    renderFig2();
    renderFig3();
    renderHeatmap();
    renderMetricsTable();
    renderNominalDegradedSummary();
  }

  // Sandbox: faithful browser port of src/algorithm/rpm_b3/core.py (tan-bilinear Direct Form I) + hybrid.py (Butterworth 2nd-order LPF 110 Hz)
  function notchCoefficientsCore(freq, Q, fs) {
    const f = Math.min(Math.max(freq, 0.1), fs / 2 - 0.1);
    const gain = 1 / (1 + Math.tan(Math.PI * f / (Q * fs)));
    const b1 = -2 * gain * Math.cos(2 * Math.PI * f / fs);
    const a2 = 2 * gain - 1;
    return { gain, b1, a2, b0: gain, b2: gain, a1: b1, actual: f };
  }
  function butter2LpfCoefficients(fc, fs) {
    const k = Math.tan(Math.PI * fc / fs);
    const norm = 1 / (1 + Math.SQRT2 * k + k * k);
    return {
      b0: k * k * norm,
      b1: 2 * k * k * norm,
      b2: k * k * norm,
      a1: 2 * (k * k - 1) * norm,
      a2: (1 - Math.SQRT2 * k + k * k) * norm
    };
  }
  function runBiquadDynamic(input, fs, Q, omega, K, degraded) {
    let y = input.slice();
    const delaySamples = Math.max(0, Math.round(0.002 * fs));
    let rngState = 123456789, spare = null;
    const uniform = () => { rngState = (1664525 * rngState + 1013904223) >>> 0; return (rngState + 1) / 4294967297; };
    const randn = () => {
      if (spare !== null) { const v = spare; spare = null; return v; }
      let u = uniform(), v = uniform();
      if (u < 1e-12) u = 1e-12;
      const mag = Math.sqrt(-2 * Math.log(u));
      spare = mag * Math.sin(2 * Math.PI * v);
      return mag * Math.cos(2 * Math.PI * v);
    };
    // Build motor speed profile (with optional degrade() matching core.py: 2 ms lag + 1% Gaussian)
    const motorHz = input.map((_, n) => {
      const idx = degraded ? Math.max(n - delaySamples, 0) : n;
      const base = omega * (1 + 0.004 * Math.sin(2 * Math.PI * 0.45 * idx / fs));
      return (degraded ? base * (1 + 0.01 * randn()) : base) / (2 * Math.PI);
    });
    // Direct Form I cascade per harmonic, matching core.py (steady-state init & Nyquist bypass)
    for (let k = 1; k <= K; k++) {
      const out = new Array(y.length);
      let x1 = y[0], x2 = y[0], y1 = y[0], y2 = y[0];
      for (let i = 0; i < y.length; i++) {
        const xi = y[i];
        const f0 = k * motorHz[i];
        let yi;
        if (f0 > 0 && f0 < fs / 2) {
          const c = notchCoefficientsCore(f0, Q, fs);
          yi = c.gain * (xi + x2) + c.b1 * (x1 - y1) - c.a2 * y2;
        } else {
          yi = xi;
          x1 = x2 = y1 = y2 = xi;
        }
        out[i] = yi;
        x2 = x1; x1 = xi;
        y2 = y1; y1 = yi;
      }
      y = out;
    }
    // Stage 2: causal 2nd-order Butterworth LPF at 110 Hz (steady-state DF1 init)
    const lpf = butter2LpfCoefficients(110, fs);
    const out = new Array(y.length);
    let lx1 = y[0], lx2 = y[0], ly1 = y[0], ly2 = y[0];
    for (let i = 0; i < y.length; i++) {
      const xi = y[i];
      const yi = lpf.b0 * xi + lpf.b1 * lx1 + lpf.b2 * lx2 - lpf.a1 * ly1 - lpf.a2 * ly2;
      out[i] = yi;
      lx2 = lx1; lx1 = xi;
      ly2 = ly1; ly1 = yi;
    }
    return out;
  }
  function dftPower(x, fs, bins = 512) {
    const n = x.length;
    const mean = x.reduce((a, b) => a + b, 0) / n;
    const windowed = x.map((v, i) => (v - mean) * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / (n - 1))));
    const freq = [], power = [];
    for (let k = 0; k < bins; k++) {
      let rr = 0, ii = 0;
      const w = 2 * Math.PI * k / n;
      for (let j = 0; j < n; j++) {
        rr += windowed[j] * Math.cos(w * j);
        ii -= windowed[j] * Math.sin(w * j);
      }
      freq.push(k * fs / n);
      power.push((rr * rr + ii * ii) / (n * n));
    }
    return { freq, power };
  }
  function runSandbox() {
    const Q = Number(el('sandbox-q').value);
    const K = Number(el('sandbox-k').value);
    const omega = Number(el('sandbox-rpm').value);
    const degraded = el('sandbox-degraded').checked;
    const fs = 2000;
    if (!Number.isFinite(Q) || Q <= 0 || !Number.isInteger(K) || K < 1 || K > 3 || !Number.isFinite(omega) || omega <= 0) {
      el('sandbox-message').textContent = 'Please enter Q > 0, integer K in 1–3, and ω > 0.';
      toast('Invalid parameters');
      return;
    }
    if ((omega / (2 * Math.PI)) * K >= fs / 2) {
      el('sandbox-message').textContent = 'Bypassed (≥ fs/2)';
    } else {
      el('sandbox-message').textContent = `Q=${Q} · K=${K} · f0=${(omega / (2 * Math.PI)).toFixed(2)} Hz · ${degraded ? 'Degraded' : 'Nominal'}`;
    }
    if (!window.Plotly) return;
    const n = 2000;
    const t = Array.from({ length: n }, (_, i) => i / fs);
    const f0 = omega / (2 * Math.PI);
    const noise = Array.from({ length: n }, (_, i) => 0.008 * Math.sin(2 * Math.PI * 331 * i / fs) + 0.006 * Math.sin(2 * Math.PI * 421 * i / fs));
    const input = t.map((tt, i) => 0.25 * Math.sin(2 * Math.PI * 32 * tt) + Array.from({ length: K }, (_, j) => (0.16 / (j + 1)) * Math.sin(2 * Math.PI * (j + 1) * f0 * tt)).reduce((a, b) => a + b, 0) + noise[i]);
    const output = runBiquadDynamic(input, fs, Q, omega, K, degraded);
    const freq = Array.from({ length: 501 }, (_, i) => i * fs / 1000);
    const lpf = butter2LpfCoefficients(110, fs);
    const response = freq.map(f => {
      let mag = 1;
      const w = 2 * Math.PI * f / fs, cs = Math.cos(w), sn = Math.sin(w);
      const stages = [
        ...Array.from({ length: K }, (_, j) => (j + 1) * f0)
          .filter(fk => fk > 0 && fk < fs / 2)
          .map(fk => notchCoefficientsCore(fk, Q, fs)),
        lpf
      ];
      for (const c of stages) {
        const nr = c.b0 + c.b1 * cs + c.b2 * Math.cos(2 * w), ni = -c.b1 * sn - c.b2 * Math.sin(2 * w);
        const dr = 1 + c.a1 * cs + c.a2 * Math.cos(2 * w), di = -c.a1 * sn - c.a2 * Math.sin(2 * w);
        mag *= Math.sqrt((nr * nr + ni * ni) / (dr * dr + di * di));
      }
      return 20 * Math.log10(Math.max(mag, 1e-7));
    });
    plot('sandbox-response', [{ type: 'scatter', mode: 'lines', name: '|H(z)| (Notch + LPF110)', x: freq, y: response, line: { color: colors.blue, width: 2 } }], {
      xaxis: { ...baseLayout.xaxis, title: 'Frequency (Hz)', range: [0, 1000], autorange: false, minallowed: 0, maxallowed: 1000 },
      yaxis: { ...baseLayout.yaxis, title: 'Magnitude (dB)', range: [-70, 3], autorange: false },
      margin: { l: 55, r: 12, t: 12, b: 42 }
    });
    const viewN = 500;
    plot('sandbox-time', [
      { type: 'scatter', mode: 'lines', name: 'Input', x: t.slice(0, viewN), y: input.slice(0, viewN), line: { color: colors.slate, width: 1 } },
      { type: 'scatter', mode: 'lines', name: 'Filtered', x: t.slice(0, viewN), y: output.slice(0, viewN), line: { color: colors.blue, width: 1.5 } }
    ], { xaxis: { ...baseLayout.xaxis, title: 'Time (s)' }, yaxis: { ...baseLayout.yaxis, title: 'Amplitude' }, margin: { l: 48, r: 8, t: 12, b: 38 } });
    const p1 = dftPower(input, fs, 1001), p2 = dftPower(output, fs, 1001);
    const sSafe = (arr) => arr.map(v => (v > 0 && Number.isFinite(v)) ? v : null);
    const s1 = sSafe(p1.power), s2 = sSafe(p2.power);
    let sMax = 0;
    for (const v of [...s1, ...s2]) {
      if (v !== null && v > sMax) sMax = v;
    }
    const sHi = sMax > 0 ? Math.ceil(Math.log10(sMax * 2)) : 0;
    const sLo = sHi - 9;
    plot('sandbox-psd', [
      { type: 'scatter', mode: 'lines', name: 'Input', x: p1.freq, y: s1, line: { color: colors.slate, width: 1 } },
      { type: 'scatter', mode: 'lines', name: 'Filtered', x: p2.freq, y: s2, line: { color: colors.teal, width: 1.5 } }
    ], {
      xaxis: { ...baseLayout.xaxis, title: 'Frequency (Hz)', range: [0, 1000], autorange: false, minallowed: 0, maxallowed: 1000 },
      yaxis: { ...baseLayout.yaxis, title: 'Power ((rad/s)²)', type: 'log', exponentformat: 'power', showexponent: 'all', range: [sLo, sHi], autorange: false },
      margin: { l: 64, r: 8, t: 12, b: 38 }
    });
  }

  function renderMath() {
    if (window.renderMathInElement) {
      renderMathInElement(document.body, {
        delimiters: [{ left: '\\[', right: '\\]', display: true }, { left: '\\(', right: '\\)', display: false }],
        throwOnError: false, strict: 'ignore'
      });
    }
  }
  function exportFilteredCsv() {
    const rows = filteredDatasets();
    const headers = ['dataset', 'scenario', 'group', 'profile', 'seed', 'motor_hz_min', 'motor_hz_max', 'gyro_vib_rms', 'acc_vib_rms', 'status'];
    const lines = [headers.join(',')];
    rows.forEach(d => {
      const c = checkById.get(d.id) || {};
      lines.push(headers.map(h => csvEscape(h === 'dataset' ? d.id : h === 'scenario' ? d.scenario : h === 'group' ? d.group : h === 'profile' ? d.profile : h === 'seed' ? d.seed : c[h])).join(','));
    });
    downloadBlob('generator_checks_filtered.csv', '\ufeff' + lines.join('\n'), 'text/csv;charset=utf-8');
  }
  function exportResultsCsv() {
    const heads = ['suite', 'dataset', 'method', 'sensor', 'M0', 'M1', 'M2_ms', 'M3_db', 'eligible'];
    const rows = allEvalRows().map(r => [
      r.suite || '', r.dataset, r.method || r.variant || '', r.sensor,
      r.M0 ?? '', r.M1 ?? '', r.M2_ms ?? 'n/a', r.M3_db ?? '', r.eligible ?? ''
    ]);
    downloadBlob('evaluation_metrics_all.csv', '\ufeff' + [heads.join(','), ...rows.map(r => r.map(csvEscape).join(','))].join('\n'), 'text/csv;charset=utf-8');
  }
  async function refreshFromHttpIfNeeded() {
    if (location.protocol !== 'http:' && location.protocol !== 'https:') return;
    const getJson = async (url) => {
      try {
        const res = await fetch(url, { cache: 'no-store' });
        return res.ok ? await res.json() : null;
      } catch (_) { return null; }
    };
    const [m, exp, sens, base] = await Promise.all([
      getJson(assetUrl('./assets/data/manifest.json')),
      getJson(assetUrl('./assets/data/evaluation_results.json')),
      getJson(assetUrl('./assets/data/sensitivity.json')),
      getJson(assetUrl('./assets/data/baseline_reference.json'))
    ]);
    if (m) manifest = m;
    if (exp) experiments = exp;
    if (sens) sensitivity = sens;
    if (base) baseline = base;
    renderBaseline();
    renderSummary();
    renderDatasetTable();
    renderResults();
  }

  function bind() {
    ['filter-group', 'filter-scenario', 'filter-status', 'filter-search'].forEach(id =>
      el(id).addEventListener(id === 'filter-search' ? 'input' : 'change', renderDatasetTable)
    );
    el('filter-profile').addEventListener('change', () => {
      levelPresetProfiles = null;
      renderDatasetTable();
    });
    const levelConfigs = {
      all: { profiles: null, selectValue: 'all', scenario: 'all' },
      none: { profiles: ['nominal', 'none'], selectValue: 'all', scenario: 'all' },
      mild: { profiles: ['mild'], selectValue: 'mild', scenario: 'all' },
      medium: { profiles: ['medium'], selectValue: 'medium', scenario: 'all' },
      hard: { profiles: ['hard'], selectValue: 'hard', scenario: 'all' },
      mismatch: { profiles: null, selectValue: 'all', scenario: 'motor_mismatch' }
    };
    document.querySelectorAll('[data-level-select]').forEach(btn => btn.addEventListener('click', () => {
      document.querySelectorAll('[data-level-select]').forEach(x => x.classList.toggle('active', x === btn));
      const cfg = levelConfigs[btn.dataset.levelSelect] || levelConfigs.all;
      if (el('filter-group')) el('filter-group').value = 'all';
      if (el('filter-status')) el('filter-status').value = 'all';
      if (el('filter-search')) el('filter-search').value = '';
      if (el('filter-scenario')) el('filter-scenario').value = cfg.scenario;
      levelPresetProfiles = cfg.selectValue === 'all' ? cfg.profiles : null;
      const profSel = el('filter-profile');
      if (profSel) {
        profSel.value = Array.from(profSel.options).some(o => o.value === cfg.selectValue) ? cfg.selectValue : 'all';
      }
      renderDatasetTable();
      const matches = filteredDatasets();
      if (matches.length) {
        const withPreview = matches.find(d => Boolean(dataById[d.id]));
        selectDataset((withPreview || matches[0]).id);
      }
    }));
    document.querySelectorAll('[data-cross-variant]').forEach(btn => btn.addEventListener('click', () => {
      crossVariant = btn.dataset.crossVariant || 'all';
      document.querySelectorAll('[data-cross-variant]').forEach(x => {
        const active = x === btn;
        x.classList.toggle('active', active);
        x.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      renderCrossLpfSummary();
    }));
    el('cross-lpf-scope')?.addEventListener('change', renderCrossLpfSummary);
    document.querySelectorAll('[data-metrics-variant]').forEach(btn => btn.addEventListener('click', () => {
      metricsVariant = btn.dataset.metricsVariant || 'all';
      document.querySelectorAll('[data-metrics-variant]').forEach(x => {
        const active = x === btn;
        x.classList.toggle('active', active);
        x.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      renderMetricsTable();
    }));
    ['metrics-view', 'metrics-suite', 'metrics-sensor'].forEach(id => el(id)?.addEventListener('change', renderMetricsTable));
    el('selected-dataset').addEventListener('change', e => selectDataset(e.target.value));
    ['fig1-dataset', 'fig1-variant', 'results-axis'].forEach(id => el(id)?.addEventListener('change', renderFig1));
    ['fig2-dataset', 'fig2-variant'].forEach(id => el(id)?.addEventListener('change', renderFig2));
    ['fig3-suite', 'fig3-variant'].forEach(id => el(id)?.addEventListener('change', renderFig3));
    el('heatmap-metric')?.addEventListener('change', renderHeatmap);
    el('show-pref').addEventListener('change', () => plotTrajectory(current()));
    el('trajectory-projection').addEventListener('change', () => plotTrajectory(current()));
    document.querySelectorAll('[data-motor-unit]').forEach(b => b.addEventListener('click', () => {
      motorUnit = b.dataset.motorUnit;
      document.querySelectorAll('[data-motor-unit]').forEach(x => x.classList.toggle('active', x === b));
      plotMotor(current());
    }));
    ['gyro-axis', 'acc-axis'].forEach(id => el(id).addEventListener('change', () => drawComponent(id.startsWith('gyro') ? 'gyro' : 'acc')));
    document.querySelectorAll('.component-toggles input').forEach(x => x.addEventListener('change', () => drawComponent(x.closest('.component-toggles').dataset.sensor)));
    el('compare-scenario').addEventListener('change', renderProfileCompare);
    el('download-filtered-csv').addEventListener('click', exportFilteredCsv);
    el('export-results-csv').addEventListener('click', exportResultsCsv);
    el('run-sandbox').addEventListener('click', runSandbox);
    document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', () => {
      const text = b.dataset.copy;
      if (navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(text).then(() => toast('Command copied')).catch(() => fallbackCopy(text));
      } else fallbackCopy(text);
    }));
  }
  function fallbackCopy(text) {
    const input = document.createElement('textarea');
    input.value = text;
    document.body.appendChild(input);
    input.select();
    try { document.execCommand('copy'); toast('Command copied'); } catch (_) { toast('Automatic copy unavailable'); }
    input.remove();
  }

  renderBaseline();
  renderSummary();
  renderDatasetTable();
  bind();
  renderMath();

  const initialTab = location.hash.replace('#', '');
  if (document.getElementById('panel-' + initialTab)) activateTab(initialTab);

  window.addEventListener('load', () => {
    renderMath();
    renderGeneratorPlots();
    runSandbox();
    renderResults();
    refreshFromHttpIfNeeded();
    resizePlots();
  });
})();
