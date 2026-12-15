// free signals: https://194-242-56-10.sslip.io/m/gh
/* Risk Report Dashboard Renderer */

/* REPORT is injected as a global var in the HTML template */

function fmtPct(v, digits = 1) {
  if (v == null || isNaN(v)) return "—";
  const sign = v >= 0 ? "+" : "";
  return sign + (v * 100).toFixed(digits) + "%";
}

function fmtAbsPct(v, digits = 1) {
  if (v == null || isNaN(v)) return "—";
  return (v * 100).toFixed(digits) + "%";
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

function statusClass(status) {
  const map = {
    ok: "ok",
    caution: "caution",
    warning: "warning",
    extreme: "extreme",
    triggered: "extreme",
    over_limit: "warning",
  };
  return map[status] || "ok";
}

function statusLabel(status) {
  const map = {
    ok: "正常",
    caution: "注意",
    warning: "警告",
    extreme: "极端",
    triggered: "已触发",
    over_limit: "超限",
  };
  return map[status] || status;
}

function fillBar(value, limit, reverse) {
  // reverse: 1 = going up is bad (loss), 0 = going up is good (VaR)
  if (!value && value !== 0) return 0;
  const pct = Math.abs(value / limit);
  return Math.min(pct * 100, 100);
}

function barColor(pct) {
  if (pct >= 100) return getCssVar("--status-extreme") || "#7B0000";
  if (pct >= 80) return getCssVar("--status-warning") || "#E24B4A";
  if (pct >= 60) return getCssVar("--status-caution") || "#D4870E";
  return getCssVar("--status-ok") || "#639922";
}

// ------------------------------------------------------------------
// Header
// ------------------------------------------------------------------
function renderHeader() {
  const m = REPORT.meta || {};
  document.getElementById("hdr-strategy").textContent = m.strategy_name || "—";
  document.getElementById("hdr-symbol").textContent = m.symbol || "—";
  document.getElementById("hdr-period").textContent =
    (m.start_date || "—") + " ~ " + (m.end_date || "—");
  document.getElementById("hdr-capital").textContent = fmtMoney(m.initial_capital);
  document.getElementById("hdr-config-mode").textContent = m.risk_config_loaded ? "完整风控" : "简化配置";
}

// ------------------------------------------------------------------
// Top-level risk KPI row
// ------------------------------------------------------------------
function renderRiskKPIs() {
  const pt = REPORT.pre_trade || {};
  const sp = REPORT.stop_profit || {};
  const cb = REPORT.circuit_breaker || {};
  const pr = REPORT.portfolio_risk || {};
  const an = REPORT.anomaly || {};

  // Determine overall risk level
  const ddStatus = cb.drawdown?.status || "ok";
  const killStatus = cb.kill_switch?.status || "ok";
  const anStatus = an.pnl_anomaly?.status || "ok";
  const overall = [
    ddStatus,
    killStatus,
    anStatus,
    pr.var?.status || "ok",
  ].reduce((worst, s) => {
    const order = ["ok", "caution", "warning", "extreme", "triggered"];
    return order.indexOf(s) > order.indexOf(worst) ? s : worst;
  }, "ok");

  const kpis = [
    {
      id: "kpi-drawdown",
      label: "最大回撤",
      value: fmtAbsPct(cb.drawdown?.realized_max_dd_pct),
      sub: `限制: ${fmtAbsPct(cb.drawdown?.limit_pct)}`,
      status: ddStatus,
    },
    {
      id: "kpi-daily-loss",
      label: "日最大亏损",
      value: fmtPct(cb.daily_loss?.realized_max_daily_loss_pct),
      sub: `限制: ${fmtAbsPct(cb.daily_loss?.limit_pct)}`,
      status: cb.daily_loss?.status || "ok",
    },
    {
      id: "kpi-consecutive",
      label: "最大连续亏损",
      value: an.pnl_anomaly?.max_loss_streak ?? 0,
      sub: `限制: ${cb.kill_switch?.consecutive_loss_limit ?? 8}`,
      status: killStatus,
    },
    {
      id: "kpi-var",
      label: "日 VaR (95%)",
      value: fmtAbsPct(pr.var?.realized_var_pct),
      sub: `限制: ${fmtAbsPct(pr.var?.max_var_pct)}`,
      status: pr.var?.status || "ok",
    },
    {
      id: "kpi-sl",
      label: "止损触发",
      value: sp.stop_loss?.times_triggered ?? 0,
      sub: `触发率: ${fmtPct(sp.stop_loss?.trigger_rate)}`,
      status: "neutral",
    },
    {
      id: "kpi-tp",
      label: "止盈触发",
      value: sp.take_profit?.times_triggered ?? 0,
      sub: `触发率: ${fmtPct(sp.take_profit?.trigger_rate)}`,
      status: "neutral",
    },
  ];

  const container = document.getElementById("risk-kpi-row");
  container.innerHTML = kpis
    .map((k) => {
      const cls = statusClass(k.status);
      return `<div class="kpi-card ${cls}">
        <div class="label">${k.label}</div>
        <div class="value">${k.value}</div>
        <div class="sub">${k.sub}</div>
      </div>`;
    })
    .join("");
}

// ------------------------------------------------------------------
// ① Pre-trade — position sizing
// ------------------------------------------------------------------
function renderPreTrade() {
  const pt = REPORT.pre_trade || {};
  const container = document.getElementById("pretrade-sizing");
  const items = [
    {
      label: "仓位方法",
      value: pt.method || "fixed_fractional",
      limit: null,
      unit: "",
    },
    {
      label: "单笔风险敞口",
      value: fmtAbsPct(pt.risk_per_trade_pct),
      limit: fmtAbsPct(pt.risk_per_trade_pct),
      pct: 100,
    },
    {
      label: "持仓占用",
      value: `${pt.current_positions || 0} / ${pt.max_positions || 10}`,
      limit: pt.max_positions || 10,
      pct: (pt.position_utilization || 0) * 100,
    },
    {
      label: "最大单仓比例",
      value: fmtAbsPct(pt.avg_position_pct),
      limit: fmtAbsPct(pt.max_position_pct),
      pct: (pt.avg_position_pct / (pt.max_position_pct || 0.1)) * 100,
    },
    {
      label: "现金储备比例",
      value: fmtAbsPct(pt.current_cash_pct),
      limit: fmtAbsPct(pt.min_cash_reserve_pct),
      pct: 100,
    },
  ];

  container.innerHTML = items
    .map((item) => {
      const pct = Math.min(item.pct || 0, 100);
      const color = barColor(pct);
      const display = item.value != null ? item.value : "—";
      return `<div class="progress-item">
        <div class="progress-header">
          <span>${item.label}</span>
          <span>${display}</span>
        </div>
        ${item.pct != null ? `<div class="progress-bar"><div class="progress-fill" style="width:${pct}%;background:${color}"></div></div>` : ""}
      </div>`;
    })
    .join("");
}

// ------------------------------------------------------------------
// ② Stop/Profit
// ------------------------------------------------------------------
function renderStopProfit() {
  const sp = REPORT.stop_profit || {};
  const container = document.getElementById("stop-profit-stats");

  const items = [
    {
      label: "止损方法",
      value: sp.stop_loss?.method || "fixed",
      limit: fmtAbsPct(sp.stop_loss?.threshold_pct),
    },
    {
      label: "止损触发次数",
      value: sp.stop_loss?.times_triggered ?? 0,
      limit: sp.stop_loss?.trigger_rate != null ? fmtPct(sp.stop_loss.trigger_rate) : "—",
    },
    {
      label: "止盈方法",
      value: sp.take_profit?.method || "fixed",
      limit: fmtAbsPct(sp.take_profit?.threshold_pct),
    },
    {
      label: "止盈触发次数",
      value: sp.take_profit?.times_triggered ?? 0,
      limit: sp.take_profit?.trigger_rate != null ? fmtPct(sp.take_profit.trigger_rate) : "—",
    },
    {
      label: "跟踪止损",
      value: sp.trailing_stop?.enabled ? "已启用" : "未启用",
      limit: fmtAbsPct(sp.trailing_stop?.pct_trail_pct) + " 激活",
    },
  ];

  container.innerHTML = items
    .map((item) => {
      const display = item.value != null ? item.value : "—";
      return `<div class="progress-item">
        <div class="progress-header">
          <span>${item.label}</span>
          <span>${display}${item.limit ? ` / ${item.limit}` : ""}</span>
        </div>
      </div>`;
    })
    .join("");

  renderSLTPChart(sp);
}

function renderSLTPChart(sp) {
  const sl = sp.stop_loss?.times_triggered || 0;
  const tp = sp.take_profit?.times_triggered || 0;
  const ts = sp.time_stop?.times_triggered || 0;
  const other =
    (REPORT.trades?.total_trades || 0) - sl - tp - ts;

  const ctx = document.getElementById("sl-tp-chart");
  if (!ctx) return;
  new Chart(ctx, {
    type: "bar",
    data: {
      labels: ["止损触发", "止盈触发", "时间止损", "其他平仓"],
      datasets: [
        {
          label: "次数",
          data: [
            sl,
            tp,
            ts,
            Math.max(other, 0),
          ],
          backgroundColor: [
            getCssVar("--status-warning") || "#E24B4A",
            getCssVar("--status-ok") || "#639922",
            getCssVar("--color-blue") || "#378ADD",
            getCssVar("--color-gray") || "#888780",
          ],
          borderRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        y: { beginAtZero: true, ticks: { stepSize: 1 } },
        x: { ticks: { font: { size: 11 } } },
      },
    },
  });
}

// ------------------------------------------------------------------
// ③ Circuit Breaker
// ------------------------------------------------------------------
function renderCircuitBreaker() {
  const cb = REPORT.circuit_breaker || {};

  const cells = [
    {
      label: "日亏损",
      value: fmtPct(cb.daily_loss?.realized_max_daily_loss_pct),
      limit: fmtAbsPct(cb.daily_loss?.limit_pct),
      status: cb.daily_loss?.status || "ok",
      extra: `平均: ${fmtPct(cb.daily_loss?.avg_daily_loss_pct)}`,
    },
    {
      label: "周亏损",
      value: "—",
      limit: fmtAbsPct(cb.weekly_loss?.limit_pct),
      status: cb.weekly_loss?.status || "ok",
    },
    {
      label: "月亏损",
      value: "—",
      limit: fmtAbsPct(cb.monthly_loss?.limit_pct),
      status: cb.monthly_loss?.status || "ok",
    },
    {
      label: "总回撤",
      value: fmtAbsPct(cb.drawdown?.realized_max_dd_pct),
      limit: fmtAbsPct(cb.drawdown?.limit_pct),
      status: cb.drawdown?.status || "ok",
      extra: `极端阈值: ${fmtAbsPct(cb.drawdown?.extreme_limit_pct)}`,
    },
    {
      label: "一键熔断",
      value: `${cb.kill_switch?.realized_max_consecutive_losses || 0} 笔`,
      limit: `${cb.kill_switch?.consecutive_loss_limit || 8} 笔`,
      status: cb.kill_switch?.status || "ok",
    },
  ];

  const container = document.getElementById("circuit-breaker-status");
  container.innerHTML = `<div class="cb-grid">${cells
    .map((cell) => {
      const cls = statusClass(cell.status);
      return `<div class="cb-cell ${cls}">
        <div class="cb-label">${cell.label}</div>
        <div class="cb-value">${cell.value}</div>
        <div class="cb-sub">限制 ${cell.limit}</div>
        ${cell.extra ? `<div class="cb-sub">${cell.extra}</div>` : ""}
        <span class="status-badge ${cls}">${statusLabel(cell.status)}</span>
      </div>`;
    })
    .join("")}</div>`;

  renderDailyLossChart(cb);
}

function renderDailyLossChart(cb) {
  const series = cb.daily_loss_series || [];
  const labels = series.map((d) => d.date);
  const data = series.map((d) => (d.loss || 0) * 100);

  const ctx = document.getElementById("daily-loss-chart");
  if (!ctx || !series.length) return;

  new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "日亏损 %",
          data,
          backgroundColor: data.map((v) =>
            v <= -2
              ? (getCssVar("--status-extreme") || "#7B0000")
              : v <= -1
              ? (getCssVar("--status-warning") || "#E24B4A")
              : v <= -0.5
              ? (getCssVar("--status-caution") || "#D4870E")
              : (getCssVar("--color-gray") || "#ccc")
          ),
          borderRadius: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { maxTicksLimit: 10, font: { size: 9 } } },
        y: {
          ticks: { callback: (v) => v.toFixed(1) + "%", font: { size: 10 } },
          max: 0,
        },
      },
    },
  });
}

// ------------------------------------------------------------------
// ④ Portfolio Risk
// ------------------------------------------------------------------
function renderPortfolioRisk() {
  const pr = REPORT.portfolio_risk || {};
  const container = document.getElementById("portfolio-risk");

  const varPct = pr.var?.max_var_pct || 0.02;
  const varReal = pr.var?.realized_var_pct || 0;
  const varFillPct = Math.min((varReal / varPct) * 100, 100);

  const ddConcStatus = pr.concentration?.status || "ok";
  const ddStatus = pr.exposure?.status || "ok";

  const items = [
    {
      label: "总敞口 (Gross)",
      value: fmtNum(pr.exposure?.current_gross || 0),
      limit: fmtNum(pr.exposure?.max_gross_limit || 1.0),
      pct: (pr.exposure?.current_gross || 0) / (pr.exposure?.max_gross_limit || 1) * 100,
    },
    {
      label: "净敞口 (Net)",
      value: fmtNum(pr.exposure?.current_net || 0),
      limit: fmtNum(pr.exposure?.max_net_limit || 0.3),
      pct: Math.abs(pr.exposure?.current_net || 0) / (pr.exposure?.max_net_limit || 0.3) * 100,
    },
    {
      label: "HHI 集中度",
      value: fmtNum(pr.concentration?.current_hhi || 0, 0),
      limit: pr.concentration?.hhi_limit || 1500,
      pct: (pr.concentration?.current_hhi || 0) / (pr.concentration?.hhi_limit || 1500) * 100,
    },
    {
      label: "最大单仓占比",
      value: fmtAbsPct(pr.concentration?.current_top1_pct),
      limit: fmtAbsPct(pr.concentration?.max_top1_pct),
      pct: (pr.concentration?.current_top1_pct || 0) / (pr.concentration?.max_top1_pct || 0.15) * 100,
    },
    {
      label: "日 VaR (95%)",
      value: fmtAbsPct(varReal),
      limit: fmtAbsPct(varPct),
      pct: varFillPct,
    },
  ];

  container.innerHTML = items
    .map((item) => {
      const pct = Math.min(Math.abs(item.pct || 0), 100);
      const color = barColor(pct);
      return `<div class="progress-item">
        <div class="progress-header">
          <span>${item.label}</span>
          <span>${item.value} / ${item.limit}</span>
        </div>
        <div class="progress-bar"><div class="progress-fill" style="width:${pct}%;background:${color}"></div></div>
      </div>`;
    })
    .join("");
}

// ------------------------------------------------------------------
// ⑤ Anomaly
// ------------------------------------------------------------------
function renderAnomaly() {
  const an = REPORT.anomaly || {};
  const container = document.getElementById("anomaly-status");

  const items = [
    {
      label: "PnL Z-score",
      value: fmtNum(an.pnl_anomaly?.realized_zscore || 0),
      limit: an.pnl_anomaly?.zscore_threshold || 3.0,
      pct: (an.pnl_anomaly?.realized_zscore || 0) / (an.pnl_anomaly?.zscore_threshold || 3) * 100,
    },
    {
      label: "最大连盈",
      value: an.pnl_anomaly?.max_win_streak || 0,
      limit: null,
    },
    {
      label: "最大连亏",
      value: an.pnl_anomaly?.max_loss_streak || 0,
      limit: an.pnl_anomaly?.zscore_threshold || 8,
      pct: (an.pnl_anomaly?.max_loss_streak || 0) / 10 * 100,
    },
    {
      label: "成交率",
      value: fmtPct(an.execution_anomaly?.avg_fill_rate || 1.0),
      limit: fmtAbsPct(an.execution_anomaly?.min_fill_rate || 0.95),
      pct: (an.execution_anomaly?.avg_fill_rate || 1) / (an.execution_anomaly?.min_fill_rate || 0.95) * 100,
    },
    {
      label: "最大滑点",
      value: fmtAbsPct(an.execution_anomaly?.max_slippage_pct || 0),
      limit: fmtAbsPct(an.execution_anomaly?.max_slippage_pct || 0.005),
      pct: 50,
    },
  ];

  container.innerHTML = items
    .map((item) => {
      const pct = Math.min(Math.abs(item.pct || 50), 100);
      const color = barColor(pct);
      const display = item.value != null ? item.value : "—";
      const limitStr = item.limit != null ? ` / ${item.limit}` : "";
      return `<div class="progress-item">
        <div class="progress-header">
          <span>${item.label}</span>
          <span>${display}${limitStr}</span>
        </div>
        ${item.pct != null ? `<div class="progress-bar"><div class="progress-fill" style="width:${pct}%;background:${color}"></div></div>` : ""}
      </div>`;
    })
    .join("");
}

// ------------------------------------------------------------------
// ⑥ Alerting
// ------------------------------------------------------------------
function renderAlerting() {
  const al = REPORT.alerting || {};
  const container = document.getElementById("alert-summary");

  const counts = al.trigger_count || {};
  const levelColors = {
    info: "#378ADD",
    warning: "#D4870E",
    alert: "#E24B4A",
    critical: "#7B0000",
  };

  const total = al.total_events || 0;

  container.innerHTML = Object.entries(counts).length
    ? Object.entries(counts)
        .map(([level, count]) => {
          const pct = total > 0 ? (count / total) * 100 : 0;
          const color = levelColors[level] || "#888";
          return `<div class="progress-item">
            <div class="progress-header">
              <span class="status-badge" style="background:${color}20;color:${color}">${level}</span>
              <span>${count} 次</span>
            </div>
            <div class="progress-bar"><div class="progress-fill" style="width:${pct}%;background:${color}"></div></div>
          </div>`;
        })
        .join("")
    : '<p style="font-size:12px;color:#888">暂无告警事件记录</p>';

  // Alert table
  const events = al.recent_events || [];
  const levelBg = {
    info: "alert-level-info",
    warning: "alert-level-warning",
    alert: "alert-level-alert",
    critical: "alert-level-critical",
  };
  document.getElementById("alert-table-body").innerHTML = events.length
    ? events
        .map((e) => {
          const cls = levelBg[e.level] || "alert-level-info";
          return `<tr>
            <td>${(e.timestamp || "").slice(0, 16)}</td>
            <td><span class="status-badge ${cls.replace("alert-level-", "")}">${e.level || "info"}</span></td>
            <td>${e.rule || "—"}</td>
            <td>${e.message || "—"}</td>
          </tr>`;
        })
        .join("")
    : '<tr><td colspan="4" style="text-align:center;color:#888">暂无告警事件</td></tr>';
}

// ------------------------------------------------------------------
// Color toggle + init
// ------------------------------------------------------------------
function setupColorToggle() {
  const btn = document.getElementById("color-toggle");
  let mode = "ashare";
  btn.addEventListener("click", () => {
    mode = mode === "ashare" ? "international" : "ashare";
    document.documentElement.dataset.colorMode = mode === "international" ? "international" : "";
    btn.textContent = mode === "ashare" ? "A股色彩" : "国际色彩";
    location.reload();
  });
}

function initDashboard() {
  renderHeader();
  renderRiskKPIs();
  renderPreTrade();
  renderStopProfit();
  renderCircuitBreaker();
  renderPortfolioRisk();
  renderAnomaly();
  renderAlerting();
  setupColorToggle();
}

document.addEventListener("DOMContentLoaded", initDashboard);
