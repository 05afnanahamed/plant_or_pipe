const params = new URLSearchParams(window.location.search);
const USE_MOCK = params.get("mock") === "1";
const SHOW_CONSOLE = params.get("console") === "1";

if (SHOW_CONSOLE) {
  document.getElementById("console-drawer").classList.remove("hidden");
}

function tagClass(tag) {
  if (tag === "MEASURED") return "tag-measured";
  if (tag === "REPLAYED") return "tag-replayed";
  return "tag-simulated";
}

function statusChip(trust, status) {
  if (status === "PLANT_FAULT") return `<span class="chip chip-bad">✕ PLANT FAULT</span>`;
  if (status === "UNDERPERFORMING") return `<span class="chip chip-warn">▼ UNDERPERFORMING</span>`;
  if (status === "LIKELY_COMMS") {
    const icon = trust === "OFFLINE" ? "○" : "◐";
    return `<span class="chip chip-warn">${icon} ${trust} · LIKELY COMMS</span>`;
  }
  if (status === "SUSPECT" || trust === "SUSPECT") return `<span class="chip chip-bad">▲ SUSPECT</span>`;
  if (status === "IDLE") return `<span class="chip chip-idle">● IDLE</span>`;
  return `<span class="chip chip-ok">● LIVE · HEALTHY</span>`;
}

// Charts setup
const fleetLabels = [];
const fleetConfirmed = [];
const fleetDemand = [];

const fleetChart = new Chart(document.getElementById("chart-fleet"), {
  type: "line",
  data: {
    labels: fleetLabels,
    datasets: [
      { label: "Confirmed (kW)", data: fleetConfirmed, borderColor: "#22c55e", tension: 0.2, spanGaps: false, pointRadius: 1 },
      { label: "Demand (kW, SIMULATED)", data: fleetDemand, borderColor: "#f59e0b", borderDash: [5, 5], tension: 0.2, spanGaps: false, pointRadius: 0 },
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    scales: {
      x: { ticks: { color: "#94a3b8", maxTicksLimit: 8 }, grid: { color: "#1e293b" } },
      y: { title: { display: true, text: "kW", color: "#94a3b8" }, ticks: { color: "#94a3b8" }, grid: { color: "#334155" }, beginAtZero: true },
    },
    plugins: { legend: { labels: { color: "#f8fafc" } } },
  },
});

const ratioThresholdsPlugin = {
  id: "ratioThresholds",
  afterDatasetsDraw(chart) {
    const { ctx, chartArea, scales } = chart;
    if (!chartArea || !scales.y) return;
    const drawLine = (val, color, label) => {
      const y = scales.y.getPixelForValue(val);
      ctx.save();
      ctx.beginPath();
      ctx.setLineDash([5, 4]);
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;
      ctx.moveTo(chartArea.left, y);
      ctx.lineTo(chartArea.right, y);
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.font = "11px system-ui, sans-serif";
      ctx.fillText(label, chartArea.right - 68, y - 4);
      ctx.restore();
    };
    drawLine(0.85, "#22c55e", "0.85 healthy");
    drawLine(0.60, "#ef4444", "0.60 fault");
  },
};

const ratioChart = new Chart(document.getElementById("chart-ratios"), {
  type: "bar",
  data: {
    labels: [],
    datasets: [{ label: "Performance Ratio", data: [], backgroundColor: [] }],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    scales: {
      x: { ticks: { color: "#94a3b8" }, grid: { display: false } },
      y: { min: 0, max: 1.2, title: { display: true, text: "Ratio", color: "#94a3b8" }, ticks: { color: "#94a3b8" }, grid: { color: "#334155" } },
    },
    plugins: { legend: { display: false } },
  },
  plugins: [ratioThresholdsPlugin],
});

const outlookChart = new Chart(document.getElementById("chart-outlook"), {
  type: "bar",
  data: {
    labels: [],
    datasets: [
      { label: "Firm (kW)", data: [], backgroundColor: "#38bdf8", stack: "gen" },
      { label: "Variable (kW)", data: [], backgroundColor: "#22c55e", stack: "gen" },
      { label: "Demand (kW, SIMULATED)", data: [], type: "line", borderColor: "#f59e0b", borderDash: [5, 5], tension: 0.2, pointRadius: 2 },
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

let consoleBuilt = false;
function buildConsole(assets, bench) {
  if (consoleBuilt) return;
  consoleBuilt = true;
  const grid = document.getElementById("console-grid");
  const list = [...assets, ...(bench ? [bench] : [])];
  grid.innerHTML = list.map((a) => {
    const isLimited = a.type === "solar" || a.asset_id === "BENCH-01";
    const faults = isLimited
      ? ["comms_cut", "comms_restore", "clear"]
      : ["trip", "derate", "stuck", "comms_cut", "comms_restore", "clear"];
    const btns = faults.map((f) => {
      const cls = f === "clear" || f === "comms_restore" ? "btn-clear" : (f === "comms_cut" || f === "derate" ? "btn-warn" : "btn-bad");
      return `<button class="btn ${cls}" onclick="injectFault('${a.asset_id}','${f}')">${f}</button>`;
    }).join("");
    return `<div class="console-asset"><h3>${a.asset_id}</h3><div class="btn-row">${btns}</div></div>`;
  }).join("");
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
  document.getElementById("hl-alerts-count").textContent = `${alerts.length} alert${alerts.length === 1 ? "" : "s"}`;
  document.getElementById("hl-worst-alert").textContent = alerts.length > 0 ? alerts[0].text : "All reporting assets normal.";

  document.getElementById("hl-max-age").textContent = `${f.max_age_s.toFixed(1)} s`;
  document.getElementById("hl-stale-count").textContent =
    `${f.health.stale} stale · ${f.health.offline} offline · ${f.health.suspect} suspect`;

  // Assets table
  const tbody = document.getElementById("assets-tbody");
  tbody.innerHTML = (s.assets || []).map((a) => {
    const isSilent = a.trust === "STALE" || a.trust === "OFFLINE";
    const actualText = isSilent || !a.last ? `<span class="muted">unknown</span>` : `${a.last.value_kw.toFixed(1)} kW`;
    const expText = a.expected_kw != null ? `${a.expected_kw.toFixed(1)} kW` : "--";
    const r = a.ratio;
    const rPct = r != null ? Math.min(100, Math.round(r * 100)) : 0;
    const rColor = r == null ? "#64748b" : (r >= 0.85 ? "#22c55e" : (r >= 0.60 ? "#f59e0b" : "#ef4444"));
    const estHtml = a.estimate
      ? `<div class="est-box">${a.estimate.label}: ${a.estimate.lo_kw.toFixed(0)} to ${a.estimate.hi_kw.toFixed(0)} kW</div>`
      : "";
    return `
      <tr>
        <td>
          <strong>${a.name}</strong> <span class="badge ${tagClass(a.tag)}">${a.tag}</span><br/>
          <span class="muted">${a.asset_id} · ${a.site} · ${a.firmness}</span>
        </td>
        <td>${statusChip(a.trust, a.status)}</td>
        <td>${actualText}</td>
        <td>${expText}</td>
        <td>
          ${r != null ? r.toFixed(2) : "--"}
          <div class="ratio-bar-bg"><div class="ratio-bar-fill" style="width:${rPct}%;background:${rColor}"></div></div>
        </td>
        <td>${a.availability_pct.toFixed(1)}%</td>
        <td>${a.diagnosis}${estHtml}</td>
      </tr>`;
  }).join("");

  // Bench card
  if (s.bench) {
    const b = s.bench;
    const bt = document.getElementById("bench-tag");
    bt.textContent = b.tag;
    bt.className = "badge " + tagClass(b.tag);
    document.getElementById("bench-mw").textContent = b.value_mw != null ? `${b.value_mw.toFixed(1)} mW` : "unknown";
    document.getElementById("bench-nom").textContent = b.nominal_mw != null ? `${b.nominal_mw.toFixed(0)} mW` : "--";
    document.getElementById("bench-ratio").textContent = b.ratio != null ? b.ratio.toFixed(2) : "--";
    document.getElementById("bench-vi").textContent =
      b.v_V != null && b.i_mA != null ? `${b.v_V.toFixed(2)} V / ${b.i_mA.toFixed(1)} mA` : "--";
    document.getElementById("bench-status").innerHTML = statusChip(b.trust, b.status);
    document.getElementById("bench-diag").textContent = b.diagnosis || "";
  }

  // Decision panel
  document.getElementById("dec-firm").textContent = `${f.firm_kw.toFixed(0)} kW`;
  document.getElementById("dec-var").textContent = `${f.variable_kw.toFixed(0)} kW`;
  document.getElementById("dec-demand").textContent = `${f.demand_kw.toFixed(0)} kW`;
  document.getElementById("dec-gap").textContent = `${f.gap_range_kw[0].toFixed(0)} to ${f.gap_range_kw[1].toFixed(0)} kW`;
  document.getElementById("dec-share").textContent = `${f.renewable_share_pct.toFixed(1)}%`;

  document.getElementById("rec-list").innerHTML = (s.recommendations || [])
    .map((r) => `<li><strong>[${r.asset_id}]</strong> ${r.text}</li>`).join("");

  // Ingest & alerts
  const ing = s.ingest || {};
  document.getElementById("ing-recv").textContent = ing.received ?? 0;
  document.getElementById("ing-bf").textContent = ing.backfilled ?? 0;
  document.getElementById("ing-dup").textContent = ing.duplicates_dropped ?? 0;
  document.getElementById("ing-unk").textContent = ing.unknown_asset ?? 0;

  const alertUl = document.getElementById("alert-list");
  alertUl.innerHTML = alerts.length
    ? alerts.map((al) => `<li class="sev-${al.severity}"><strong>${al.asset_id}</strong> (${al.since_s}s): ${al.text}</li>`).join("")
    : `<li class="muted">No active alerts.</li>`;

  // Update line chart (never plot 0 when all fleet assets are silent)
  const lbl = s.sim_time.slice(11, 16);
  const allSilent = (s.assets || []).length > 0 && unrep.count === (s.assets || []).length && f.confirmed_kw === 0;
  fleetLabels.push(lbl);
  fleetConfirmed.push(allSilent ? null : f.confirmed_kw);
  fleetDemand.push(f.demand_kw);
  if (fleetLabels.length > 60) { fleetLabels.shift(); fleetConfirmed.shift(); fleetDemand.shift(); }
  fleetChart.update("none");

  // Update ratio bar chart
  ratioChart.data.labels = (s.assets || []).map((a) => a.asset_id);
  ratioChart.data.datasets[0].data = (s.assets || []).map((a) => a.ratio ?? 0);
  ratioChart.data.datasets[0].backgroundColor = (s.assets || []).map((a) => {
    if (a.trust === "STALE" || a.trust === "OFFLINE") return "#64748b";
    if (a.ratio == null) return "#475569";
    if (a.ratio >= 0.85) return "#22c55e";
    if (a.ratio >= 0.60) return "#f59e0b";
    return "#ef4444";
  });
  ratioChart.update("none");

  // Update 6-hour outlook chart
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

async function poll() {
  try {
    const url = USE_MOCK ? "/api/state?mock=1" : "/api/state";
    const res = await fetch(url);
    if (res.ok) render(await res.json());
  } catch (e) {
    console.warn("poll error:", e);
  }
}

poll();
setInterval(poll, 1000);
