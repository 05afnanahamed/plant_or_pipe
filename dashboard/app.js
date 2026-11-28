const params = new URLSearchParams(window.location.search);
const USE_MOCK = params.get("mock") === "1";
const SHOW_CONSOLE = params.get("console") === "1";

if (SHOW_CONSOLE) document.getElementById("console-drawer").classList.remove("hidden");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

// Tabs
for (const btn of document.querySelectorAll(".tab")) {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.remove("hidden");
  });
}

// Persisted Fleet Chart with Shaded Unreported Band
const saved = JSON.parse(sessionStorage.getItem("pop_fleet_band") || "{}");
const labels = Array.isArray(saved.labels) ? saved.labels : [];
const confLo = Array.isArray(saved.confLo) ? saved.confLo : [];
const estHi = Array.isArray(saved.estHi) ? saved.estHi : [];
const demandArr = Array.isArray(saved.demand) ? saved.demand : [];

const fleetChart = new Chart(document.getElementById("chart-fleet"), {
  type: "line",
  data: {
    labels,
    datasets: [
      { label: "Confirmed (kW)", data: confLo, borderColor: "#22c55e", borderWidth: 2, tension: 0.2, spanGaps: false, pointRadius: 1 },
      { label: "Confirmed + Est. Upper (kW)", data: estHi, borderColor: "rgba(56, 189, 248, 0.5)", backgroundColor: "rgba(56, 189, 248, 0.18)", fill: 0, borderDash: [3, 3], borderWidth: 1.5, tension: 0.2, spanGaps: false, pointRadius: 0 },
      { label: "Demand (kW, SIMULATED)", data: demandArr, borderColor: "#e2e8f0", borderDash: [6, 4], borderWidth: 1.5, tension: 0.2, spanGaps: false, pointRadius: 0 },
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    scales: {
      x: { ticks: { color: "#94a3b8", maxTicksLimit: 8 }, grid: { color: "#1e293b" } },
      y: { beginAtZero: true, title: { display: true, text: "kW", color: "#94a3b8" }, ticks: { color: "#94a3b8" }, grid: { color: "#334155" } },
    },
    plugins: { legend: { labels: { color: "#f8fafc", boxWidth: 12 } } },
  },
});

const outlookChart = new Chart(document.getElementById("chart-outlook"), {
  type: "bar",
  data: {
    labels: [],
    datasets: [
      { label: "Firm (kW)", data: [], backgroundColor: "#22c55e", stack: "gen" },
      { label: "Variable (kW)", data: [], backgroundColor: "#38bdf8", stack: "gen" },
      { label: "Demand (kW)", data: [], type: "line", borderColor: "#e2e8f0", borderDash: [5, 5], tension: 0.2, pointRadius: 2 },
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    scales: {
      x: { stacked: true, ticks: { color: "#94a3b8" }, grid: { display: false } },
      y: { stacked: true, beginAtZero: true, title: { display: true, text: "kW", color: "#94a3b8" }, ticks: { color: "#94a3b8" }, grid: { color: "#334155" } },
    },
    plugins: { legend: { labels: { color: "#f8fafc", boxWidth: 12 } } },
  },
});

const sparkCharts = {};
function ensureSparkline(assetId) {
  if (sparkCharts[assetId]) return sparkCharts[assetId];
  const grid = document.getElementById("spark-grid");
  const item = el("div", "spark-item");
  const title = el("div", "spark-title");
  const lbl = el("span", null, assetId);
  const val = el("span", "num", "--");
  title.append(lbl, val);
  const wrap = el("div", "spark-canvas-wrap");
  const canvas = document.createElement("canvas");
  wrap.appendChild(canvas);
  item.append(title, wrap);
  grid.appendChild(item);

  const chart = new Chart(canvas, {
    type: "line",
    data: { labels: [], datasets: [{ data: [], borderColor: "#38bdf8", borderWidth: 1.5, pointRadius: 0, spanGaps: false, tension: 0.15 }] },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      scales: { x: { display: false }, y: { display: false, beginAtZero: true } },
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
    },
  });
  sparkCharts[assetId] = { chart, val };
  return sparkCharts[assetId];
}

async function refreshSparklines(assets) {
  if (USE_MOCK) return;
  for (const a of assets) {
    try {
      const res = await fetch(`/api/history?asset_id=${encodeURIComponent(a.asset_id)}&seconds=60`);
      if (!res.ok) continue;
      const data = await res.json();
      const sp = ensureSparkline(a.asset_id);
      const pts = data.series || [];
      sp.chart.data.labels = pts.map((p) => p.ts);
      sp.chart.data.datasets[0].data = pts.map((p) => p.value);
      sp.chart.update("none");
      const lastNonNull = [...pts].reverse().find((p) => p.value !== null);
      sp.val.textContent = a.trust === "LIVE" && lastNonNull ? `${lastNonNull.value.toFixed(0)} kW` : "gap";
    } catch (_) {}
  }
}

let consoleBuilt = false;
function buildConsole(assets, bench) {
  if (consoleBuilt) return;
  consoleBuilt = true;
  const grid = document.getElementById("console-grid");
  grid.textContent = "";
  for (const a of [...assets, ...(bench ? [bench] : [])]) {
    const box = el("div", "console-asset");
    box.appendChild(el("h3", null, a.asset_id));
    const row = el("div", "btn-row");
    const faults = a.asset_id === "BENCH-01"
      ? ["comms_cut", "comms_restore", "clear"]
      : (a.type === "solar"
        ? ["meter_dead", "comms_cut", "comms_restore", "clear"]
        : ["trip", "derate", "stuck", "meter_dead", "comms_cut", "comms_restore", "clear"]);
    for (const f of faults) {
      const cls = f === "clear" || f === "comms_restore" ? "btn-ok" : (f === "comms_cut" ? "btn-pipe" : "btn-plant");
      const btn = el("button", `btn ${cls}`, f);
      btn.addEventListener("click", () => injectFault(a.asset_id, f));
      row.appendChild(btn);
    }
    box.appendChild(row);
    grid.appendChild(box);
  }
}

async function injectFault(asset_id, fault) {
  const msgEl = document.getElementById("console-msg");
  try {
    const res = await fetch("/api/inject", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ asset_id, fault }),
    });
    if (res.status === 403) {
      if (msgEl) msgEl.textContent = "Fault injection disabled — restart server with ENABLE_FAULT_INJECTION=1";
    } else if (!res.ok) {
      if (msgEl) msgEl.textContent = `Fault injection error (HTTP ${res.status})`;
    } else {
      if (msgEl) msgEl.textContent = `Injected ${fault} on ${asset_id}`;
    }
  } catch (e) {
    if (msgEl) msgEl.textContent = "Fault injection failed: server unreachable";
  }
}

document.getElementById("btn-clear-all").addEventListener("click", async () => {
  const res = await fetch("/api/assets");
  const j = await res.json();
  for (const a of (j.assets || [])) await injectFault(a.id, "clear");
});

function verdictMeta(a) {
  if (a.status === "PLANT_FAULT") return { cls: "pill-plant", card: "st-plant", bar: "#f97316", text: "PLANT: send electrician" };
  if (a.status === "UNDERPERFORMING") return { cls: "pill-plant", card: "st-plant", bar: "#f97316", text: "PLANT: check output" };
  if (a.status === "LIKELY_COMMS") return { cls: "pill-pipe", card: "st-pipe", bar: "#38bdf8", text: "PIPE: call network" };
  if (a.status === "CANT_TELL" || a.status === "SUSPECT") return { cls: "pill-unk", card: "st-unk", bar: "#94a3b8", text: "?: confirm on site" };
  if (a.status === "IDLE") return { cls: "pill-unk", card: "", bar: "#64748b", text: "IDLE (low resource)" };
  return { cls: "pill-ok", card: "", bar: "#22c55e", text: "OK" };
}

function render(s) {
  document.getElementById("sim-time").textContent = "Sim: " + s.sim_time.replace("T", " ");
  const f = s.fleet;
  const assets = s.assets || [];
  const total = f.total_assets ?? assets.length;
  const simCount = assets.filter((a) => a.tag === "SIMULATED").length;
  document.getElementById("demo-text").textContent =
    simCount > 0
      ? `Demo mode: ${simCount} of ${total} fleet sources simulated · Monitoring & decision support only`
      : `Live replay mode: ${total} fleet sources · Monitoring & decision support only`;
  const reporting = f.reporting_count ?? f.health.live;

  // Hero sentence (never 0 kW when 0 reporting!)
  const unrep = f.unreported;
  if (f.confirmed_kw === null || reporting === 0) {
    document.getElementById("hero-headline").textContent = `0 of ${total} sites reporting — output unknown`;
    document.getElementById("hero-sub").textContent =
      unrep.count > 0 ? `Estimated unreported: ${unrep.est_lo_kw.toFixed(0)}–${unrep.est_hi_kw.toFixed(0)} kW` : "No telemetry received yet.";
  } else {
    const confStr = f.confirmed_kw >= 1000 ? `${(f.confirmed_kw / 1000).toFixed(2)} MW` : `${f.confirmed_kw.toFixed(0)} kW`;
    const unrepStr = unrep.count > 0 ? `, plus ${unrep.est_lo_kw.toFixed(0)}–${unrep.est_hi_kw.toFixed(0)} kW unreported` : "";
    document.getElementById("hero-headline").textContent = `${reporting} of ${total} sites reporting. ${confStr} confirmed${unrepStr}.`;
    document.getElementById("hero-sub").textContent =
      `Firm ${f.firm_kw.toFixed(0)} kW · Variable ${f.variable_kw.toFixed(0)} kW · Oldest age ${f.max_age_s.toFixed(1)}s`;
  }

  const plantProbs = assets.filter((a) => a.cause === "plant").length;
  const pipeProbs = assets.filter((a) => a.cause === "comms").length;
  document.getElementById("cnt-plant").textContent = `${plantProbs} plant problem${plantProbs === 1 ? "" : "s"}`;
  document.getElementById("cnt-pipe").textContent = `${pipeProbs} connection problem${pipeProbs === 1 ? "" : "s"}`;
  const shareTxt = f.renewable_share_pct != null ? `${f.renewable_share_pct.toFixed(1)}%` : "unknown";
  document.getElementById("cnt-share").textContent = `Demand: ${f.demand_kw.toFixed(0)} kW · Confirmed share: ${shareTxt}`;

  // Hardware link chip
  if (s.bench) {
    const b = s.bench;
    const hw = document.getElementById("hw-chip");
    hw.textContent = b.value_mw != null ? `Hardware link (${b.tag}): ${b.value_mw.toFixed(0)} mW · ${b.status}` : `Hardware link: ${b.trust}`;
  }

  // Ingest pill
  const ing = s.ingest || {};
  document.getElementById("ingest-pill").textContent =
    `Ingest: ${ing.received ?? 0} ok · ${ing.backfilled ?? 0} backfill · ${ing.duplicates_dropped ?? 0} dup dropped`;

  // 5 Site Cards (problem sites first)
  const rank = { PLANT_FAULT: 0, LIKELY_COMMS: 1, CANT_TELL: 2, SUSPECT: 3, UNDERPERFORMING: 4, HEALTHY: 5, IDLE: 6 };
  const sorted = [...assets].sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9));
  const cardsEl = document.getElementById("site-cards");
  cardsEl.textContent = "";
  for (const a of sorted) {
    const v = verdictMeta(a);
    const card = el("article", `site-card ${v.card}`);
    const head = el("div", "site-head");
    const left = el("div");
    const dotCls = a.tag === "MEASURED" ? "dot-m" : (a.tag === "REPLAYED" ? "dot-r" : "dot-s");
    const dot = el("span", dotCls, "● ");
    dot.title = `Source: ${a.tag}`;
    const title = el("span", "site-title", a.name);
    left.append(dot, title, el("div", "site-sub", `${a.asset_id} · ${a.site}`));
    head.appendChild(left);

    const pill = el("span", `verdict-pill ${v.cls}`, v.text);

    // Bar with expected tick
    const barWrap = el("div", "bar-wrap");
    const isSilent = a.trust === "STALE" || a.trust === "OFFLINE";
    const actPct = (!isSilent && a.last && a.ref_kw) ? Math.min(100, Math.round((a.last.value_kw / a.ref_kw) * 100)) : 0;
    const expPct = (a.expected_kw != null && a.ref_kw) ? Math.min(100, Math.round((a.expected_kw / a.ref_kw) * 100)) : 0;
    const fill = el("div", "bar-fill");
    fill.style.width = `${actPct}%`;
    fill.style.background = v.bar;
    barWrap.appendChild(fill);
    if (expPct > 0) {
      const tick = el("div", "bar-tick");
      tick.style.left = `${expPct}%`;
      barWrap.appendChild(tick);
    }

    const nums = el("div", "site-nums num");
    const actTxt = a.estimate
      ? `Est. ${a.estimate.lo_kw.toFixed(0)}–${a.estimate.hi_kw.toFixed(0)} kW`
      : (isSilent || !a.last ? "Unknown" : `${a.last.value_kw.toFixed(0)} / ${a.expected_kw?.toFixed(0) ?? "--"} kW`);
    const rTxt = a.ratio != null ? `${Math.round(a.ratio * 100)}%` : "—";
    nums.append(el("span", null, actTxt), el("span", null, rTxt));

    card.append(head, pill, barWrap, nums);
    cardsEl.appendChild(card);
  }

  // Unified "Needs Action" list
  const actionList = document.getElementById("action-list");
  actionList.textContent = "";
  const recs = (s.recommendations || []).filter((r) => !r.text.startsWith("Decision support only"));
  if (recs.length === 0) {
    actionList.appendChild(el("li", "muted", "No action needed. All reporting sites normal."));
  } else {
    for (const r of recs) {
      const cls = r.text.includes("maintenance") || r.text.includes("electrician") ? "act-plant" : (r.text.includes("data link") ? "act-pipe" : "");
      const li = el("li", cls);
      li.appendChild(el("strong", null, `[${r.asset_id}] `));
      li.appendChild(document.createTextNode(r.text));
      actionList.appendChild(li);
    }
  }

  // Shaded Band Chart
  const lbl = s.sim_time.slice(11, 16);
  const confVal = f.confirmed_kw;
  const estUpper = confVal !== null ? confVal + (unrep.est_hi_kw || 0) : (unrep.est_hi_kw > 0 ? unrep.est_hi_kw : null);
  labels.push(lbl);
  confLo.push(confVal);
  estHi.push(estUpper);
  demandArr.push(f.demand_kw);
  if (labels.length > 60) { labels.shift(); confLo.shift(); estHi.shift(); demandArr.shift(); }
  sessionStorage.setItem("pop_fleet_band", JSON.stringify({ labels, confLo, estHi, demand: demandArr }));
  fleetChart.update("none");

  // Outlook Chart
  const ol = s.outlook || [];
  if (ol.length > 0) {
    outlookChart.data.labels = ol.map((p) => `+${p.offset_h}h`);
    outlookChart.data.datasets[0].data = ol.map((p) => p.firm_kw);
    outlookChart.data.datasets[1].data = ol.map((p) => p.variable_kw);
    outlookChart.data.datasets[2].data = ol.map((p) => p.demand_kw);
    outlookChart.update("none");
  }

  if (SHOW_CONSOLE) buildConsole(assets, s.bench);
}

let lastOkMs = Date.now(), failCount = 0, tickCounter = 0;
setInterval(() => {
  const ageS = Math.floor((Date.now() - lastOkMs) / 1000);
  document.getElementById("pulse-text").textContent = `updated ${ageS}s ago`;
  document.getElementById("disconnect-age").textContent = String(ageS);
}, 1000);

async function poll() {
  try {
    const res = await fetch(USE_MOCK ? "/api/state?mock=1" : "/api/state");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    failCount = 0;
    lastOkMs = Date.now();
    document.getElementById("disconnect-banner").classList.add("hidden");
    document.querySelector(".pulse-dot").classList.remove("stale");
    render(data);
    tickCounter += 1;
    if (tickCounter % 3 === 1) refreshSparklines(data.assets || []);
  } catch (e) {
    failCount += 1;
    if (failCount >= 2) {
      document.getElementById("disconnect-banner").classList.remove("hidden");
      document.querySelector(".pulse-dot").classList.add("stale");
    }
  }
}

poll();
setInterval(poll, 1000);
