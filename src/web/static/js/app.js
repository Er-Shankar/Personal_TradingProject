/**
 * Trading Terminal — client-side logic
 * Uses Plotly for charts and vanilla JS (HTMX handles server interactions).
 */

"use strict";

// ── Chart utilities ───────────────────────────────────────────────────────────

const PlotlyConfig = { responsive: true, displaylogo: false,
  modeBarButtonsToRemove: ["lasso2d","select2d","autoScale2d"] };

function renderChart(divId, jsonStr) {
  try {
    const data = JSON.parse(jsonStr);
    Plotly.react(divId, data.data || [], data.layout || {}, PlotlyConfig);
  } catch(e) {
    console.warn("Chart render failed:", e);
  }
}


// ── Stock Explorer ────────────────────────────────────────────────────────────

const Explorer = {
  state: {
    sym:    "",
    period: "1Y",
    type:   "candlestick",
    agg:    "D",
    ema20:  true, ema50: true, ema200: true,
    bb:     false, vol: true, rsi: true, macd: false,
    compare: "",
  },

  init() {
    // Stock selector
    const sel = document.getElementById("stock-selector");
    if (sel) {
      sel.addEventListener("change", () => {
        this.state.sym = sel.value;
        this.fetchChart();
        this.fetchSummary();
      });
      this.state.sym = sel.value;
    }

    // Period buttons
    document.querySelectorAll(".period-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".period-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        this.state.period = btn.dataset.period;
        this.fetchChart();
      });
    });

    // Chart type
    const typeEl = document.getElementById("chart-type");
    if (typeEl) typeEl.addEventListener("change", () => {
      this.state.type = typeEl.value;
      this.fetchChart();
    });

    // Aggregation
    document.querySelectorAll(".agg-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".agg-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        this.state.agg = btn.dataset.agg;
        this.fetchChart();
      });
    });

    // Indicator toggles
    document.querySelectorAll(".indicator-toggle").forEach(btn => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.indicator;
        this.state[key] = !this.state[key];
        btn.classList.toggle("on", this.state[key]);
        this.fetchChart();
      });
    });

    // Compare
    const cmp = document.getElementById("compare-sym");
    if (cmp) {
      cmp.addEventListener("change", () => {
        this.state.compare = cmp.value;
        this.fetchChart();
      });
    }

    // Scale toggle
    const scaleBtn = document.getElementById("scale-toggle");
    if (scaleBtn) scaleBtn.addEventListener("click", () => {
      const div = document.getElementById("main-chart");
      const current = div._fullLayout?.yaxis?.type || "linear";
      Plotly.relayout(div, {"yaxis.type": current === "log" ? "linear" : "log"});
    });

    // Export
    const expBtn = document.getElementById("export-chart");
    if (expBtn) expBtn.addEventListener("click", () => {
      Plotly.downloadImage("main-chart", {format:"png", filename:"chart", width:1600, height:900});
    });

    // Initial load
    if (this.state.sym) {
      this.fetchChart();
      this.fetchSummary();
    }
  },

  fetchChart() {
    const s = this.state;
    const params = new URLSearchParams({
      sym: s.sym, period: s.period, chart_type: s.type, agg: s.agg,
      ema20: s.ema20?1:0, ema50: s.ema50?1:0, ema200: s.ema200?1:0,
      bb: s.bb?1:0, vol: s.vol?1:0, rsi: s.rsi?1:0, macd: s.macd?1:0,
      compare: s.compare,
    });
    const loadEl = document.getElementById("chart-loading");
    if (loadEl) loadEl.style.display = "block";

    fetch(`/api/chart/stock?${params}`)
      .then(r => r.json())
      .then(data => {
        renderChart("main-chart", data.chart);
        if (loadEl) loadEl.style.display = "none";
      })
      .catch(e => {
        if (loadEl) loadEl.style.display = "none";
        console.error("Chart fetch failed:", e);
      });
  },

  fetchSummary() {
    fetch(`/api/stock/summary?sym=${this.state.sym}`)
      .then(r => r.json())
      .then(data => {
        this.renderSummary(data);
      });
  },

  renderSummary(d) {
    const el = document.getElementById("stock-summary");
    if (!el || !d.close) return;
    const chgClass = d.chg_pct >= 0 ? "text-success" : "text-danger";
    const sigClass = {BUY:"sig-buy", SELL:"sig-sell", HOLD:"sig-hold"}[d.signal] || "";
    el.innerHTML = `
      <div class="d-flex align-items-baseline gap-2 mb-2">
        <span class="fw-bold fs-4 text-white">₹${d.close.toLocaleString("en-IN")}</span>
        <span class="${chgClass} fs-6">${d.chg_pct >= 0 ? "+" : ""}${d.chg_pct}%</span>
      </div>
      ${d.signal !== "-" ? `<div class="mb-3"><span class="sig-badge ${sigClass}">${d.signal}</span>
        <span class="ms-2 text-muted small">Score ${d.score}</span></div>` : ""}
      <div class="stat-row"><span class="stat-label">RSI (14)</span>
        <span class="stat-value">${d.rsi}</span></div>
      <div class="stat-row"><span class="stat-label">vs EMA 200</span>
        <span class="stat-value ${d.ema200_pos==="ABOVE"?"text-success":"text-danger"}">${d.ema200_pos}</span></div>
      <div class="stat-row"><span class="stat-label">52w Position</span>
        <span class="stat-value">${d.w52_pct}%</span></div>
      <div class="stat-row"><span class="stat-label">Volume Ratio</span>
        <span class="stat-value">${d.vol_ratio}×</span></div>
      <div class="stat-row"><span class="stat-label">ATR (14)</span>
        <span class="stat-value">₹${d.atr}</span></div>
      ${d.entry !== "-" ? `
      <hr style="border-color:var(--border)">
      <div class="stat-row"><span class="stat-label">Entry</span>
        <span class="stat-value text-white">₹${d.entry}</span></div>
      <div class="stat-row"><span class="stat-label">Stop Loss</span>
        <span class="stat-value text-danger">₹${d.stop_loss}</span></div>
      <div class="stat-row"><span class="stat-label">Target</span>
        <span class="stat-value text-success">₹${d.target}</span></div>
      <div class="stat-row"><span class="stat-label">R:R</span>
        <span class="stat-value text-warning">${d.rr_ratio}</span></div>
      ` : ""}
      ${d.reasons ? `<div class="mt-2 text-muted small">${d.reasons.split(" | ").map(r=>`<div>• ${r}</div>`).join("")}</div>` : ""}
    `;
  },
};


// ── Overview charts ───────────────────────────────────────────────────────────

function initOverviewCharts() {
  const niftyEl  = document.getElementById("nifty-chart-json");
  const donutEl  = document.getElementById("donut-chart-json");
  const treemapEl= document.getElementById("treemap-chart-json");

  if (niftyEl)   renderChart("nifty-chart",   niftyEl.textContent.trim());
  if (donutEl)   renderChart("donut-chart",   donutEl.textContent.trim());
  if (treemapEl) renderChart("treemap-chart", treemapEl.textContent.trim());
}


// ── Backtest result charts ────────────────────────────────────────────────────

function initBacktestCharts() {
  ["eq-chart","dd-chart","mh-chart"].forEach(id => {
    const jsonEl = document.getElementById(`${id}-json`);
    if (jsonEl) renderChart(id, jsonEl.textContent.trim());
  });
}

// HTMX after-settle hook for dynamically loaded partials
document.addEventListener("htmx:afterSettle", (evt) => {
  initBacktestCharts();
});


// ── Watchlist ─────────────────────────────────────────────────────────────────

function addToWatchlist(symbol, company) {
  fetch("/api/watchlist", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({symbol, company}),
  }).then(() => {
    const btn = document.querySelector(`[data-wl="${symbol}"]`);
    if (btn) { btn.textContent = "★"; btn.classList.add("text-warning"); }
  });
}


// ── Init ──────────────────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
  initOverviewCharts();

  if (document.getElementById("main-chart")) {
    Explorer.init();
  }

  // Watchlist buttons
  document.querySelectorAll("[data-wl]").forEach(btn => {
    btn.addEventListener("click", () => {
      addToWatchlist(btn.dataset.wl, btn.dataset.company || "");
    });
  });
});
