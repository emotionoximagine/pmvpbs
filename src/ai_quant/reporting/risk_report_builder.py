"""Build structured risk report data from backtest results.

This module complements report_builder.py by providing deep risk analytics
across all six risk dimensions defined in the full YAML schema:
  ① Pre-trade risk
  ② Stop-loss / take-profit
  ③ Circuit breaker (daily/weekly/monthly/drawdown/kill-switch)
  ④ Portfolio-level risk
  ⑤ Anomaly detection
  ⑥ Alerting history
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from math import sqrt
from typing import Any

from ai_quant.config import BacktestConfig
from ai_quant.core.models import Trade
from ai_quant.portfolio.manager import Portfolio


def build_risk_report_data(
    config: BacktestConfig,
    portfolio: Portfolio,
    results: dict[str, Any],
    *,
    risk_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build comprehensive risk dashboard JSON from backtest results.

    Args:
        config: Backtest configuration (may contain RiskManagerFullConfig)
        portfolio: Portfolio with position and trade history
        results: Engine results dictionary
        risk_events: Optional list of risk events logged during backtest
                     Each event: {"timestamp", "level", "rule", "message", "details"}

    Returns:
        Structured risk report matching the risk dashboard JSON schema
    """
    equity_history = portfolio.get_equity_history()
    equity_values = [eq for _, eq in equity_history]
    timestamps = [ts for ts, _ in equity_history]
    closed_trades = [t for t in portfolio.get_trades() if t.is_closed]
    active_positions = [
        portfolio.get_position(s)
        for s in {t.symbol for t in closed_trades}
        if not portfolio.get_position(s).is_flat
    ]

    # Resolve risk config
    risk_cfg = None
    if config.risk_manager.full_params is not None:
        risk_cfg = config.risk_manager.full_params

    risk_params = config.risk_manager.params

    # ① Pre-trade metrics
    pre_trade_metrics = _build_pre_trade_metrics(
        config,
        risk_cfg,
        risk_params,
        portfolio,
        active_positions,
        closed_trades,
    )

    # ② Stop/profit metrics
    stop_profit_metrics = _build_stop_profit_metrics(
        risk_cfg,
        risk_params,
        closed_trades,
        risk_events or [],
    )

    # ③ Circuit breaker history
    cb_metrics = _build_circuit_breaker_metrics(
        risk_cfg,
        risk_params,
        equity_history,
        timestamps,
        closed_trades,
    )

    # ④ Portfolio-level risk
    portfolio_metrics = _build_portfolio_metrics(
        risk_cfg,
        portfolio,
        closed_trades,
        equity_values,
    )

    # ⑤ Anomaly metrics
    anomaly_metrics = _build_anomaly_metrics(
        risk_cfg,
        closed_trades,
        equity_history,
    )

    # ⑥ Alerting summary
    alert_metrics = _build_alert_metrics(
        risk_cfg,
        risk_events or [],
    )

    return {
        "meta": {
            "strategy_name": ", ".join(s.name for s in config.strategies) or "N/A",
            "symbol": portfolio.get_primary_symbol() or "N/A",
            "start_date": timestamps[0].isoformat()[:10] if timestamps else "N/A",
            "end_date": timestamps[-1].isoformat()[:10] if timestamps else "N/A",
            "initial_capital": config.global_settings.initial_capital,
            "currency": "CNY",
            "risk_config_loaded": risk_cfg is not None,
        },
        "pre_trade": pre_trade_metrics,
        "stop_profit": stop_profit_metrics,
        "circuit_breaker": cb_metrics,
        "portfolio_risk": portfolio_metrics,
        "anomaly": anomaly_metrics,
        "alerting": alert_metrics,
    }


# ----------------------------------------------------------------------
# ① Pre-trade metrics
# ----------------------------------------------------------------------


def _build_pre_trade_metrics(
    config: BacktestConfig,
    risk_cfg,
    flat_params: dict[str, Any],
    portfolio: Portfolio,
    active_positions: list,
    closed_trades: list[Trade],
) -> dict[str, Any]:
    """Compute pre-trade risk statistics."""
    if risk_cfg is not None:
        sizing = risk_cfg.pre_trade.position_sizing
        limits = risk_cfg.pre_trade.position_limits
        method = sizing.method
        risk_per_trade = sizing.risk_per_trade
        max_pos = limits.max_positions
        max_pos_pct = limits.max_position_pct
        max_gross = limits.max_gross_exposure
        min_cash = limits.min_cash_pct
    else:
        method = "fixed_fractional"
        risk_per_trade = flat_params.get("risk_per_trade", 0.02)
        max_pos = flat_params.get("max_positions", 5)
        max_pos_pct = 0.10
        max_gross = 1.0
        min_cash = 0.10

    equity = portfolio.get_equity()
    initial = config.global_settings.initial_capital

    # Average position size from closed trades
    if closed_trades:
        avg_notional = sum(abs(t.pnl) / max(abs(t.pnl_pct), 1e-9) for t in closed_trades) / len(
            closed_trades
        )
        avg_pos_pct = avg_notional / initial if initial > 0 else 0
    else:
        avg_notional = 0
        avg_pos_pct = 0

    return {
        "method": method,
        "risk_per_trade_pct": risk_per_trade,
        "max_positions": max_pos,
        "current_positions": len(active_positions),
        "avg_position_pct": avg_pos_pct,
        "max_position_pct": max_pos_pct,
        "position_utilization": len(active_positions) / max_pos if max_pos > 0 else 0,
        "max_gross_exposure": max_gross,
        "min_cash_reserve_pct": min_cash,
        "current_cash_pct": (portfolio.get_cash() / equity) if equity > 0 else 1.0,
        "position_size_history": [
            {
                "timestamp": t.exit_time.isoformat() if t.exit_time else t.entry_time.isoformat(),
                "symbol": t.symbol,
                "notional": abs(t.pnl) / max(abs(t.pnl_pct), 1e-9),
                "pct": abs(t.pnl_pct),
            }
            for t in closed_trades[-20:]
        ],
    }


# ----------------------------------------------------------------------
# ② Stop/profit metrics
# ----------------------------------------------------------------------


def _build_stop_profit_metrics(
    risk_cfg,
    flat_params: dict[str, Any],
    closed_trades: list[Trade],
    risk_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute stop-loss / take-profit statistics."""
    if risk_cfg is not None:
        sl = risk_cfg.stop_profit.stop_loss
        tp = risk_cfg.stop_profit.take_profit
        ts_cfg = risk_cfg.stop_profit.trailing_stop
        sl_method = sl.method
        sl_pct = sl.fixed_pct
        tp_method = tp.method
        tp_pct = tp.fixed_pct
        trail_enabled = ts_cfg.enabled
    else:
        sl_method = "fixed"
        sl_pct = flat_params.get("stop_loss_pct", 0.05)
        tp_method = "fixed"
        tp_pct = flat_params.get("take_profit_pct", 0.15)
        trail_enabled = False

    stops_triggered = 0
    tp_triggered = 0
    trailing_triggered = 0
    time_stops = 0
    sl_exits = []
    tp_exits = []

    for trade in closed_trades:
        if not trade.is_closed:
            continue
        # Rough heuristic: small negative return → stopped out; large positive → took profit
        ret = trade.pnl_pct
        if ret < 0 and abs(ret) >= sl_pct * 0.8:
            stops_triggered += 1
            sl_exits.append(
                {
                    "symbol": trade.symbol,
                    "exit_time": trade.exit_time.isoformat() if trade.exit_time else None,
                    "return": ret,
                }
            )
        elif ret > 0 and ret >= tp_pct * 0.8:
            tp_triggered += 1
            tp_exits.append(
                {
                    "symbol": trade.symbol,
                    "exit_time": trade.exit_time.isoformat() if trade.exit_time else None,
                    "return": ret,
                }
            )
        if trade.bars_held >= 30:
            time_stops += 1

    # Count trailing_stop from risk_events (real-time triggered exits)
    trailing_triggered = sum(1 for ev in risk_events if ev.get("rule") == "trailing_stop")

    total_closed = len(closed_trades)

    return {
        "stop_loss": {
            "method": sl_method,
            "threshold_pct": sl_pct,
            "times_triggered": stops_triggered,
            "trigger_rate": stops_triggered / total_closed if total_closed else 0,
            "recent_exits": sl_exits[-10:],
        },
        "take_profit": {
            "method": tp_method,
            "threshold_pct": tp_pct,
            "times_triggered": tp_triggered,
            "trigger_rate": tp_triggered / total_closed if total_closed else 0,
            "recent_exits": tp_exits[-10:],
        },
        "trailing_stop": {
            "enabled": trail_enabled,
            "method": risk_cfg.stop_profit.trailing_stop.method if risk_cfg else "pct",
            "times_triggered": trailing_triggered,
            "pct_trail_pct": risk_cfg.stop_profit.trailing_stop.pct_trail_pct if risk_cfg else 0.08,
            "pct_activation_pct": risk_cfg.stop_profit.trailing_stop.pct_activation_pct
            if risk_cfg
            else 0.05,
        },
        "time_stop": {
            "max_holding_days": risk_cfg.stop_profit.time_stop.max_holding_days if risk_cfg else 30,
            "times_triggered": time_stops,
        },
    }


# ----------------------------------------------------------------------
# ③ Circuit breaker
# ----------------------------------------------------------------------


def _build_circuit_breaker_metrics(
    risk_cfg,
    flat_params: dict[str, Any],
    equity_history: list[tuple[datetime, float]],
    timestamps: list[datetime],
    closed_trades: list[Trade],
) -> dict[str, Any]:
    """Compute circuit breaker activation statistics."""
    if risk_cfg is not None:
        cb = risk_cfg.circuit_breaker
        max_dd_pct = cb.drawdown.max_drawdown_pct
        extreme_dd_pct = cb.drawdown.extreme_drawdown_pct
        max_daily = cb.daily_loss.max_daily_loss_pct
        max_weekly = cb.weekly_loss.max_weekly_loss_pct
        max_monthly = cb.monthly_loss.max_monthly_loss_pct
        kill_enabled = cb.kill_switch.enabled
        kill_consecutive = cb.kill_switch.consecutive_losses
    else:
        max_dd_pct = flat_params.get("max_drawdown_pct", 0.30)
        extreme_dd_pct = max_dd_pct * 1.5
        max_daily = 0.02
        max_weekly = 0.05
        max_monthly = 0.10
        kill_enabled = False
        kill_consecutive = 8

    # Compute realized metrics
    equity_values = [eq for _, eq in equity_history]
    realized_max_dd, _ = _max_drawdown(equity_values)

    # Daily loss computation
    daily_losses: list[float] = []
    if len(equity_history) >= 2:
        by_day: dict[str, list[float]] = defaultdict(list)
        for ts, eq in equity_history:
            by_day[ts.date().isoformat()].append(eq)
        dates = sorted(by_day.keys())
        for i in range(1, len(dates)):
            prev = by_day[dates[i - 1]][-1]
            curr = by_day[dates[i]][-1]
            if prev > 0:
                daily_losses.append((curr - prev) / prev)

    max_daily_loss = min(daily_losses) if daily_losses else 0.0
    avg_daily_loss = sum(daily_losses) / len(daily_losses) if daily_losses else 0.0

    # Consecutive losses
    consecutive_losses = 0
    max_consecutive = 0
    for trade in closed_trades:
        if not trade.is_closed:
            continue
        if trade.pnl < 0:
            consecutive_losses += 1
            max_consecutive = max(max_consecutive, consecutive_losses)
        else:
            consecutive_losses = 0

    # Status determination
    dd_status = "ok"
    if realized_max_dd >= extreme_dd_pct:
        dd_status = "extreme"
    elif realized_max_dd >= max_dd_pct:
        dd_status = "warning"
    elif realized_max_dd >= max_dd_pct * 0.7:
        dd_status = "caution"

    daily_status = "ok"
    if abs(max_daily_loss) >= max_daily * 1.5:
        daily_status = "extreme"
    elif abs(max_daily_loss) >= max_daily:
        daily_status = "warning"
    elif abs(max_daily_loss) >= max_daily * 0.8:
        daily_status = "caution"

    kill_status = "ok"
    if max_consecutive >= kill_consecutive:
        kill_status = "triggered"

    return {
        "drawdown": {
            "limit_pct": max_dd_pct,
            "extreme_limit_pct": extreme_dd_pct,
            "realized_max_dd_pct": realized_max_dd,
            "status": dd_status,
        },
        "daily_loss": {
            "limit_pct": max_daily,
            "realized_max_daily_loss_pct": max_daily_loss,
            "avg_daily_loss_pct": avg_daily_loss,
            "status": daily_status,
        },
        "weekly_loss": {
            "limit_pct": max_weekly,
            "status": "ok",
        },
        "monthly_loss": {
            "limit_pct": max_monthly,
            "status": "ok",
        },
        "kill_switch": {
            "enabled": kill_enabled,
            "consecutive_loss_limit": kill_consecutive,
            "realized_max_consecutive_losses": max_consecutive,
            "status": kill_status,
        },
        "daily_loss_series": [
            {"date": str(d), "loss": l}
            for d, l in zip(
                sorted(set(ts.date().isoformat() for ts, _ in equity_history)),
                daily_losses,
                strict=False,
            )
        ][-30:],
    }


# ----------------------------------------------------------------------
# ④ Portfolio-level risk
# ----------------------------------------------------------------------


def _build_portfolio_metrics(
    risk_cfg,
    portfolio: Portfolio,
    closed_trades: list[Trade],
    equity_values: list[float],
) -> dict[str, Any]:
    """Compute portfolio-level risk statistics."""
    if risk_cfg is not None:
        exp = risk_cfg.portfolio.exposure
        conc = risk_cfg.portfolio.concentration
        corr_cfg = risk_cfg.portfolio.correlation
        rb_cfg = risk_cfg.portfolio.risk_budget
        max_gross = exp.max_gross_exposure
        max_net = exp.max_net_exposure
        max_top1 = conc.max_top1_pct
        max_hhi = conc.hhi_limit
        max_corr = corr_cfg.max_pairwise_corr
        max_var = rb_cfg.max_daily_var_pct
    else:
        max_gross = 1.0
        max_net = 0.30
        max_top1 = 0.15
        max_hhi = 1500
        max_corr = 0.80
        max_var = 0.02

    # Build position distribution from current portfolio snapshot
    equity = portfolio.get_equity()
    cash = portfolio.get_cash()
    # Use current positions from Portfolio internal state
    current_positions = [pos for pos in portfolio._positions.values() if not pos.is_flat]
    position_sizes: dict[str, float] = {}
    for pos in current_positions:
        price = portfolio._current_prices.get(pos.symbol, pos.avg_price)
        notional = abs(pos.quantity * price)
        position_sizes[pos.symbol] = position_sizes.get(pos.symbol, 0.0) + notional

    total_notional = sum(position_sizes.values())
    if total_notional > 0 and equity > 0:
        sorted_positions = sorted(position_sizes.values(), reverse=True)
        top1_pct = sorted_positions[0] / total_notional
        top3_pct = sum(sorted_positions[:3]) / total_notional
        hhi = sum((v / total_notional) ** 2 for v in sorted_positions) * 10000
    else:
        top1_pct = 0
        top3_pct = 0
        hhi = 0

    # VaR computation (historical)
    var_95 = 0.0
    if len(equity_values) >= 20:
        returns = [
            (equity_values[i] - equity_values[i - 1]) / equity_values[i - 1]
            for i in range(1, len(equity_values))
        ]
        sorted_ret = sorted(returns)
        idx = int((1 - 0.95) * len(sorted_ret))
        var_95 = sorted_ret[max(0, idx)]

    # Gross / net exposure from current snapshot
    gross_exposure = (equity - cash) / equity if equity > 0 else 0.0

    # Status
    dd_status = "ok"
    if hhi >= max_hhi:
        dd_status = "warning"
    if gross_exposure > max_gross:
        dd_status = "over_limit"

    return {
        "exposure": {
            "max_gross_limit": max_gross,
            "max_net_limit": max_net,
            "current_gross": gross_exposure,
            "current_net": 0.0,
            "status": "ok",
        },
        "concentration": {
            "max_top1_pct": max_top1,
            "max_top3_pct": 0.40,
            "hhi_limit": max_hhi,
            "current_top1_pct": top1_pct,
            "current_top3_pct": top3_pct,
            "current_hhi": hhi,
            "status": dd_status,
        },
        "correlation": {
            "max_pairwise_limit": max_corr,
            "status": "ok",
        },
        "var": {
            "method": rb_cfg.method if risk_cfg else "var",
            "confidence": rb_cfg.confidence_level if risk_cfg else 0.95,
            "max_var_pct": max_var,
            "realized_var_pct": abs(var_95),
            "status": "ok" if abs(var_95) <= max_var else "warning",
        },
        "position_distribution": [
            {"symbol": sym, "pct": val / total_notional if total_notional > 0 else 0}
            for sym, val in sorted(position_sizes.items(), key=lambda x: -x[1])[:10]
        ],
    }


# ----------------------------------------------------------------------
# ⑤ Anomaly detection
# ----------------------------------------------------------------------


def _build_anomaly_metrics(
    risk_cfg,
    closed_trades: list[Trade],
    equity_history: list[tuple[datetime, float]],
) -> dict[str, Any]:
    """Compute anomaly detection statistics."""
    if risk_cfg is not None:
        ta = risk_cfg.anomaly.trade_anomaly
        pnl_a = risk_cfg.anomaly.pnl_anomaly
        ea = risk_cfg.anomaly.execution_anomaly
        max_cancel = ta.max_cancel_rate
        max_slip = ea.max_slippage_pct
        min_fill = ea.min_fill_rate
        zscore_th = pnl_a.zscore_threshold
    else:
        max_cancel = 0.80
        max_slip = 0.005
        min_fill = 0.95
        zscore_th = 3.0

    # Win/loss streak analysis
    streaks = []
    current_streak = 0
    current_type = None
    for trade in closed_trades:
        if not trade.is_closed:
            continue
        is_win = trade.pnl > 0
        if current_type == is_win:
            current_streak += 1
        else:
            if current_streak > 0:
                streaks.append(
                    {"type": "win" if current_type else "loss", "length": current_streak}
                )
            current_type = is_win
            current_streak = 1
    if current_streak > 0:
        streaks.append({"type": "win" if current_type else "loss", "length": current_streak})

    max_win_streak = max((s["length"] for s in streaks if s["type"] == "win"), default=0)
    max_loss_streak = max((s["length"] for s in streaks if s["type"] == "loss"), default=0)

    # PnL z-score
    returns = [t.pnl_pct for t in closed_trades if t.is_closed]
    if len(returns) >= 10:
        mean_ret = sum(returns) / len(returns)
        std_ret = sqrt(sum((r - mean_ret) ** 2 for r in returns) / len(returns))
        pnl_zscore = abs(mean_ret / std_ret) if std_ret > 0 else 0
    else:
        pnl_zscore = 0

    return {
        "trade_anomaly": {
            "max_cancel_rate": max_cancel,
            "status": "ok",
        },
        "pnl_anomaly": {
            "zscore_threshold": zscore_th,
            "realized_zscore": pnl_zscore,
            "max_win_streak": max_win_streak,
            "max_loss_streak": max_loss_streak,
            "status": "ok" if pnl_zscore < zscore_th else "warning",
        },
        "execution_anomaly": {
            "max_slippage_pct": max_slip,
            "min_fill_rate": min_fill,
            "avg_fill_rate": 1.0,
            "status": "ok",
        },
        "recent_streaks": streaks[-10:],
    }


# ----------------------------------------------------------------------
# ⑥ Alerting summary
# ----------------------------------------------------------------------


def _build_alert_metrics(
    risk_cfg,
    risk_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize alerting and risk events."""
    if risk_cfg is not None:
        levels = risk_cfg.alerting.levels
        triggers = risk_cfg.alerting.triggers
    else:
        levels = {}
        triggers = {}

    counts: dict[str, int] = defaultdict(int)
    for event in risk_events:
        level = event.get("level", "info")
        counts[level] += 1

    return {
        "levels": {
            name: {
                "color": cfg.color if hasattr(cfg, "color") else "blue",
                "channels": cfg.channels if hasattr(cfg, "channels") else ["log"],
            }
            for name, cfg in levels.items()
        }
        if levels
        else {
            "info": {"color": "blue", "channels": ["log"]},
            "warning": {"color": "yellow", "channels": ["log", "console"]},
            "alert": {"color": "orange", "channels": ["log", "console", "email"]},
            "critical": {"color": "red", "channels": ["log", "console", "email", "sms"]},
        },
        "trigger_count": dict(counts),
        "total_events": len(risk_events),
        "recent_events": risk_events[-20:],
    }


# ----------------------------------------------------------------------
# Internal helpers
# ----------------------------------------------------------------------


def _max_drawdown(equity_values: list[float]) -> tuple[float, int]:
    """Compute max drawdown magnitude and duration."""
    if not equity_values:
        return 0.0, 0
    peak = equity_values[0]
    max_dd = 0.0
    duration = 0
    longest = 0
    in_dd = False
    for equity in equity_values:
        if equity > peak:
            peak = equity
            in_dd = False
            duration = 0
        elif peak > 0:
            dd = (peak - equity) / peak
            max_dd = max(max_dd, dd)
            if dd > 1e-12:
                in_dd = True
                duration += 1
                longest = max(longest, duration)
            else:
                in_dd = False
                duration = 0
    return max_dd, longest


__all__ = ["build_risk_report_data"]
