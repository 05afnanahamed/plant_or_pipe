const params = new URLSearchParams(window.location.search);
const USE_MOCK = params.get("mock") === "1";
const SHOW_CONSOLE = params.get("console") === "1";

if (SHOW_CONSOLE) {
  document.getElementById("console-drawer").classList.remove("hidden");
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function tagClass(tag) {
  if (tag === "MEASURED") return "tag-measured";
  if (tag === "REPLAYED") return "tag-replayed";
  return "tag-simulated";
}

function pipeChip(trust) {
  if (trust === "OFFLINE") return el("span", "chip chip-bad", "○ OFFLINE");
  if (trust === "STALE") return el("span", "chip chip-warn", "◐ STALE");
  if (trust === "SUSPECT") return el("span", "chip chip-warn", "▲ SUSPECT");
  return el("span", "chip chip-ok", "● LIVE");
}

function plantChip(status) {
  if (status === "PLANT_FAULT") return el("span", "chip chip-bad", "✕ PLANT FAULT");
  if (status === "UNDERPERFORMING") return el("span", "chip chip-warn", "▼ UNDERPERF");
  if (status === "LIKELY_COMMS") return el("span", "chip chip-warn", "LINK LOSS");
  if (status === "SUSPECT") return el("span", "chip chip-bad", "CONFIRM ON SITE");
  if (status === "IDLE") return el("span", "chip chip-idle", "IDLE");
  return el("span", "chip chip-ok", "HEALTHY");
}

// Persist fleet chart history across refresh
const saved = JSON.parse(sessionStorage.getItem("pop_fleet_hist") || "{}");
const fleetLabels = Array.isArray(saved.labels) ? saved.labels : [];
const fleetConfirmed = Array.isArray(saved.confirmed) ? saved.confirmed : [];
const fleetDemand = Array.isArray(saved.demand) ? saved.demand : [];

const fleetChart = new Chart(document.getElementById("chart-fleet"), {
  type: "line",
  data: {
    labels: fleetLabels,
    datasets: [
      { label: "Confirmed (kW)", data: fleetConfirmed, borderColor: "#a78bfa", tension: 0.2, spanGaps: false, pointRadius: 1 },
      { label: "Demand (kW, SIMULATED)", data: fleetDemand, borderColor: "#e2e8f0", borderDash: [5, 5], tension: 0.2, spanGaps: false, pointRadius: 0 },
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    scales: {
      x: { ticks: { color: "#94a3b8", maxTicksLimit: 8 }, grid: { color: "#1e293b" } },
      y: { title: { display: true, text: "kW", color: "#94a3b8" }, ticks: { color: "#94a3b8" }, grid: { color: "#334155" }, beginAtZero: true },
    },
    plugins: { legend: { labels: { color: "#f8fafc", boxWidth: 12 } } },
  },
});

const outlookChart = new Chart(document.getElementById("chart-outlook"), {
  type: "bar",
  data: {
    labels: [],
    datasets: [
      { label: "Firm (kW)", data: [], backgroundColor: "#60a5fa", stack: "gen" },
      { label: "Variable (kW)", data: [], backgroundColor: "#a78bfa", stack: "gen" },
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
    data: { labels: [], datasets: [{ data: [], borderColor: "#a78bfa", borderWidth: 1.5, pointRadius: 0, spanGaps: false, tension: 0.15 }] },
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
  const list = [...assets, ...(bench ? [bench] : [])];
  for (const a of list) {
    const box = el("div", "console-asset");
    box.appendChild(el("h3", null, a.asset_id));
    const row = el("div", "btn-row");
    const isLimited = a.type === "solar" || a.asset_id === "BENCH-01";
    const faults = isLimited
      ? ["comms_cut", "comms_restore", "clear"]
      : ["trip", "derate", "stuck", "comms_cut", "comms_restore", "clear"];
    for (const f of faults) {
      const cls = f === "clear" || f === "comms_restore" ? "btn-clear" : (f === "comms_cut" || f === "derate" ? "btn-warn" : "btn-bad");
      const btn = el("button", `btn ${cls}`, f);
      btn.addEventListener("click", () => injectFault(a.asset_id, f));
      row.appendChild(btn);
    }
    box.appendChild(row);
    grid.appendChild(box);
  }
}

async function injectFault(asset_id, fault) {
  await fetch("/api/inject", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ asset_id, fault }),
  });
}

document.getElementById("btn-clear-all").addEventListener("click", async () => {
  const res = await fetch("/api/assets");
  const j = await res.json();
  for (const a of (j.assets || [])) {
    await injectFault(a.id, "clear");
  }
});

document.getElementById("card-wrong").addEventListener("click", () => {
  document.getElementById("alerts-section").scrollIntoView({ behavior: "smooth" });
});

function sortAssetsByProblem(assets) {
  const rank = { PLANT_FAULT: 0, LIKELY_COMMS: 1, SUSPECT: 2, UNDERPERFORMING: 3, HEALTHY: 4, IDLE: 5 };
  return [...assets].sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9));
}

function render(s) {
  document.getElementById("sim-time").textContent = "Sim: " + s.sim_time.replace("T", " ");

  const f = s.fleet;
  const unrep = f.unreported;
  document.getElementById("hl-confirmed").textContent = `${f.confirmed_kw.toFixed(0)} kW`;
  document.getElementById("hl-unreported").textContent =
    unrep.count > 0
      ? `+ unreported ${unrep.est_lo_kw.toFixed(0)} to ${unrep.est_hi_kw.toFixed(0)} kW (${unrep.assets.join(", ")})`
      : "All fleet assets reporting";

  const alerts = s.alerts || [];
  const cardWrong = document.getElementById("card-wrong");
  cardWrong.classList.remove("tint-warn", "tint-bad");
  if (alerts.some((a) => a.severity === "critical")) cardWrong.classList.add("tint-bad");
  else if (alerts.length > 0) cardWrong.classList.add("tint-warn");

  document.getElementById("hl-alerts-count").textContent = `${alerts.length} alert${alerts.length === 1 ? "" : "s"}`;
  document.getElementById("hl-worst-alert").textContent = alerts.length > 0 ? alerts[0].text : "All reporting assets normal.";

  const cardFresh = document.getElementById("card-freshness");
  cardFresh.classList.remove("tint-warn", "tint-bad");
  if (f.health.offline > 0) cardFresh.classList.add("tint-bad");
  else if (f.health.stale > 0) cardFresh.classList.add("tint-warn");

  document.getElementById("hl-max-age").textContent = `${f.max_age_s.toFixed(1)} s`;
  document.getElementById("hl-stale-count").textContent =
    `${f.health.stale} stale · ${f.health.offline} offline · ${f.health.suspect} suspect`;

  // Assets table (problem assets sorted first)
  const tbody = document.getElementById("assets-tbody");
  tbody.textContent = "";
  const sorted = sortAssetsByProblem(s.assets || []);
  for (const a of sorted) {
    const tr = document.createElement("tr");
    if (a.status === "PLANT_FAULT" || a.status === "SUSPECT") tr.className = "row-bad";
    else if (a.status === "LIKELY_COMMS" || a.status === "UNDERPERFORMING") tr.className = "row-warn";
    const isSilent = a.trust === "STALE" || a.trust === "OFFLINE";

    // Asset + compact provenance dot
    const tdName = document.createElement("td");
    const dot = el("span", `prov-dot ${tagClass(a.tag)}`, a.tag[0]);
    dot.title = `Source tag: ${a.tag}`;
    const strong = el("strong", null, a.name);
    const sub = el("div", "muted", `${a.asset_id} · ${a.site} · ${a.firmness}`);
    tdName.append(dot, strong, sub);

    // Pipe & Plant split chips
    const tdPipe = document.createElement("td");
    tdPipe.appendChild(pipeChip(a.trust));
    const tdPlant = document.createElement("td");
    tdPlant.appendChild(plantChip(a.status));

    // Actual / Expected bar
    const tdOut = el("td", "num");
    const actualStr = isSilent || !a.last ? "unknown" : `${a.last.value_kw.toFixed(0)}`;
    const expStr = a.expected_kw != null ? `${a.expected_kw.toFixed(0)} kW` : "--";
    tdOut.appendChild(el("div", null, `${actualStr} / ${expStr}`));
    if (a.ref_kw && a.expected_kw != null) {
      const barWrap = el("div", "out-bar-wrap");
      const actPct = (!isSilent && a.last) ? Math.min(100, Math.round((a.last.value_kw / a.ref_kw) * 100)) : 0;
      const expPct = Math.min(100, Math.round((a.expected_kw / a.ref_kw) * 100));
      const fill = el("div", "out-bar-fill");
      fill.style.width = `${actPct}%`;
      fill.style.background = a.status === "PLANT_FAULT" ? "#ef4444" : (a.status === "UNDERPERFORMING" ? "#f59e0b" : "#60a5fa");
      const tick = el("div", "out-bar-tick");
      tick.style.left = `${expPct}%`;
      barWrap.append(fill, tick);
      tdOut.appendChild(barWrap);
    }

    // Ratio (null -> "—")
    const tdRatio = el("td", "num", a.ratio != null ? a.ratio.toFixed(2) : "—");
    const tdAvail = el("td", "num", `${a.availability_pct.toFixed(0)}%`);

    // Diagnosis only for problems or estimates
    const tdDiag = document.createElement("td");
    if (a.status === "HEALTHY" || a.status === "IDLE") {
      tdDiag.appendChild(el("span", "muted", "—"));
    } else {
      tdDiag.appendChild(el("div", null, a.diagnosis));
    }
    if (a.estimate) {
      tdDiag.appendChild(el("div", "est-box", `${a.estimate.label}: ${a.estimate.lo_kw.toFixed(0)} to ${a.estimate.hi_kw.toFixed(0)} kW`));
    }

    tr.append(tdName, tdPipe, tdPlant, tdOut, tdRatio, tdAvail, tdDiag);
    tbody.appendChild(tr);
  }

  // Bench strip
  if (s.bench) {
    const b = s.bench;
    const bt = document.getElementById("bench-tag");
    bt.textContent = b.tag;
    bt.className = "badge " + tagClass(b.tag);
    document.getElementById("bench-mw").textContent = b.value_mw != null ? `${b.value_mw.toFixed(1)} mW` : "unknown";
    document.getElementById("bench-nom").textContent = b.nominal_mw != null ? `${b.nominal_mw.toFixed(0)} mW` : "--";
    document.getElementById("bench-ratio").textContent = b.ratio != null ? b.ratio.toFixed(2) : "—";
    document.getElementById("bench-vi").textContent =
      b.v_V != null && b.i_mA != null ? `${b.v_V.toFixed(2)} V / ${b.i_mA.toFixed(1)} mA` : "n/a (simulated source)";
    const bSt = document.getElementById("bench-status");
    bSt.textContent = "";
    bSt.appendChild(plantChip(b.status));
  }

  // Decision panel
  document.getElementById("dec-firm").textContent = `${f.firm_kw.toFixed(0)} kW`;
  document.getElementById("dec-var").textContent = `${f.variable_kw.toFixed(0)} kW`;
  document.getElementById("dec-demand").textContent = `${f.demand_kw.toFixed(0)} kW`;
  document.getElementById("dec-gap").textContent = `${f.gap_range_kw[0].toFixed(0)} to ${f.gap_range_kw[1].toFixed(0)} kW`;
  document.getElementById("dec-share").textContent = `${f.renewable_share_pct.toFixed(1)}%`;

  const recList = document.getElementById("rec-list");
  recList.textContent = "";
  for (const r of (s.recommendations || [])) {
    const li = document.createElement("li");
    li.appendChild(el("strong", null, `[${r.asset_id}] `));
    li.appendChild(document.createTextNode(r.text));
    recList.appendChild(li);
  }

  // Ingest & alerts
  const ing = s.ingest || {};
  const bfVal = ing.backfilled ?? 0;
  const dupVal = ing.duplicates_dropped ?? 0;
  document.getElementById("ing-recv").textContent = ing.received ?? 0;
  document.getElementById("ing-bf").textContent = bfVal;
  document.getElementById("ing-dup").textContent = dupVal;
  document.getElementById("ing-unk").textContent = ing.unknown_asset ?? 0;
  document.getElementById("ing-bf-box").classList.toggle("ing-highlight-bf", bfVal > 0);
  document.getElementById("ing-dup-box").classList.toggle("ing-highlight-dup", dupVal > 0);

  const alertUl = document.getElementById("alert-list");
  alertUl.textContent = "";
  if (alerts.length === 0) {
    alertUl.appendChild(el("li", "all-clear", "● All clear — no active faults or comms losses."));
  } else {
    for (const al of alerts) {
      const li = el("li", `sev-${al.severity}`);
      li.appendChild(el("strong", null, `${al.asset_id} (${al.since_s}s): `));
      li.appendChild(document.createTextNode(al.text));
      alertUl.appendChild(li);
    }
  }

  // Fleet chart (null when all unreported / zero reporting)
  const lbl = s.sim_time.slice(11, 16);
  const allSilent = f.health.live === 0;
  fleetLabels.push(lbl);
  fleetConfirmed.push(allSilent ? null : f.confirmed_kw);
  fleetDemand.push(f.demand_kw);
  if (fleetLabels.length > 60) { fleetLabels.shift(); fleetConfirmed.shift(); fleetDemand.shift(); }
  sessionStorage.setItem("pop_fleet_hist", JSON.stringify({ labels: fleetLabels, confirmed: fleetConfirmed, demand: fleetDemand }));
  fleetChart.update("none");

  // 6h outlook chart
  const ol = s.outlook || [];
  if (ol.length > 0) {
    outlookChart.data.labels = ol.map((p) => `+${p.offset_h}h`);
    outlookChart.data.datasets[0].data = ol.map((p) => p.firm_kw);
    outlookChart.data.datasets[1].data = ol.map((p) => p.variable_kw);
    outlookChart.data.datasets[2].data = ol.map((p) => p.demand_kw);
    outlookChart.update("none");
  }

  if (SHOW_CONSOLE) buildConsole(s.assets || [], s.bench);
}

let lastOkMs = Date.now();
let failCount = 0;
let tickCounter = 0;

setInterval(() => {
  const ageS = Math.floor((Date.now() - lastOkMs) / 1000);
  document.getElementById("pulse-text").textContent = `updated ${ageS}s ago`;
  document.getElementById("disconnect-age").textContent = String(ageS);
}, 1000);

async function poll() {
  try {
    const url = USE_MOCK ? "/api/state?mock=1" : "/api/state";
    const res = await fetch(url);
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
    console.warn("poll error:", e);
  }
}

poll();
setInterval(poll, 1000);
