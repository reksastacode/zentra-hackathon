(() => {
  'use strict';

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const C = {
    cyan: '#38bdf8',
    teal: '#2dd4bf',
    ok: '#22c55e',
    warn: '#f59e0b',
    danger: '#ef4444',
    dim: '#64748b',
    muted: '#94a3b8',
    grid: 'rgba(255,255,255,0.05)',
  };

  const TOOLTIP = {
    backgroundColor: '#0a0d14',
    borderColor: 'rgba(255,255,255,.12)',
    borderWidth: 1,
    titleColor: '#f8fafc',
    bodyColor: '#cbd5e1',
    padding: 10,
    displayColors: true,
  };

  const TITLES = {
    overview: 'Overview',
    detail: 'Machine detail',
    spindle: 'Spindle diagnostic',
    registry: 'Device registry',
    service: 'Service log',
    reports: 'Shift reports',
  };

  const DEFAULT_ALERT = 65.2692;
  const DEFAULT_DANGER = 76.8032;

  const DIAG = {
    NORMAL: [
      'Tidak ada indikasi anomali getaran. Spindle beroperasi dalam batas normal.',
      'Lanjutkan operasi. Inspeksi rutin tiap 500 jam.',
    ],
    ALERT: [
      'Deviasi getaran terdeteksi di atas baseline. Cek keseimbangan chuck dan pelumasan bearing.',
      'Jadwalkan inspeksi dalam 7 hari.',
    ],
    DANGER: [
      'Anomali getaran tinggi. Indikasi awal degradasi bearing atau unbalance berat.',
      'Hentikan mesin, inspeksi bearing segera. SLA < 4 jam.',
    ],
    UNKNOWN: ['Menunggu data telemetri dari perangkat.', 'Pastikan node IoT online.'],
  };

  const state = {
    machines: [],
    tickets: [],
    selected: null,
    latest: null,
    logRows: [],
    waveform: null,
    view: 'overview',
    charts: { trend: null },
    ws: null,
    wsRetry: 0,
    detailToken: 0,
    reportMachines: new Set(),
    reportRows: [],
    ticketKey: '',
    reportKey: '',
  };

  const fmt = (value, digits = 1) => {
    if (value === null || value === undefined || value === '') return '—';
    const n = Number(value);
    return Number.isFinite(n) ? n.toFixed(digits) : '—';
  };

  const numSize = (text) => {
    const len = String(text).length;
    return len > 8 ? 'is-xlong' : len > 6 ? 'is-long' : '';
  };

  const esc = (value) =>
    String(value ?? '').replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    })[ch]);

  const setText = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  };

  function timeLabel(ts, withDate = false) {
    if (!ts) return '—';
    const d = new Date(Number(ts));
    if (Number.isNaN(d.getTime())) return '—';
    const time = d.toLocaleTimeString('id-ID', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
    if (!withDate) return time;
    return `${d.toLocaleDateString('id-ID', { day: '2-digit', month: 'short' })} ${time}`;
  }

  function bucketLabel(ts) {
    if (!ts) return '';
    const d = new Date(Number(ts));
    return d.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
  }

  function ago(ts) {
    if (!ts) return '—';
    const seconds = Math.max(0, (Date.now() - Number(ts)) / 1000);
    if (seconds < 8) return 'baru saja';
    if (seconds < 60) return `${Math.floor(seconds)} dtk lalu`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)} mnt lalu`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)} jam lalu`;
    return `${Math.floor(seconds / 86400)} hari lalu`;
  }

  function formatUptime(seconds) {
    if (seconds === null || seconds === undefined) return '—';
    const s = Math.max(0, Math.floor(Number(seconds)));
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (d) return `${d}h ${h}j`;
    if (h) return `${h}j ${m}m`;
    return `${m}m ${s % 60}s`;
  }

  function debounce(fn, wait) {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), wait);
    };
  }

  async function api(url, options = {}) {
    const res = await fetch(url, { cache: 'no-store', ...options });
    if (!res.ok) {
      let detail = `${res.status} ${res.statusText}`;
      try {
        const body = await res.json();
        if (typeof body.detail === 'string') detail = body.detail;
        else if (body.detail) detail = JSON.stringify(body.detail);
      } catch {
        /* keep status text */
      }
      throw new Error(detail);
    }
    return res.json();
  }

  function statusTone(status) {
    return { NORMAL: 'ok', ALERT: 'warn', DANGER: 'danger' }[status] || 'ghost';
  }

  function statusColor(status) {
    return { NORMAL: C.ok, ALERT: C.warn, DANGER: C.danger }[status] || C.dim;
  }

  function healthTone(health) {
    if (health === null || health === undefined) return 'ghost';
    if (health >= 70) return 'ok';
    if (health >= 40) return 'warn';
    return 'danger';
  }

  function healthFrom(score, thrAlert, thrDanger, temp) {
    if (score === null || score === undefined) return null;
    const alert = Number(thrAlert || DEFAULT_ALERT);
    const danger = Number(thrDanger || DEFAULT_DANGER);
    const s = Number(score);
    if (!Number.isFinite(s)) return null;
    let health;
    if (s <= 0) health = 100;
    else if (s < alert) health = 100 - 30 * (s / Math.max(alert, 1e-6));
    else if (s < danger) health = 70 - 40 * ((s - alert) / Math.max(danger - alert, 1e-6));
    else health = 30 * Math.max(0, 1 - (s - danger) / Math.max(danger, 1e-6));
    if (temp !== null && temp !== undefined) {
      if (Number(temp) > 60) health = Math.min(health, 40);
      else if (Number(temp) > 45) health = Math.min(health, 70);
    }
    return Math.round(Math.max(0, Math.min(100, health)) * 10) / 10;
  }

  function diagnosis(status) {
    const [diag, action] = DIAG[status] || DIAG.UNKNOWN;
    return { diag, action };
  }

  function decorate(row) {
    const m = { ...row };
    const x = m.rms_x;
    const y = m.rms_y;
    const z = m.rms_z;
    if ([x, y, z].every((v) => v !== null && v !== undefined && Number.isFinite(Number(v)))) {
      m.v_rms_g = Math.round(Math.hypot(Number(x), Number(y), Number(z)) * 10000) / 10000;
      m.n1_rms_g = Math.round(Math.hypot(Number(x), Number(y)) * 10000) / 10000;
    }
    const status = m.status || 'UNKNOWN';
    if (status !== 'UNKNOWN' && (m.health_index === null || m.health_index === undefined)) {
      m.health_index = healthFrom(m.score, m.thr_alert, m.thr_danger, m.temp_c);
    }
    if (!m.diag) {
      const d = diagnosis(status);
      m.diag = d.diag;
      m.action = d.action;
    }
    return m;
  }

  function machineById(id) {
    return state.machines.find((m) => m.id === id);
  }

  // ---------- navigation ----------

  function switchView(view) {
    state.view = view;
    $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.view === view));
    $$('.view').forEach((v) => v.classList.add('hidden'));
    const section = document.getElementById(`view-${view}`);
    if (section) section.classList.remove('hidden');
    setText('page-title', TITLES[view] || 'ZENTRA');
    document.body.dataset.view = view;

    if (view === 'overview') renderOverview();
    else if (view === 'detail') {
      requestAnimationFrame(() => {
        drawGauge();
        drawWaveform();
        if (state.charts.trend) state.charts.trend.resize();
      });
    } else if (view === 'spindle') renderSpindle();
    else if (view === 'registry') renderRegistry();
    else if (view === 'service') {
      renderTicketMachines();
      loadTickets();
    } else if (view === 'reports') {
      initReportDates();
      renderReportPicker(true);
    }
  }

  function setupNav() {
    $$('.nav-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (btn.dataset.view === 'detail') return;
        switchView(btn.dataset.view);
      });
    });
    $('#detail-back')?.addEventListener('click', () => switchView('overview'));
  }

  // ---------- clock ----------

  function setupClock() {
    const clock = document.getElementById('clock');
    if (!clock) return;
    const tick = () => {
      clock.textContent = `${new Date().toLocaleTimeString('id-ID', { hour12: false })} WIB`;
    };
    tick();
    setInterval(tick, 1000);
  }

  // ---------- fleet ----------

  function sortMachines(list) {
    const rank = { DANGER: 0, ALERT: 1, UNKNOWN: 2, NORMAL: 3 };
    return [...list].sort(
      (a, b) => (rank[a.status] ?? 2) - (rank[b.status] ?? 2) || String(a.name).localeCompare(String(b.name)),
    );
  }

  function kpi() {
    const online = state.machines.filter((m) => m.online);
    const healthy = online.filter((m) => m.health_index !== null && m.health_index !== undefined);
    return {
      total: state.machines.length,
      normal: online.filter((m) => m.status === 'NORMAL').length,
      action: online.filter((m) => m.status === 'ALERT' || m.status === 'DANGER').length,
      health: healthy.length
        ? healthy.reduce((sum, m) => sum + Number(m.health_index), 0) / healthy.length
        : null,
    };
  }

  function renderOverview() {
    const stats = kpi();
    setText('kpi-total', stats.total);
    setText('kpi-normal', stats.normal);
    setText('kpi-action', stats.action);
    setText('kpi-health', stats.health === null ? '—' : `${stats.health.toFixed(0)}%`);

    const grid = document.getElementById('fleet-grid');
    const empty = document.getElementById('overview-empty');
    if (!grid) return;
    if (!state.machines.length) {
      grid.innerHTML = '';
      empty?.classList.remove('hidden');
      return;
    }
    empty?.classList.add('hidden');
    grid.innerHTML = sortMachines(state.machines).map(fleetCard).join('');
  }

  function fleetCard(m) {
    const status = m.status || 'UNKNOWN';
    const tone = statusTone(status);
    const health = m.health_index;
    const score = status === 'UNKNOWN' ? '—' : fmt(m.score, 1);
    const temp = status === 'UNKNOWN' ? '—' : fmt(m.temp_c, 1);
    const n1 = Number(m.n1_rms_g);
    const color = statusColor(status);
    return `
      <article class="fleet-card ${m.online ? '' : 'is-offline'}" data-machine="${esc(m.id)}">
        <div class="fleet-top">
          <div class="fleet-name">
            <h3>${esc(m.name || m.id)}</h3>
            <p>${esc(m.machine_type || 'Machine')} · ${esc(m.id)}</p>
          </div>
          <span class="chip ${tone}">${esc(status)}</span>
        </div>
        <div class="fleet-metrics">
          <div><span>Health</span><strong class="tone-${healthTone(health)}">${health === null || health === undefined ? '—' : `${Number(health).toFixed(0)}%`}</strong></div>
          <div><span>Skor PCA</span><strong class="${numSize(score)}">${score}</strong></div>
          <div><span>Suhu</span><strong>${temp}${temp === '—' ? '' : '°'}</strong></div>
        </div>
        <div class="mini-bars">
          <div><span>N1</span><i><b style="width:${n1 ? Math.min(100, (n1 / 2) * 100) : 0}%;background:${color}"></b></i><em>${fmt(m.n1_rms_g, 3)} g</em></div>
        </div>
        <footer>
          <span class="dot ${m.online ? 'live' : 'down'}"></span>
          ${m.online ? `Online · ${ago(m.last_seen)}` : 'Offline'}
          <button class="fleet-open" type="button" data-open-machine="${esc(m.id)}">Detail</button>
          <button class="fleet-delete" type="button" data-delete-machine="${esc(m.id)}" aria-label="Hapus mesin ${esc(m.name || m.id)}">Hapus</button>
        </footer>
      </article>`;
  }

  async function deleteMachine(id) {
    const machine = machineById(id);
    if (!machine || !window.confirm(`Hapus mesin “${machine.name || id}” beserta seluruh telemetri dan tiketnya? Data ini tidak bisa dipulihkan.`)) return;
    try {
      await api(`/api/machines/${encodeURIComponent(id)}`, { method: 'DELETE' });
      state.machines = state.machines.filter((m) => m.id !== id);
      if (state.selected === id) {
        state.selected = null;
        state.latest = null;
        state.detailToken += 1;
        switchView('overview');
      }
      renderOverview();
      window.alert('Mesin dan data terkait dihapus.');
    } catch (error) {
      window.alert(`Mesin gagal dihapus: ${error.message}`);
    }
  }

  // ---------- detail ----------

  function openMachine(id) {
    const machine = machineById(id);
    if (!machine) return;
    state.selected = id;
    state.latest = machine;
    state.logRows = [];
    state.waveform = null;
    switchView('detail');
    renderDetailHeader(machine);
    applyDetail(machine);
    drawWaveform();
    const token = ++state.detailToken;
    Promise.allSettled([
      loadLatest(id, token),
      loadWave(id, token),
      loadTrend(id),
      loadLog(id, token),
    ]);
  }

  function renderDetailHeader(m) {
    if (!m) return;
    setText('detail-kicker', `${m.machine_type || 'Machine'} · ${m.axis_type || '—'}`);
    setText('detail-name', m.name || m.id);
    setText('detail-sub', `${m.id}${m.ip_addr ? ` · ${m.ip_addr}` : ''}`);
    const chip = document.getElementById('detail-status');
    if (chip) {
      const status = m.status || 'UNKNOWN';
      chip.className = `chip ${statusTone(status)}`;
      chip.textContent = status;
    }
    const provisional = document.getElementById('detail-provisional');
    if (provisional) {
      const calib = String(m.calib || '').toLowerCase();
      provisional.classList.toggle('hidden', !calib || calib === 'calibrated' || calib === 'bench');
    }
  }

  function setRing(id, value, max, color, digits) {
    const el = document.getElementById(id);
    if (!el) return;
    const valueEl = el.querySelector('strong');
    const n = Number(value);
    if (value === null || value === undefined || !Number.isFinite(n)) {
      el.style.setProperty('--p', 0);
      el.style.setProperty('--c', C.dim);
      if (valueEl) valueEl.textContent = '—';
      return;
    }
    el.style.setProperty('--p', Math.max(0, Math.min(100, (n / max) * 100)));
    el.style.setProperty('--c', color);
    if (valueEl) valueEl.textContent = fmt(n, digits);
  }

  function applyDetail(m) {
    if (!m) return;
    state.latest = m;
    const status = m.status || 'UNKNOWN';
    const offline = status === 'UNKNOWN';
    document.body.dataset.status = status;

    const scoreText = offline ? '—' : fmt(m.score, 1);
    setText('score', scoreText);
    const scoreEl = document.getElementById('score');
    if (scoreEl) {
      scoreEl.classList.toggle('is-long', numSize(scoreText) === 'is-long');
      scoreEl.classList.toggle('is-xlong', numSize(scoreText) === 'is-xlong');
    }
    const scaleMax = Math.max(100, Number(m.thr_danger ?? DEFAULT_DANGER) * 1.35);
    const overflow = document.getElementById('score-overflow');
    if (overflow) {
      const outOfScale = !offline && Number.isFinite(Number(m.score)) && Number(m.score) > scaleMax;
      overflow.classList.toggle('hidden', !outOfScale);
    }
    setText('status-text', offline ? 'MENUNGGU' : status);
    setText('thr-alert', fmt(m.thr_alert ?? DEFAULT_ALERT, 1));
    setText('thr-danger', fmt(m.thr_danger ?? DEFAULT_DANGER, 1));
    setText(
      'detail-health',
      m.health_index === null || m.health_index === undefined ? '—' : `${Number(m.health_index).toFixed(0)}%`,
    );
    setText('last-update', m.ts ? `${timeLabel(m.ts)} · ${ago(m.ts)}` : '—');

    const chip = document.getElementById('detail-status-chip');
    if (chip) {
      chip.className = `chip ${statusTone(status)}`;
      chip.textContent = status;
    }

    const temp = offline ? null : m.temp_c;
    const tempColor = Number(temp) > 60 ? C.danger : Number(temp) > 45 ? C.warn : C.ok;
    setRing('ring-temp', temp, 80, tempColor, 1);
    setRing('ring-n1', offline ? null : m.n1_rms_g, 2, statusColor(status), 3);

    const banner = document.getElementById('detail-banner');
    if (banner) {
      const showBanner = status === 'ALERT' || status === 'DANGER';
      banner.classList.toggle('hidden', !showBanner);
      if (showBanner) {
        banner.className = `banner ${status.toLowerCase()}`;
        setText('banner-title', `Perlu tindakan — ${status}`);
        setText('banner-text', m.diag || diagnosis(status).diag);
        setText('banner-sla', status === 'DANGER' ? 'SLA < 4 jam' : 'Jadwalkan ≤ 7 hari');
      }
    }

    const d = diagnosis(status);
    setText('diag-text', m.diag || d.diag);
    setText('action-text', m.action || d.action);
    const diagChip = document.getElementById('diag-chip');
    if (diagChip) {
      diagChip.className = `chip ${statusTone(status)}`;
      diagChip.textContent = status;
    }
    const ticketBtn = document.getElementById('create-ticket-btn');
    if (ticketBtn) ticketBtn.dataset.machine = m.id;

    drawGauge();
  }

  async function loadLatest(id, token) {
    try {
      const row = await api(`/api/machines/${encodeURIComponent(id)}/latest`);
      if (token !== state.detailToken || state.selected !== id) return;
      const m = decorate({ ...machineById(id), ...row, id, online: 1 });
      renderDetailHeader(m);
      applyDetail(m);
    } catch {
      /* machine has no telemetry yet */
    }
  }

  async function loadWave(id, token) {
    try {
      const wave = await api(`/api/machines/${encodeURIComponent(id)}/waveform/latest`);
      if (token !== state.detailToken || state.selected !== id) return;
      state.waveform = wave;
      setText('wave-status', wave.status || '—');
      drawWaveform();
    } catch {
      if (token === state.detailToken && state.selected === id) {
        state.waveform = null;
        setText('wave-status', '—');
        drawWaveform();
      }
    }
  }

  async function loadLog(id, token) {
    try {
      const rows = await api(
        `/api/machines/${encodeURIComponent(id)}/telemetry?minutes=1440&limit=80`,
      );
      if (token !== state.detailToken || state.selected !== id) return;
      state.logRows = Array.isArray(rows) ? rows.slice().reverse() : [];
      renderLog();
    } catch {
      if (token === state.detailToken) {
        state.logRows = [];
        renderLog();
      }
    }
  }

  function logRow(r) {
    const status = r.status || 'UNKNOWN';
    return `<tr>
      <td>${timeLabel(r.ts, true)}</td>
      <td><span class="chip ${statusTone(status)}">${esc(status)}</span></td>
      <td>${fmt(r.score, 1)}</td>
      <td>${fmt(r.rms_x, 3)}</td>
      <td>${fmt(r.rms_y, 3)}</td>
      <td>${fmt(r.rms_z, 3)}</td>
      <td>${fmt(r.temp_c, 1)}</td>
    </tr>`;
  }

  function renderLog() {
    const body = document.getElementById('detail-log-body');
    if (!body) return;
    if (!state.logRows.length) {
      body.innerHTML = '<tr><td colspan="7" class="table-empty">Belum ada telemetri.</td></tr>';
    } else {
      body.innerHTML = state.logRows.slice(0, 14).map(logRow).join('');
    }
    setText('detail-log-note', `${state.logRows.length} data terakhir · 24 jam`);
  }

  function appendLog(row) {
    if (!row || !row.ts) return;
    if (state.logRows[0] && Number(state.logRows[0].ts) === Number(row.ts)) return;
    state.logRows.unshift(row);
    if (state.logRows.length > 80) state.logRows.pop();
    if (state.view === 'detail') renderLog();
  }

  // ---------- gauge ----------

  function drawGauge() {
    const canvas = document.getElementById('gauge');
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const w = rect.width;
    const h = rect.height;
    ctx.clearRect(0, 0, w, h);

    const cx = w / 2;
    const cy = h * 0.6;
    const r = Math.min(w * 0.34, h * 0.46);
    const start = Math.PI * 0.75;
    const end = Math.PI * 2.25;
    const sweep = end - start;

    const latest = state.latest;
    const alert = Number(latest?.thr_alert ?? DEFAULT_ALERT);
    const danger = Number(latest?.thr_danger ?? DEFAULT_DANGER);
    const score = Number(latest?.score);
    const status = latest?.status || 'UNKNOWN';
    const max = Math.max(100, danger * 1.35);

    ctx.lineWidth = 12;
    ctx.lineCap = 'butt';
    ctx.strokeStyle = 'rgba(255,255,255,0.06)';
    ctx.beginPath();
    ctx.arc(cx, cy, r, start, end);
    ctx.stroke();

    const gap = 0.012;
    const zones = [
      [0, alert, C.ok],
      [alert, danger, C.warn],
      [danger, max, C.danger],
    ];
    for (const [a, b, color] of zones) {
      if (b <= a) continue;
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.9;
      ctx.beginPath();
      ctx.arc(cx, cy, r, start + sweep * (a / max) + gap, start + sweep * (b / max) - gap);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;

    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(255,255,255,0.16)';
    for (let v = 0; v <= max; v += max / 8) {
      const angle = start + sweep * (v / max);
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(angle) * (r - 18), cy + Math.sin(angle) * (r - 18));
      ctx.lineTo(cx + Math.cos(angle) * (r - 24), cy + Math.sin(angle) * (r - 24));
      ctx.stroke();
    }

    for (const [value, color] of [
      [alert, C.warn],
      [danger, C.danger],
    ]) {
      if (!Number.isFinite(value)) continue;
      const angle = start + sweep * Math.min(value / max, 1);
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(angle) * (r - 26), cy + Math.sin(angle) * (r - 26));
      ctx.lineTo(cx + Math.cos(angle) * (r + 10), cy + Math.sin(angle) * (r + 10));
      ctx.stroke();
    }

    if (Number.isFinite(score) && status !== 'UNKNOWN') {
      const angle = start + sweep * Math.min(Math.max(score / max, 0), 1);
      const mx = cx + Math.cos(angle) * r;
      const my = cy + Math.sin(angle) * r;
      const glow = statusColor(status);
      ctx.shadowColor = glow;
      ctx.shadowBlur = 14;
      ctx.fillStyle = '#f8fafc';
      ctx.beginPath();
      ctx.arc(mx, my, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.strokeStyle = glow;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(mx, my, 8, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  // ---------- waveform ----------

  function drawWaveform() {
    const canvas = document.getElementById('wave-canvas');
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const W = rect.width;
    const H = rect.height;
    ctx.clearRect(0, 0, W, H);

    const pad = { l: 46, r: 24, t: 14, b: 26 };
    const plotW = W - pad.l - pad.r;
    const plotH = H - pad.t - pad.b;
    const wave = state.waveform;

    let n = 0;
    let xs = null;
    let ys = null;
    let zs = null;
    let yMax = 1;

    if (wave && wave.data) {
      try {
        const raw = atob(wave.data);
        n = Math.floor(raw.length / 6);
        const view = new DataView(new ArrayBuffer(raw.length));
        for (let i = 0; i < raw.length; i++) view.setUint8(i, raw.charCodeAt(i));
        const scale = Number(wave.scale_g) || 0.0039;
        xs = new Float32Array(n);
        ys = new Float32Array(n);
        zs = new Float32Array(n);
        let maxAbs = 0.05;
        for (let i = 0; i < n; i++) {
          xs[i] = view.getInt16(i * 6, true) * scale;
          ys[i] = view.getInt16(i * 6 + 2, true) * scale;
          zs[i] = view.getInt16(i * 6 + 4, true) * scale;
          maxAbs = Math.max(maxAbs, Math.abs(xs[i]), Math.abs(ys[i]), Math.abs(zs[i]));
        }
        yMax = Math.max(0.2, Math.ceil(maxAbs * 10) / 10);
      } catch (err) {
        console.warn('waveform decode failed', err);
        n = 0;
      }
    }

    ctx.strokeStyle = 'rgba(255,255,255,0.055)';
    ctx.lineWidth = 1;
    ctx.font = '9px ui-monospace, monospace';
    ctx.fillStyle = C.muted;

    for (let i = 0; i <= 4; i++) {
      const y = pad.t + (plotH * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(pad.l + plotW, y);
      ctx.stroke();
      const value = yMax - (2 * yMax * i) / 4;
      ctx.textAlign = 'right';
      ctx.fillText(`${value >= 0 ? '+' : ''}${value.toFixed(1)}`, pad.l - 8, y + 3);
    }

    for (let i = 0; i <= 5; i++) {
      const x = pad.l + (plotW * i) / 5;
      ctx.beginPath();
      ctx.moveTo(x, pad.t);
      ctx.lineTo(x, pad.t + plotH);
      ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillText(`${i * 100}`, x, pad.t + plotH + 16);
    }
    ctx.textAlign = 'left';
    ctx.fillText('ms', pad.l + plotW + 6, pad.t + plotH + 16);

    ctx.save();
    ctx.translate(12, pad.t + plotH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = 'center';
    ctx.fillText('g', 0, 0);
    ctx.restore();

    if (!n || !xs) {
      ctx.fillStyle = C.muted;
      ctx.textAlign = 'center';
      ctx.font = '11px "Poppins", sans-serif';
      ctx.fillText('Menunggu waveform dari perangkat', pad.l + plotW / 2, pad.t + plotH / 2);
      return;
    }

    const xAt = (i) => pad.l + (plotW * i) / (n - 1);
    const yAt = (v) => pad.t + plotH / 2 - (v / yMax) * (plotH / 2);

    const drawLine = (data, color) => {
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const x = xAt(i);
        const y = yAt(data[i]);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.2;
      ctx.globalAlpha = 0.9;
      ctx.stroke();
    };

    drawLine(xs, C.cyan);
    drawLine(ys, C.warn);
    drawLine(zs, C.teal);
    ctx.globalAlpha = 1;
  }

  // ---------- trend chart ----------

  function initChart() {
    if (!window.Chart) {
      console.error('Chart.js belum termuat');
      return;
    }
    const canvas = document.getElementById('detail-chart');
    if (!canvas) return;
    state.charts.trend = new Chart(canvas, {
      type: 'line',
      data: {
        labels: [],
        datasets: [
          {
            label: 'Skor',
            data: [],
            borderColor: C.cyan,
            backgroundColor: 'rgba(56,189,248,.10)',
            fill: true,
            yAxisID: 'y',
          },
          { label: 'Suhu', data: [], borderColor: C.teal, yAxisID: 'y1', borderWidth: 1.5 },
          {
            label: 'Alert',
            data: [],
            borderColor: C.warn,
            borderDash: [5, 4],
            borderWidth: 1,
            pointRadius: 0,
            yAxisID: 'y',
          },
          {
            label: 'Danger',
            data: [],
            borderColor: C.danger,
            borderDash: [5, 4],
            borderWidth: 1,
            pointRadius: 0,
            yAxisID: 'y',
          },
          {
            label: '45 °C',
            data: [],
            borderColor: 'rgba(148,163,184,.45)',
            borderDash: [2, 3],
            borderWidth: 1,
            pointRadius: 0,
            yAxisID: 'y1',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { display: false }, tooltip: TOOLTIP },
        scales: {
          x: {
            grid: { color: C.grid, drawTicks: false },
            ticks: { color: C.muted, maxTicksLimit: 8, font: { size: 9 } },
            border: { display: false },
          },
          y: {
            min: 0,
            max: 100,
            grid: { color: C.grid },
            ticks: { color: C.muted, maxTicksLimit: 5, font: { size: 9 } },
            border: { display: false },
          },
          y1: {
            position: 'right',
            min: 20,
            max: 60,
            grid: { display: false },
            ticks: { color: C.muted, maxTicksLimit: 5, font: { size: 9 } },
            border: { display: false },
          },
        },
        elements: {
          line: { tension: 0.28, borderWidth: 2 },
          point: { radius: 0, hitRadius: 8 },
        },
      },
    });
  }

  async function loadTrend(id) {
    try {
      const rows = await api(`/api/machines/${encodeURIComponent(id)}/aggregates?hours=24`);
      if (state.selected !== id) return;
      renderTrend(Array.isArray(rows) ? rows : []);
    } catch {
      if (state.selected === id) renderTrend([]);
    }
  }

  function renderTrend(rows) {
    const chart = state.charts.trend;
    if (!chart) return;
    const alert = Number(state.latest?.thr_alert ?? DEFAULT_ALERT);
    const danger = Number(state.latest?.thr_danger ?? DEFAULT_DANGER);
    const labels = rows.map((r) => bucketLabel(r.bucket_ts));
    const scores = rows.map((r) => r.score_avg).filter((v) => v !== null && v !== undefined);
    const temps = rows.map((r) => r.temp_avg).filter((v) => v !== null && v !== undefined);
    const maxScore = Math.max(100, Math.ceil((Math.max(danger * 1.3, ...scores) || 0) / 20) * 20);
    const maxTemp = Math.max(60, Math.ceil((Math.max(45, ...temps) + 5) / 10) * 10);

    chart.options.scales.y.max = maxScore;
    chart.options.scales.y1.max = maxTemp;
    chart.data.labels = labels;
    chart.data.datasets[0].data = rows.map((r) => r.score_avg);
    chart.data.datasets[1].data = rows.map((r) => r.temp_avg);
    chart.data.datasets[2].data = labels.map(() => alert);
    chart.data.datasets[3].data = labels.map(() => danger);
    chart.data.datasets[4].data = labels.map(() => 45);
    chart.update('none');
  }

  // ---------- spindle ----------

  function renderSpindle() {
    const grid = document.getElementById('spindle-grid');
    if (!grid) return;
    if (!state.machines.length) {
      grid.innerHTML = '<p class="muted">Belum ada mesin terdaftar.</p>';
      return;
    }
    grid.innerHTML = sortMachines(state.machines).map(spindleCard).join('');
  }

  function spindleGauge(label, value, max, color, digits, unit) {
    const n = Number(value);
    const valid = value !== null && value !== undefined && Number.isFinite(n);
    const p = valid ? Math.max(0, Math.min(100, (n / max) * 100)) : 0;
    const text = valid ? fmt(n, digits) : '—';
    return `<div class="spindle-gauge">
      <div class="spindle-gauge-ring" style="--p:${p};--c:${color}">
        <div><strong class="${numSize(text)}">${text}</strong>${unit ? `<span>${unit}</span>` : ''}</div>
      </div>
      <span class="spindle-gauge-label">${label}</span>
    </div>`;
  }

  function spindleCard(m) {
    const status = m.status || 'UNKNOWN';
    const offline = status === 'UNKNOWN';
    const temp = offline ? null : m.temp_c;
    const tempNumber = Number(temp);
    const tempColor = temp === null || temp === undefined || !Number.isFinite(tempNumber)
      ? C.dim
      : tempNumber > 60 ? C.danger : tempNumber > 45 ? C.warn : C.ok;
    const pcaColor = statusColor(status);
    const health = m.health_index;
    return `<article class="panel spindle-card">
      <header class="spindle-head">
        <div>
          <p class="kicker">${esc(m.machine_type || 'Machine')} · ${esc(m.axis_type || '—')}</p>
          <h3>${esc(m.name || m.id)}</h3>
        </div>
        <span class="chip ${statusTone(status)}">${esc(status)}</span>
      </header>
      <div class="spindle-gauge-row">
        ${spindleGauge('Getaran N1', offline ? null : m.n1_rms_g, 2, pcaColor, 3, 'g')}
        ${spindleGauge('Skor PCA', offline ? null : m.score, 100, pcaColor, 1, '')}
        ${spindleGauge('Suhu', temp, 80, tempColor, 1, '°C')}
      </div>
      <dl class="spindle-meta">
        <div><dt>Health index</dt><dd>${health === null || health === undefined ? '—' : `${Number(health).toFixed(0)}%`}</dd></div>
        <div><dt>Update</dt><dd>${ago(m.last_seen)}</dd></div>
      </dl>
      <button class="btn ghost full" data-machine="${esc(m.id)}" type="button">Buka detail</button>
    </article>`;
  }

  // ---------- registry ----------

  function renderRegistry() {
    const body = document.getElementById('registry-body');
    if (!body) return;
    const term = (document.getElementById('registry-search')?.value || '').trim().toLowerCase();
    const rows = state.machines.filter((m) =>
      !term || [m.name, m.id, m.ip_addr, m.machine_type].some((v) => String(v || '').toLowerCase().includes(term)),
    );
    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="7" class="table-empty">${state.machines.length ? 'Tidak ada perangkat yang cocok.' : 'Belum ada perangkat terdaftar.'}</td></tr>`;
      return;
    }
    body.innerHTML = rows.map((m) => {
      const status = m.status || 'UNKNOWN';
      return `<tr>
        <td><button class="link-btn" data-machine="${esc(m.id)}" type="button">${esc(m.name || m.id)}</button><small>${esc(m.machine_type || '—')}</small></td>
        <td>${esc(m.id)}</td>
        <td>${esc(m.ip_addr || '—')}</td>
        <td>${esc(m.axis_type || '—')}</td>
        <td><span class="chip ${statusTone(status)}">${esc(status)}</span></td>
        <td>${m.last_seen ? ago(m.last_seen) : '—'}</td>
        <td>${esc(m.fw || '—')}</td>
      </tr>`;
    }).join('');
  }

  function setupSearch() {
    document.getElementById('registry-search')?.addEventListener('input', renderRegistry);
  }

  // ---------- tickets ----------

  function renderTicketMachines() {
    const select = document.getElementById('ticket-machine');
    if (!select) return;
    const key = state.machines.map((m) => `${m.id}:${m.name || ''}`).join('|');
    if (key === state.ticketKey) return;
    const current = select.value;
    select.innerHTML = state.machines.length
      ? state.machines.map((m) => `<option value="${esc(m.id)}">${esc(m.name || m.id)}</option>`).join('')
      : '<option value="">Belum ada mesin</option>';
    if (state.machines.some((m) => m.id === current)) select.value = current;
    state.ticketKey = key;
  }

  async function loadTickets() {
    try {
      const rows = await api('/api/tickets');
      state.tickets = Array.isArray(rows) ? rows : [];
      renderTickets();
    } catch (err) {
      console.warn('tickets fetch failed', err);
    }
  }

  function priorityChip(priority) {
    const tone = { low: 'ghost', medium: '', high: 'warn', critical: 'danger' }[priority] ?? '';
    return `<span class="chip ${tone}">${esc(priority)}</span>`;
  }

  function renderTickets() {
    const body = document.getElementById('ticket-body');
    if (!body) return;
    const open = state.tickets.filter((t) => t.status !== 'closed').length;
    setText('ticket-count', `${open} aktif · ${state.tickets.length} total`);
    if (!state.tickets.length) {
      body.innerHTML = '<tr><td colspan="7" class="table-empty">Belum ada work order.</td></tr>';
      return;
    }
    body.innerHTML = state.tickets.map((t) => `<tr>
      <td>${timeLabel(t.created_at, true)}</td>
      <td>${esc(t.machine_name || t.machine_id)}</td>
      <td><strong>${esc(t.title)}</strong>${t.detail ? `<small>${esc(t.detail)}</small>` : ''}</td>
      <td>${priorityChip(t.priority)}</td>
      <td>${esc(t.assignee || '—')}</td>
      <td>
        <select class="status-select" data-ticket="${t.id}" aria-label="Status work order">
          ${['open', 'in_progress', 'closed'].map((s) => `<option value="${s}" ${t.status === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}
        </select>
      </td>
      <td>${t.status === 'closed' ? '' : `<button class="btn ghost sm" data-close-ticket="${t.id}" type="button">Tutup</button>`}</td>
    </tr>`).join('');
  }

  async function patchTicket(id, patch) {
    try {
      const updated = await api(`/api/tickets/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      const index = state.tickets.findIndex((t) => t.id === Number(id));
      if (index >= 0) Object.assign(state.tickets[index], updated);
      renderTickets();
      setText('ticket-error', '');
    } catch (err) {
      setText('ticket-error', `Gagal memperbarui work order: ${err.message}`);
    }
  }

  function setupTickets() {
    const form = document.getElementById('ticket-form');
    form?.addEventListener('submit', async (event) => {
      event.preventDefault();
      const error = document.getElementById('ticket-error');
      if (error) error.textContent = '';
      const machineId = document.getElementById('ticket-machine').value;
      const title = document.getElementById('ticket-title').value.trim();
      const assignee = document.getElementById('ticket-assignee').value.trim();
      if (!machineId) {
        if (error) error.textContent = 'Pilih mesin terlebih dahulu.';
        return;
      }
      try {
        await api('/api/tickets', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            machine_id: machineId,
            title,
            detail: document.getElementById('ticket-detail').value.trim() || null,
            priority: document.getElementById('ticket-priority').value,
            assignee: assignee || null,
          }),
        });
        form.reset();
        await loadTickets();
      } catch (err) {
        if (error) error.textContent = `Gagal menyimpan work order: ${err.message}`;
      }
    });

    document.getElementById('ticket-body')?.addEventListener('change', (event) => {
      const select = event.target.closest('.status-select');
      if (select) patchTicket(select.dataset.ticket, { status: select.value });
    });
    document.getElementById('ticket-body')?.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-close-ticket]');
      if (btn) patchTicket(btn.dataset.closeTicket, { status: 'closed' });
    });

    document.getElementById('create-ticket-btn')?.addEventListener('click', () => {
      const m = state.latest || machineById(state.selected);
      if (!m) return;
      switchView('service');
      const select = document.getElementById('ticket-machine');
      if (select) select.value = m.id;
      const title = document.getElementById('ticket-title');
      if (title) title.value = `Inspeksi ${m.name || m.id}`;
      const detail = document.getElementById('ticket-detail');
      if (detail) detail.value = m.diag || diagnosis(m.status).diag;
      const priority = document.getElementById('ticket-priority');
      if (priority) {
        priority.value = m.status === 'DANGER' ? 'critical' : m.status === 'ALERT' ? 'high' : 'medium';
      }
      document.getElementById('ticket-title')?.focus();
    });
  }

  // ---------- reports ----------

  function localDateValue(date = new Date()) {
    const pad = (n) => String(n).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

  function initReportDates() {
    const date = document.getElementById('report-date');
    if (date && !date.value) date.value = localDateValue();
  }

  function reportKey() {
    return state.machines.map((m) => `${m.id}:${m.name || ''}`).join('|');
  }

  function renderReportPicker(force = false) {
    const list = document.getElementById('report-machines');
    if (!list) return;
    const key = reportKey();
    if (!force && key === state.reportKey && list.children.length) {
      return;
    }
    state.reportKey = key;
    const valid = new Set(state.machines.map((m) => m.id));
    state.reportMachines = new Set([...state.reportMachines].filter((id) => valid.has(id)));

    if (!state.machines.length) {
      list.innerHTML = '<p class="muted">Belum ada mesin terdaftar.</p>';
      updateReportCount();
      return;
    }
    list.innerHTML = state.machines.map((m) => `<label class="machine-select">
      <input type="checkbox" value="${esc(m.id)}" ${state.reportMachines.has(m.id) ? 'checked' : ''}>
      <span><strong>${esc(m.name || m.id)}</strong><small>${esc(m.id)} · ${esc(m.machine_type || 'Machine')}</small></span>
      <i class="chip ${statusTone(m.status)}">${esc(m.status || 'UNKNOWN')}</i>
    </label>`).join('');
    updateReportCount();
  }

  function updateReportCount() {
    setText('report-count', state.reportMachines.size);
  }

  function setupReports() {
    initReportDates();
    const list = document.getElementById('report-machines');
    list?.addEventListener('change', (event) => {
      const input = event.target.closest('input[type="checkbox"]');
      if (!input) return;
      if (input.checked) state.reportMachines.add(input.value);
      else state.reportMachines.delete(input.value);
      updateReportCount();
    });
    document.getElementById('report-select-all')?.addEventListener('click', () => {
      state.reportMachines = new Set(state.machines.map((m) => m.id));
      document.querySelectorAll('#report-machines input').forEach((input) => {
        input.checked = true;
      });
      updateReportCount();
    });
    document.getElementById('report-clear')?.addEventListener('click', () => {
      state.reportMachines.clear();
      document.querySelectorAll('#report-machines input').forEach((input) => {
        input.checked = false;
      });
      updateReportCount();
    });
    document.getElementById('report-form')?.addEventListener('submit', buildReport);
    document.getElementById('report-print')?.addEventListener('click', () => window.print());
    document.getElementById('report-csv')?.addEventListener('click', downloadReport);
  }

  async function buildReport(event) {
    event.preventDefault();
    const error = document.getElementById('report-error');
    const button = document.querySelector('#report-form button[type="submit"]');
    if (error) error.textContent = '';
    const ids = [...state.reportMachines];
    if (!ids.length) {
      if (error) error.textContent = 'Pilih minimal satu mesin.';
      return;
    }
    const date = document.getElementById('report-date').value;
    const start = document.getElementById('report-start').value;
    const end = document.getElementById('report-end').value;
    const from = new Date(`${date}T${start}:00`).getTime();
    const to = new Date(`${date}T${end}:00`).getTime();
    if (!Number.isFinite(from) || !Number.isFinite(to)) {
      if (error) error.textContent = 'Tanggal atau jam tidak valid.';
      return;
    }
    if (to <= from) {
      if (error) error.textContent = 'Jam selesai harus setelah jam mulai.';
      return;
    }

    const label = button?.textContent;
    if (button) {
      button.disabled = true;
      button.textContent = 'Memuat…';
    }
    try {
      const results = await Promise.all(ids.map(async (id) => {
        try {
          const rows = await api(
            `/api/machines/${encodeURIComponent(id)}/telemetry?from_ts=${from}&to_ts=${to}&limit=20000`,
          );
          return { id, rows: Array.isArray(rows) ? rows : [] };
        } catch {
          return { id, rows: [] };
        }
      }));

      const summary = results.map(({ id, rows }) => summarizeMachine(id, rows));
      const combined = results.flatMap(({ id, rows }) => {
        const machine = machineById(id);
        return rows.map((row) => ({ ...row, machine_name: machine?.name || id }));
      }).sort((a, b) => Number(b.ts) - Number(a.ts));

      state.reportRows = combined;
      renderReport({ from, to, ids, summary, rows: combined });
    } finally {
      if (button) {
        button.disabled = false;
        button.textContent = label || 'Lihat laporan';
      }
    }
  }

  function summarizeMachine(id, rows) {
    const machine = machineById(id) || { id, name: id };
    const sorted = rows.slice().sort((a, b) => Number(b.ts) - Number(a.ts));
    const latest = sorted[0] || null;
    const rank = { NORMAL: 0, ALERT: 1, DANGER: 2, UNKNOWN: 3 };
    const status = sorted.reduce(
      (worst, row) => (rank[row.status] > rank[worst] ? row.status : worst),
      'NORMAL',
    );
    const scores = sorted.map((r) => Number(r.score)).filter(Number.isFinite);
    const temps = sorted.map((r) => Number(r.temp_c)).filter(Number.isFinite);
    const rms = sorted
      .map((r) => Math.hypot(Number(r.rms_x) || 0, Number(r.rms_y) || 0, Number(r.rms_z) || 0))
      .filter(Number.isFinite);
    const avg = (list) => (list.length ? list.reduce((a, b) => a + b, 0) / list.length : null);
    const avgScore = avg(scores);
    const maxTemp = temps.length ? Math.max(...temps) : null;
    const thrAlert = latest?.thr_alert ?? DEFAULT_ALERT;
    const thrDanger = latest?.thr_danger ?? DEFAULT_DANGER;
    const health = latest ? healthFrom(avgScore, thrAlert, thrDanger, maxTemp) : null;
    const d = diagnosis(latest ? status : 'UNKNOWN');
    return {
      id,
      name: machine.name || id,
      status: latest ? status : 'UNKNOWN',
      rms: avg(rms),
      temp: maxTemp,
      health,
      diag: d.diag,
      action: d.action,
    };
  }

  function renderReport({ from, to, ids, summary, rows }) {
    setText('report-meta-date', new Date(from).toLocaleDateString('id-ID', {
      weekday: 'long',
      day: '2-digit',
      month: 'long',
      year: 'numeric',
    }));
    setText('report-meta-range', `${timeLabel(from).slice(0, 5)} – ${timeLabel(to).slice(0, 5)} WIB`);
    setText('report-meta-units', `${ids.length} unit · ${rows.length} baris`);

    const summaryBody = document.getElementById('report-summary-body');
    if (summaryBody) {
      summaryBody.innerHTML = summary.map((s) => `<tr>
        <td>${esc(s.name)}</td>
        <td><span class="report-status ${s.status.toLowerCase()}">${esc(s.status)}</span></td>
        <td>${fmt(s.rms, 3)}</td>
        <td>${fmt(s.temp, 1)}</td>
        <td>${s.health === null ? '—' : s.health.toFixed(0)}</td>
        <td>${esc(s.diag)}</td>
        <td>${esc(s.action)}</td>
      </tr>`).join('') || '<tr><td colspan="7">Tidak ada data pada rentang ini.</td></tr>';
    }

    const logBody = document.getElementById('report-log-body');
    if (logBody) {
      logBody.innerHTML = rows.slice(0, 300).map((r) => `<tr>
        <td>${timeLabel(r.ts, true)}</td>
        <td>${esc(r.machine_name || r.machine_id)}</td>
        <td>${esc(r.status || 'UNKNOWN')}</td>
        <td>${fmt(r.score, 1)}</td>
        <td>${fmt(r.rms_x, 3)}</td>
        <td>${fmt(r.rms_y, 3)}</td>
        <td>${fmt(r.rms_z, 3)}</td>
        <td>${fmt(r.temp_c, 1)}</td>
      </tr>`).join('') || '<tr><td colspan="8">Tidak ada telemetri pada rentang ini.</td></tr>';
    }

    const truncated = rows.length > 300 ? ` · menampilkan 300 dari ${rows.length} baris` : '';
    setText(
      'report-generated',
      `${new Date().toLocaleString('id-ID')}${truncated}`,
    );
    openModal('report-modal');
  }

  function downloadReport() {
    if (!state.reportRows.length) return;
    const header = ['waktu', 'machine_id', 'machine_name', 'status', 'score', 'rms_x', 'rms_y', 'rms_z', 'temp_c'];
    const lines = [header.join(',')];
    for (const r of state.reportRows) {
      const cells = [
        new Date(Number(r.ts)).toISOString(),
        r.machine_id,
        r.machine_name || '',
        r.status || '',
        r.score,
        r.rms_x,
        r.rms_y,
        r.rms_z,
        r.temp_c,
      ].map((value) => {
        const text = value === null || value === undefined ? '' : String(value);
        return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
      });
      lines.push(cells.join(','));
    }
    const blob = new Blob([`\uFEFF${lines.join('\r\n')}`], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `zentra-shift-${localDateValue()}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ---------- modals ----------

  function openModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
    const focusable = modal.querySelector('input, select, button');
    if (focusable) focusable.focus();
  }

  function closeModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add('hidden');
    if (!document.querySelector('.modal-backdrop:not(.hidden)')) {
      document.body.classList.remove('modal-open');
    }
  }

  function setupModals() {
    document.getElementById('add-machine-btn')?.addEventListener('click', () => openModal('add-machine-modal'));
    $$('[data-close]').forEach((btn) => {
      btn.addEventListener('click', () => closeModal(btn.dataset.close));
    });
    $$('.modal-backdrop').forEach((backdrop) => {
      backdrop.addEventListener('click', (event) => {
        if (event.target === backdrop) closeModal(backdrop.id);
      });
    });
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      const open = document.querySelector('.modal-backdrop:not(.hidden)');
      if (open) closeModal(open.id);
    });

    document.getElementById('add-machine-form')?.addEventListener('submit', async (event) => {
      event.preventDefault();
      const error = document.getElementById('am-error');
      if (error) error.textContent = '';
      const payload = {
        id: document.getElementById('am-id').value.trim(),
        name: document.getElementById('am-name').value.trim(),
        ip_addr: document.getElementById('am-ip').value.trim() || null,
        axis_type: document.getElementById('am-axis').value,
        machine_type: document.getElementById('am-type').value,
      };
      try {
        await api('/api/machines', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        document.getElementById('add-machine-form').reset();
        closeModal('add-machine-modal');
        await fetchMachines();
        switchView('overview');
      } catch (err) {
        if (error) error.textContent = `Gagal mendaftarkan mesin: ${err.message}`;
      }
    });
  }

  // ---------- data & websocket ----------

  async function fetchMachines() {
    try {
      const rows = await api('/api/machines');
      const selected = state.selected ? machineById(state.selected) : null;
      state.machines = (Array.isArray(rows) ? rows : []).map(decorate);
      const refreshed = state.selected ? machineById(state.selected) : null;

      if (refreshed && (!refreshed.online || !state.ws || state.ws.readyState !== WebSocket.OPEN)) {
        renderDetailHeader(refreshed);
        applyDetail(refreshed);
      } else if (refreshed && selected) {
        renderDetailHeader(refreshed);
      }

      renderOverview();
      renderSpindle();
      if (state.view === 'registry') renderRegistry();
      renderTicketMachines();
      renderReportPicker();
    } catch (err) {
      console.warn('machines fetch failed', err);
    }
  }

  async function refreshHealth() {
    const dot = document.getElementById('broker-dot');
    const label = document.getElementById('broker-label');
    try {
      const health = await api('/health');
      if (dot) dot.className = `dot ${health.mqtt ? 'live' : 'down'}`;
      if (label) label.textContent = health.mqtt ? 'Broker live' : 'Broker offline';
    } catch {
      if (dot) dot.className = 'dot down';
      if (label) label.textContent = 'Backend offline';
    }
  }

  function setConn(mode) {
    const badge = document.getElementById('conn-badge');
    if (!badge) return;
    badge.classList.remove('live', 'down', 'stale');
    const label = badge.querySelector('span');
    if (mode === 'live') {
      badge.classList.add('live');
      if (label) label.textContent = 'LIVE';
    } else if (mode === 'stale') {
      badge.classList.add('stale');
      if (label) label.textContent = 'STALE';
    } else {
      badge.classList.add('down');
      if (label) label.textContent = 'TERPUTUS';
    }
  }

  function onTelemetry(row) {
    if (!row || !row.machine_id) return;
    const existing = machineById(row.machine_id);
    const metadata = existing
      ? {
          name: existing.name,
          machine_type: existing.machine_type,
          axis_type: existing.axis_type,
          ip_addr: existing.ip_addr,
          calib: existing.calib,
          fw: existing.fw,
        }
      : {};
    const decorated = decorate({ ...metadata, ...row, online: 1 });
    if (existing) {
      Object.assign(existing, decorated, { online: 1, last_seen: Date.now() });
      if (row.machine_id === state.selected) renderDetailHeader(existing);
    } else {
      state.machines.push(decorated);
    }
    if (row.machine_id === state.selected) {
      applyDetail(existing || decorated);
      appendLog(decorated);
    }
  }

  function onWaveform(row) {
    if (!row || row.machine_id !== state.selected) return;
    state.waveform = row;
    setText('wave-status', row.status || '—');
    drawWaveform();
  }

  function onStatus(row) {
    if (!row) return;
    const machine = machineById(row.machine_id);
    if (!machine) return;
    machine.online = row.online ? 1 : 0;
    machine.last_seen = row.ts || Date.now();
    if (!row.online) {
      machine.status = 'UNKNOWN';
      machine.health_index = null;
      if (row.machine_id === state.selected) {
        renderDetailHeader(machine);
        applyDetail(machine);
      }
    } else {
      machine.last_seen = Date.now();
    }
  }

  function connectWS() {
    if (
      state.ws &&
      (state.ws.readyState === WebSocket.OPEN || state.ws.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    state.ws = ws;

    ws.onopen = () => {
      state.wsRetry = 0;
      setConn('live');
    };

    ws.onclose = () => {
      setConn('down');
      const delay = Math.min(1000 * 2 ** state.wsRetry, 10000);
      state.wsRetry += 1;
      setTimeout(connectWS, delay);
    };

    ws.onerror = () => {
      try {
        ws.close();
      } catch {
        /* ignore */
      }
    };

    ws.onmessage = (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      if (!msg || !msg.data) return;
      if (msg.type === 'telemetry') onTelemetry(msg.data);
      else if (msg.type === 'waveform') onWaveform(msg.data);
      else if (msg.type === 'status') onStatus(msg.data);
    };
  }

  // ---------- init ----------

  document.addEventListener('DOMContentLoaded', () => {
    setupNav();
    setupClock();
    setupSearch();
    setupTickets();
    setupReports();
    setupModals();
    initChart();
    connectWS();
    refreshHealth();
    fetchMachines();

    document.getElementById('fleet-grid')?.addEventListener('click', (event) => {
      const remove = event.target.closest('[data-delete-machine]');
      if (remove) return deleteMachine(remove.dataset.deleteMachine);
      const open = event.target.closest('[data-open-machine]');
      if (open) openMachine(open.dataset.openMachine);
    });
    document.getElementById('spindle-grid')?.addEventListener('click', (event) => {
      const card = event.target.closest('[data-machine]');
      if (card) openMachine(card.dataset.machine);
    });
    document.getElementById('registry-body')?.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-machine]');
      if (btn) openMachine(btn.dataset.machine);
    });

    setInterval(fetchMachines, 4000);
    setInterval(refreshHealth, 15000);
    setInterval(() => {
      if (state.view === 'detail' && state.selected) loadTrend(state.selected);
    }, 60000);

    window.addEventListener(
      'resize',
      debounce(() => {
        drawGauge();
        drawWaveform();
      }, 150),
    );
  });
})();
