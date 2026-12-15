/* Quant Backtest Dashboard Renderer */

const REPORT = typeof REPORT_DATA !== "undefined" ? REPORT_DATA : {};

function fmtPct(v, digits = 1) {
  if (v == null || isNaN(v)) return "—";
  const sign = v >= 0 ? "+" : "";
  return sign + (v * 100).toFixed(digits) + "%";
}

function fmtDd(v, digits = 1) {
  if (v == null || isNaN(v)) return "—";
  return v.toFixed(digits) + "%";
}

function fmtNum(v, digits = 2) {
  if (v == null || isNaN(v)) return "—";
  return Number(v).toFixed(digits);
}

function fmtMoney(v) {
  if (v == null || isNaN(v)) return "—";
  return "¥" + Number(v).toLocaleString("zh-CN", { maximumFractionDigits: 0 });
}

function getCssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function downsample(data, maxPoints = 500) {
  if (data.length <= maxPoints) return data;
  const step = Math.ceil(data.length / maxPoints);
  const result = [];
  for (let i = 0; i < data.length; i += step) result.push(data[i]);
  if (result[result.length - 1] !== data[data.length - 1]) {
    result.push(data[data.length - 1]);
  }
  return result;
}

function renderHeader() {
  const m = REPORT.meta || {};
  document.getElementById("hdr-strategy").textContent = m.strategy_name || "—";
  document.getElementById("hdr-symbol").textContent = m.symbol || "—";
  document.getElementById("hdr-period").textContent =
    (m.start_date || "—") + " ~ " + (m.end_date || "—");
  document.getElementById("hdr-capital").textContent = fmtMoney(m.initial_capital);

  // Multi-stock header.
  if (REPORT.is_multistock && m.symbols && m.symbols.length > 1) {
    document.getElementById("hdr-multi").style.display = "";
    document.getElementById("hdr-n-syms").textContent = m.symbols.length;
    document.getElementById("hdr-symbol").textContent = m.symbols.join(", ");
  }
}

function renderKPIs() {
  const ret = REPORT.returns || {};
  const risk = REPORT.risk || {};
  const trades = REPORT.trades || {};
  const ai = REPORT.ai_model || {};
  const bench = REPORT.benchmark || {};

  const kpis = [
    {
      id: "kpi-return",
      label: "累计收益率",
      value: fmtPct(ret.cumulative_return),
      sub: `年化: ${fmtPct(ret.annualized_return)} | 基准: ${fmtPct(bench.excess_return != null ? ret.cumulative_return - bench.excess_return : 0)}`,
      cls: ret.cumulative_return >= 0 ? "positive" : "negative",
    },
    {
      id: "kpi-sharpe",
      label: "夏普比率",
      value: fmtNum(risk.sharpe_ratio),
      sub: `Sortino: ${fmtNum(risk.sortino_ratio)} | Calmar: ${fmtNum(risk.calmar_ratio)}`,
      cls: risk.sharpe_ratio < 1 ? "alert" : "neutral",
    },
    {
      id: "kpi-drawdown",
      label: "最大回撤",
      value: fmtDd(risk.max_drawdown),
      sub: `持续: ${risk.max_drawdown_duration || 0} bars`,
      cls: Math.abs(risk.max_drawdown) > 0.2 ? "alert" : "negative",
    },
    {
      id: "kpi-winrate",
      label: "胜率",
      value: fmtPct(trades.win_rate),
      sub: `盈亏比: ${fmtNum(trades.profit_loss_ratio)} | 交易: ${trades.total_trades || 0}`,
      cls: trades.win_rate < 0.4 ? "alert" : "neutral",
    },
    {
      id: "kpi-accuracy",
      label: "信号准确率",
      value: fmtPct(ai.directional_accuracy),
      sub: `F1: ${fmtPct(ai.f1_score)} | P: ${fmtPct(ai.precision)}`,
      cls: "neutral",
    },
  ];

  const container = document.getElementById("kpi-row");
  container.innerHTML = kpis
    .map(
      (k) => `
    <div class="kpi-card ${k.cls}">
      <div class="label">${k.label}</div>
      <div class="value">${k.value}</div>
      <div class="sub">${k.sub}</div>
    </div>`
    )
    .join("");
}

function renderEquityChart() {
  const ret = REPORT.returns || {};
  const equity = downsample(ret.equity_curve || []);
  const benchmark = downsample(ret.benchmark_curve || []);
  const labels = equity.map((p) => p[0].slice(0, 10));

  const ctx = document.getElementById("equity-chart");
  new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "策略净值",
          data: equity.map((p) => p[1]),
          borderColor: getCssVar("--color-profit-dark"),
          backgroundColor: "rgba(163, 45, 45, 0.05)",
          fill: true,
          tension: 0.2,
          borderWidth: 1.5,
          pointRadius: 0,
        },
        {
          label: "基准 (买入持有)",
          data: benchmark.map((p) => p[1]),
          borderColor: getCssVar("--color-gray"),
          borderDash: [4, 4],
          fill: false,
          tension: 0.2,
          borderWidth: 1,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { position: "top", labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: {
          callbacks: {
            label: (ctx) => ctx.dataset.label + ": " + fmtMoney(ctx.parsed.y),
          },
        },
      },
      scales: {
        x: { ticks: { maxTicksLimit: 8, font: { size: 10 } } },
        y: { ticks: { callback: (v) => fmtMoney(v), font: { size: 10 } } },
      },
    },
  });
}

function renderDrawdownChart() {
  const risk = REPORT.risk || {};
  const dd = downsample(risk.drawdown_curve || []);
  const labels = dd.map((p) => p[0].slice(0, 10));

  // Symmetric Y scale centered at 0, sized to show negative portion with room
  const minDD = Math.min(...dd.map((p) => p[1]), 0);
  const absMax = Math.abs(minDD);
  const yMax = absMax * 1.2;
  const yMin = -yMax;

  const ctx = document.getElementById("drawdown-chart");
  new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "回撤 %",
          data: dd.map((p) => p[1]),
          borderColor: getCssVar("--color-loss-dark"),
          backgroundColor: "rgba(59, 109, 17, 0.08)",
          fill: true,
          tension: 0.2,
          borderWidth: 1.5,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        annotation: {},
      },
      scales: {
        x: { ticks: { maxTicksLimit: 6, font: { size: 10 } } },
        y: {
          ticks: { callback: (v) => v.toFixed(2) + "%", font: { size: 10 } },
          min: yMin,
          max: yMax,
        },
      },
    },
  });
}

function renderRadarChart() {
  const risk = REPORT.risk || {};
  const trades = REPORT.trades || {};
  const bench = REPORT.benchmark || {};

  const sharpe = Math.min((risk.sharpe_ratio || 0) / 3, 1);
  const sortino = Math.min((risk.sortino_ratio || 0) / 4, 1);
  const calmar = Math.min((risk.calmar_ratio || 0) / 5, 1);
  const winRate = trades.win_rate || 0;
  const plRatio = Math.min((trades.profit_loss_ratio || 0) / 3, 1);
  const alpha = Math.min(Math.max(bench.alpha || 0, 0) / 0.3, 1);

  const ctx = document.getElementById("radar-chart");
  new Chart(ctx, {
    type: "radar",
    data: {
      labels: ["Sharpe", "Sortino", "Calmar", "WinRate", "P/L Ratio", "Alpha"],
      datasets: [
        {
          label: "策略",
          data: [sharpe, sortino, calmar, winRate, plRatio, alpha],
          borderColor: getCssVar("--color-blue"),
          backgroundColor: "rgba(55, 138, 221, 0.3)",
          borderWidth: 1.5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        r: {
          beginAtZero: true,
          max: 1,
          ticks: { stepSize: 0.2, display: false },
          pointLabels: { font: { size: 11 } },
        },
      },
      plugins: { legend: { display: false } },
    },
  });
}

function heatmapColor(ret) {
  const clamped = Math.max(-0.05, Math.min(0.06, ret));
  if (clamped >= 0) {
    if (clamped < 0.02) return { bg: "#FCEBEB", fg: "#333" };
    if (clamped < 0.03) return { bg: "#F09595", fg: "#333" };
    if (clamped < 0.04) return { bg: "#E24B4A", fg: "#fff" };
    if (clamped < 0.05) return { bg: "#A32D2D", fg: "#fff" };
    return { bg: "#6B1E1E", fg: "#fff" };
  }
  if (clamped > -0.01) return { bg: "#EAF3DE", fg: "#333" };
  if (clamped > -0.02) return { bg: "#C0DD97", fg: "#333" };
  if (clamped > -0.03) return { bg: "#97C459", fg: "#333" };
  return { bg: "#639922", fg: "#fff" };
}

function renderHeatmap() {
  const monthly = REPORT.returns?.monthly_returns || [];
  const container = document.getElementById("heatmap-container");
  if (!monthly.length) {
    container.innerHTML = '<p style="color:#888;font-size:13px">暂无月度数据</p>';
    return;
  }

  const byYear = {};
  monthly.forEach((m) => {
    if (!byYear[m.year]) byYear[m.year] = {};
    byYear[m.year][m.month] = m.return;
  });

  let html = "";
  Object.keys(byYear)
    .sort()
    .forEach((year) => {
      html += `<div class="heatmap-year">${year}</div><div class="heatmap-grid">`;
      for (let mo = 1; mo <= 12; mo++) {
        const ret = byYear[year][mo];
        if (ret == null) {
          html += `<div class="heatmap-cell" style="background:#f0f0f0;color:#ccc">—</div>`;
        } else {
          const c = heatmapColor(ret);
          html += `<div class="heatmap-cell" style="background:${c.bg};color:${c.fg}">
            <div>${mo}月</div><div>${fmtPct(ret)}</div></div>`;
        }
      }
      html += "</div>";
    });
  container.innerHTML = html;
}

function renderTradeDistribution() {
  const dist = REPORT.trades?.pnl_distribution || [];
  const ctx = document.getElementById("trade-dist-chart");

  const labels = dist.map((d) => d.bucket);
  const counts = dist.map((d) => d.count);
  const colors = dist.map((d) =>
    d.type === "profit" ? getCssVar("--color-profit") : getCssVar("--color-loss")
  );

  new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [{ label: "交易次数", data: counts, backgroundColor: colors, borderRadius: 3 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { font: { size: 9 }, maxRotation: 45 } },
        y: { beginAtZero: true, ticks: { stepSize: 1 } },
      },
    },
  });
}

function renderAIMetrics() {
  const ai = REPORT.ai_model || {};
  const cm = ai.confusion_matrix || {};

  const metrics = [
    { label: "精确率 (Precision)", value: ai.precision, color: "#639922", threshold: 0.6 },
    { label: "召回率 (Recall)", value: ai.recall, color: "#378ADD", threshold: 0.55 },
    { label: "F1 分数", value: ai.f1_score, color: "#534AB7", threshold: 0.55 },
    { label: "方向准确率", value: ai.directional_accuracy, color: "#D4537E", threshold: 0.52 },
    { label: "信号信噪比", value: Math.min(ai.signal_snr / 3, 1), color: "#993556", threshold: 0.5, raw: ai.signal_snr },
  ];

  document.getElementById("ai-progress").innerHTML = metrics
    .map((m) => {
      const pct = Math.min((m.value || 0) * 100, 100);
      const display = m.raw != null ? fmtNum(m.raw) : fmtPct(m.value);
      return `<div class="progress-item">
        <div class="progress-header"><span>${m.label}</span><span>${display}</span></div>
        <div class="progress-bar"><div class="progress-fill" style="width:${pct}%;background:${m.color}"></div></div>
      </div>`;
    })
    .join("");

  document.getElementById("confusion-matrix").innerHTML = `
    <div class="cm-cell tp"><div class="cm-value">${cm.tp || 0}</div><div class="cm-label">TP 正确看涨</div></div>
    <div class="cm-cell fp"><div class="cm-value">${cm.fp || 0}</div><div class="cm-label">FP 误判看涨</div></div>
    <div class="cm-cell fn"><div class="cm-value">${cm.fn || 0}</div><div class="cm-label">FN 漏判看跌</div></div>
    <div class="cm-cell tn"><div class="cm-value">${cm.tn || 0}</div><div class="cm-label">TN 正确看跌</div></div>`;
}

function renderBenchmarkTable() {
  const b = REPORT.benchmark || {};
  const rows = [
    ["Alpha", fmtNum(b.alpha, 4), "策略超额收益 (年化)"],
    ["Beta", fmtNum(b.beta, 2), "对基准的敏感度"],
    ["信息比率 (IR)", fmtNum(b.information_ratio, 2), "单位主动风险的超额收益"],
    ["跟踪误差 (TE)", fmtNum(b.tracking_error, 4), "与基准的偏离程度"],
    ["R²", fmtNum(b.r_squared, 2), "收益被基准解释的比例"],
    ["超额收益", fmtPct(b.excess_return), "绝对超额表现"],
  ];

  document.getElementById("benchmark-table").innerHTML = `
    <table class="benchmark-table">
      <thead><tr><th>指标</th><th>值</th><th>含义</th></tr></thead>
      <tbody>${rows.map((r) => `<tr><td>${r[0]}</td><td><strong>${r[1]}</strong></td><td>${r[2]}</td></tr>`).join("")}</tbody>
    </table>`;
}

function renderMultiStock() {
  const symbols = REPORT.symbols || [];
  if (!REPORT.is_multistock || symbols.length === 0) return;

  // Show the multi-stock section.
  document.getElementById("multi-stock-section").style.display = "";
  document.getElementById("ms-n-symbols").textContent = symbols.length;

  // Render symbol cards.
  const grid = document.getElementById("symbol-grid");
  grid.innerHTML = symbols.map((s) => {
    const stats = s.stats || {};
    const cls = stats.total_pnl > 0 ? "perf-good" : stats.total_pnl < 0 ? "perf-bad" : "perf-neutral";
    const pnlSign = stats.total_pnl >= 0 ? "+" : "";
    return `<div class="sym-card">
      <div class="sym-name">${s.symbol}</div>
      <div class="sym-return" style="color:${stats.total_pnl >= 0 ? 'var(--color-loss-dark)' : 'var(--color-profit-dark)'}">${pnlSign}${stats.total_pnl.toLocaleString('en-US', { maximumFractionDigits: 0 })}</div>
      <div class="sym-stat">${stats.n_trades}笔 · 胜率${((stats.win_rate || 0) * 100).toFixed(0)}%</div>
      <div class="sym-stat" style="margin-top:2px">
        <span class="perf-badge ${cls}">${fmtPct(stats.profit_factor || 0)}盈亏比</span>
      </div>
    </div>`;
  }).join("");

  // Render per-symbol trade table.
  const tbody = document.getElementById("ms-trade-table-body");
  tbody.innerHTML = symbols.map((s) => {
    const st = s.stats || {};
    return `<tr>
      <td><strong>${s.symbol}</strong></td>
      <td>${st.n_trades}</td>
      <td>${((st.win_rate || 0) * 100).toFixed(0)}%</td>
      <td>${fmtNum(st.profit_factor || 0)}</td>
      <td style="color:${(st.total_pnl || 0) >= 0 ? 'var(--color-loss-dark)' : 'var(--color-profit-dark)'}">${(st.total_pnl || 0) >= 0 ? '+' : ''}${(st.total_pnl || 0).toLocaleString('en-US', { maximumFractionDigits: 0 })}</td>
    </tr>`;
  }).join("");
}

function renderTradeTable() {
  const trades = REPORT.trades?.trade_list || [];
  const tbody = trades
    .map((t) => {
      const cls = t.return >= 0 ? "profit" : "loss";
      return `<tr>
        <td>${(t.entry_time || "").slice(0, 10)}</td>
        <td>${(t.exit_time || "").slice(0, 10)}</td>
        <td>${t.direction}</td>
        <td>${fmtNum(t.entry_price)}</td>
        <td>${fmtNum(t.exit_price)}</td>
        <td class="${cls}">${fmtPct(t.return)}</td>
        <td class="${cls}">${fmtNum(t.pnl)}</td>
        <td>${t.signal_type || "—"}</td>
      </tr>`;
    })
    .join("");

  document.getElementById("trade-table-body").innerHTML =
    tbody || '<tr><td colspan="8" style="text-align:center;color:#888">暂无交易记录</td></tr>';
}

function setupThemeToggle() {
  const btn = document.getElementById("theme-toggle");
  let dark = false;
  btn.addEventListener("click", () => {
    dark = !dark;
    if (dark) {
      document.documentElement.setAttribute("data-theme", "dark");
      btn.textContent = "浅色模式";
    } else {
      document.documentElement.removeAttribute("data-theme");
      btn.textContent = "深色模式";
    }
  });
}

function initDashboard() {
  renderHeader();
  renderKPIs();
  renderEquityChart();
  renderDrawdownChart();
  renderRadarChart();
  renderHeatmap();
  renderTradeDistribution();
  renderAIMetrics();
  renderBenchmarkTable();
  renderTradeTable();
  renderMultiStock();
  setupThemeToggle();
}

document.addEventListener("DOMContentLoaded", initDashboard);
