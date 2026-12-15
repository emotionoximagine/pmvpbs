# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Build structured report data for the visualization dashboard."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from math import sqrt
from typing import Any

from ai_quant.config import BacktestConfig
from ai_quant.core.models import Trade
from ai_quant.portfolio.manager import Portfolio


def build_report_data(
    config: BacktestConfig,
    portfolio: Portfolio,
    results: dict[str, Any],
) -> dict[str, Any]:
    """Build dashboard JSON from backtest results.

    Args:
        config: Backtest configuration
        portfolio: Portfolio with history and trades
        results: Engine results dictionary

    Returns:
        Structured report matching the dashboard JSON schema
    """
    perf = results.get("performance", {})
    equity_history = portfolio.get_equity_history()
    price_history = portfolio.get_price_history()
    closed_trades = [t for t in portfolio.get_trades() if t.is_closed]

    # Deduplicate equity_history: one entry per timestamp (multi-stock has N per ts).
    seen_ts: set = set()
    unique_equity: list[tuple[datetime, float]] = []
    for ts, eq in equity_history:
        if ts not in seen_ts:
            seen_ts.add(ts)
            unique_equity.append((ts, eq))

    timestamps = [ts.isoformat() for ts, _ in unique_equity]
    equity_values = [eq for _, eq in unique_equity]
    benchmark_values = _build_benchmark_curve(
        config.global_settings.initial_capital,
        price_history,
        len(equity_values),
    )

    drawdown_curve = _compute_drawdown_curve(equity_values, timestamps)
    max_drawdown, max_dd_duration = _max_drawdown_stats(equity_values)
    monthly_returns = _compute_monthly_returns(unique_equity)
    pnl_distribution = _compute_pnl_distribution(closed_trades)

    # Prefer portfolio equity metrics; analyzer may still provide risk ratios.
    total_return = (
        (equity_values[-1] / equity_values[0] - 1.0)
        if len(equity_values) >= 2 and equity_values[0] > 0
        else perf.get("total_return", 0.0)
    )
    win_rate = (
        (len([t for t in closed_trades if t.is_winning]) / len(closed_trades))
        if closed_trades
        else perf.get("win_rate", 0.0)
    )
    benchmark_return = _benchmark_total_return(benchmark_values)
    excess_return = total_return - benchmark_return

    profit_factor = perf.get("profit_factor", 0.0)
    if closed_trades:
        gross_profit = sum(t.pnl for t in closed_trades if t.pnl > 0)
        gross_loss = abs(sum(t.pnl for t in closed_trades if t.pnl < 0))
        if gross_loss > 0:
            profit_factor = gross_profit / gross_loss
        elif gross_profit > 0:
            profit_factor = float("inf")
        else:
            profit_factor = 0.0
    pl_ratio = profit_factor if profit_factor != float("inf") else 3.0

    # Multi-stock detection: auto-detect from config symbols list.
    cfg_symbols = config.data_source.params.get("symbols", [])
    if isinstance(cfg_symbols, str):
        cfg_symbols = [cfg_symbols]
    symbols_list: list[str] = [s.strip() for s in cfg_symbols if s]
    is_multistock = len(symbols_list) > 1

    # Per-symbol trade stats.
    sym_trades: dict[str, list[Trade]] = defaultdict(list)
    for t in closed_trades:
        sym_trades[t.symbol].append(t)

    sym_stats_list: list[dict[str, Any]] = []
    for sym in symbols_list:
        trades = sym_trades.get(sym, [])
        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl < 0]
        total_pnl = sum(t.pnl for t in trades)
        avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0.0
        avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0.0
        pf_num = sum(t.pnl for t in wins)
        pf_den = abs(sum(t.pnl for t in losses))
        sym_stats_list.append({
            "symbol": sym,
            "stats": {
                "n_trades": len(trades),
                "wins": len(wins),
                "losses": len(losses),
                "win_rate": len(wins) / len(trades) if trades else 0.0,
                "total_pnl": total_pnl,
                "avg_win": avg_win,
                "avg_loss": avg_loss,
                "profit_factor": pf_num / pf_den if pf_den > 0 else 0.0,
            },
        })

    return {
        "meta": {
            "strategy_name": ", ".join(s.name for s in config.strategies) or "N/A",
            "symbol": portfolio.get_primary_symbol() or "N/A",
            "start_date": timestamps[0][:10] if timestamps else "N/A",
            "end_date": timestamps[-1][:10] if timestamps else "N/A",
            "initial_capital": config.global_settings.initial_capital,
            "num_bars": results.get("bar_count", len(equity_values)),
            "currency": "CNY",
            "symbols": symbols_list,
        },
        "returns": {
            "equity_curve": list(zip(timestamps, equity_values)),
            "benchmark_curve": list(zip(timestamps, benchmark_values)),
            "cumulative_return": total_return,
            "annualized_return": perf.get("annualized_return", 0.0),
            "excess_return": excess_return,
            "cagr": perf.get("annualized_return", 0.0),
            "monthly_returns": monthly_returns,
        },
        "risk": {
            "max_drawdown": -abs(perf.get("max_drawdown_pct", 0.0)),
            "max_drawdown_duration": max_dd_duration,
            "max_drawdown_recovery": 0,
            "drawdown_curve": drawdown_curve,
            "sharpe_ratio": perf.get("sharpe_ratio", 0.0),
            "sortino_ratio": perf.get("sortino_ratio", 0.0),
            "calmar_ratio": perf.get("calmar_ratio", 0.0),
            "volatility": perf.get("annual_volatility", 0.0),
            "var_95": _compute_var(equity_values, 0.95),
            "cvar_95": _compute_cvar(equity_values, 0.95),
        },
        "trades": {
            "total_trades": len(closed_trades),
            "win_rate": win_rate,
            "profit_loss_ratio": pl_ratio,
            "avg_holding_days": (
                sum(t.bars_held for t in closed_trades) / len(closed_trades)
                if closed_trades
                else perf.get("avg_bars_held", 0.0)
            ),
            "max_consecutive_wins": _max_consecutive(closed_trades, True),
            "max_consecutive_losses": _max_consecutive(closed_trades, False),
            "trade_list": [_serialize_trade(t) for t in closed_trades],
            "pnl_distribution": pnl_distribution,
        },
        "ai_model": _build_signal_metrics(closed_trades, {**perf, "win_rate": win_rate}),
        "benchmark": _build_benchmark_metrics(
            equity_values,
            benchmark_values,
            excess_return,
        ),
        # Multi-stock: per-symbol stats (auto-detected from config).
        "symbols": sym_stats_list,
        "is_multistock": is_multistock,
    }


def _build_benchmark_curve(
    initial_capital: float,
    price_history: list[tuple[datetime, float]],
    length: int,
) -> list[float]:
    """Build buy-and-hold benchmark equity curve.

    When price_history contains multiple symbols per timestamp (multi-stock),
    deduplicates to one entry per timestamp using the first available price.
    """
    if not price_history:
        return [initial_capital] * max(length, 1)

    # Deduplicate: one price per timestamp (multi-stock may have N entries).
    seen: set[datetime] = set()
    unique_prices: list[tuple[datetime, float]] = []
    for ts, price in price_history:
        if ts not in seen:
            seen.add(ts)
            unique_prices.append((ts, price))

    first_price = unique_prices[0][1]
    if first_price <= 0:
        return [initial_capital] * len(unique_prices)

    return [initial_capital * (price / first_price) for _, price in unique_prices[:length]]


def _compute_drawdown_curve(
    equity_values: list[float],
    timestamps: list[str],
) -> list[list[Any]]:
    """Compute drawdown percentage at each point."""
    if not equity_values:
        return []

    peak = equity_values[0]
    curve: list[list[Any]] = []
    for ts, equity in zip(timestamps, equity_values, strict=False):
        peak = max(peak, equity)
        dd = (equity / peak - 1.0) if peak > 0 else 0.0
        curve.append([ts, dd * 100])
    return curve


def _max_drawdown_stats(equity_values: list[float]) -> tuple[float, int]:
    """Compute max drawdown magnitude and duration in bars."""
    if not equity_values:
        return 0.0, 0

    peak = equity_values[0]
    max_dd = 0.0
    duration = 0
    longest = 0
    in_drawdown = False

    for equity in equity_values:
        if equity > peak:
            peak = equity
            in_drawdown = False
            duration = 0
        elif peak > 0:
            dd = (peak - equity) / peak
            max_dd = max(max_dd, dd)
            if dd > 1e-12:
                in_drawdown = True
                duration += 1
                longest = max(longest, duration)
            else:
                in_drawdown = False
                duration = 0
        _ = in_drawdown

    return max_dd, longest


def _max_drawdown_duration(drawdown_curve: list[list[Any]]) -> int:
    """Count bars in the longest drawdown period from curve percentages."""
    if not drawdown_curve:
        return 0

    current = 0
    longest = 0
    for _, dd in drawdown_curve:
        if dd < -0.01:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def _compute_monthly_returns(
    equity_history: list[tuple[datetime, float]],
) -> list[dict[str, Any]]:
    """Compute monthly return percentages grouped by year."""
    if not equity_history:
        return []

    by_month: dict[tuple[int, int], list[float]] = defaultdict(list)
    for ts, equity in equity_history:
        by_month[(ts.year, ts.month)].append(equity)

    monthly: list[dict[str, Any]] = []
    sorted_keys = sorted(by_month.keys())
    for i, key in enumerate(sorted_keys):
        values = by_month[key]
        start = values[0]
        end = values[-1]
        if i > 0:
            prev_key = sorted_keys[i - 1]
            start = by_month[prev_key][-1]
        ret = (end / start - 1.0) if start > 0 else 0.0
        monthly.append({"year": key[0], "month": key[1], "return": ret})
    return monthly


def _compute_pnl_distribution(trades: list[Trade]) -> list[dict[str, Any]]:
    """Bucket closed trades by return percentage."""
    buckets = [
        (-0.05, -0.04),
        (-0.04, -0.03),
        (-0.03, -0.02),
        (-0.02, -0.01),
        (-0.01, 0.0),
        (0.0, 0.01),
        (0.01, 0.02),
        (0.02, 0.03),
        (0.03, 0.04),
        (0.04, 0.05),
    ]
    counts = dict.fromkeys(buckets, 0)
    for trade in trades:
        pct = trade.pnl_pct
        for low, high in buckets:
            if low <= pct < high or (high == 0.05 and pct >= high):
                counts[(low, high)] += 1
                break

    result: list[dict[str, Any]] = []
    for (low, high), count in counts.items():
        if count == 0:
            continue
        label = f"[{low * 100:.0f}%,{high * 100:.0f}%)"
        result.append(
            {
                "bucket": label,
                "count": count,
                "type": "profit" if low >= 0 else "loss",
            }
        )
    return result


def _serialize_trade(trade: Trade) -> dict[str, Any]:
    """Serialize a trade for the dashboard table."""
    signal_type = trade.direction.value
    if trade.direction.value == "long":
        signal_type = "golden_cross" if trade.is_winning else "long_loss"
    return {
        "entry_time": trade.entry_time.isoformat(),
        "exit_time": trade.exit_time.isoformat() if trade.exit_time else None,
        "direction": trade.direction.value,
        "entry_price": trade.entry_price,
        "exit_price": trade.exit_price,
        "return": trade.pnl_pct,
        "pnl": trade.pnl,
        "bars_held": trade.bars_held,
        "signal_type": signal_type,
    }


def _build_signal_metrics(
    trades: list[Trade],
    perf: dict[str, Any],
) -> dict[str, Any]:
    """Build signal evaluation metrics from trade outcomes."""
    if not trades:
        return {
            "precision": 0.0,
            "recall": 0.0,
            "f1_score": 0.0,
            "directional_accuracy": 0.0,
            "signal_snr": 0.0,
            "confusion_matrix": {"tp": 0, "fp": 0, "fn": 0, "tn": 0},
            "signal_strength_vs_return": [],
        }

    tp = sum(1 for t in trades if t.is_winning and t.direction.value == "long")
    fp = sum(1 for t in trades if not t.is_winning and t.direction.value == "long")
    fn = sum(1 for t in trades if t.is_winning and t.direction.value == "short")
    tn = sum(1 for t in trades if not t.is_winning and t.direction.value == "short")

    precision = tp / (tp + fp) if (tp + fp) > 0 else perf.get("win_rate", 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else perf.get("win_rate", 0.0)
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    returns = [t.pnl_pct for t in trades]
    mean_ret = sum(returns) / len(returns)
    std_ret = sqrt(sum((r - mean_ret) ** 2 for r in returns) / len(returns))
    snr = mean_ret / std_ret if std_ret > 0 else 0.0

    return {
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "directional_accuracy": perf.get("win_rate", 0.0),
        "signal_snr": snr,
        "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "signal_strength_vs_return": [
            {"strength": min(1.0, abs(t.pnl_pct) * 10), "return": t.pnl_pct} for t in trades[:50]
        ],
    }


def _build_benchmark_metrics(
    equity_values: list[float],
    benchmark_values: list[float],
    excess_return: float,
) -> dict[str, Any]:
    """Compute benchmark comparison metrics."""
    if len(equity_values) < 2 or len(benchmark_values) < 2:
        return {
            "alpha": 0.0,
            "beta": 1.0,
            "information_ratio": 0.0,
            "tracking_error": 0.0,
            "r_squared": 0.0,
            "scatter_data": [],
        }

    strat_returns = _period_returns(equity_values)
    bench_returns = _period_returns(benchmark_values)
    n = min(len(strat_returns), len(bench_returns))
    strat_returns = strat_returns[:n]
    bench_returns = bench_returns[:n]

    if n < 2:
        return {
            "alpha": 0.0,
            "beta": 1.0,
            "information_ratio": 0.0,
            "tracking_error": 0.0,
            "r_squared": 0.0,
            "scatter_data": [],
        }

    mean_s = sum(strat_returns) / n
    mean_b = sum(bench_returns) / n
    cov = (
        sum((s - mean_s) * (b - mean_b) for s, b in zip(strat_returns, bench_returns, strict=False))
        / n
    )
    var_b = sum((b - mean_b) ** 2 for b in bench_returns) / n
    beta = cov / var_b if var_b > 0 else 1.0
    alpha = (mean_s - beta * mean_b) * 252

    active = [s - b for s, b in zip(strat_returns, bench_returns, strict=False)]
    te = sqrt(sum(a**2 for a in active) / n) * sqrt(252)
    ir = alpha / te if te > 0 else 0.0

    ss_res = sum(
        (s - (alpha / 252 + beta * b)) ** 2
        for s, b in zip(strat_returns, bench_returns, strict=False)
    )
    ss_tot = sum((s - mean_s) ** 2 for s in strat_returns)
    r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0

    scatter = [[bench_returns[i], strat_returns[i]] for i in range(min(n, 100))]

    return {
        "alpha": alpha,
        "beta": beta,
        "information_ratio": ir,
        "tracking_error": te,
        "r_squared": r_squared,
        "excess_return": excess_return,
        "scatter_data": scatter,
    }


def _period_returns(values: list[float]) -> list[float]:
    """Compute period-over-period returns."""
    returns: list[float] = []
    for i in range(1, len(values)):
        prev = values[i - 1]
        curr = values[i]
        returns.append((curr - prev) / prev if prev > 0 else 0.0)
    return returns


def _benchmark_total_return(benchmark_values: list[float]) -> float:
    """Calculate benchmark total return."""
    if len(benchmark_values) < 2 or benchmark_values[0] <= 0:
        return 0.0
    return benchmark_values[-1] / benchmark_values[0] - 1.0


def _compute_var(equity_values: list[float], confidence: float) -> float:
    """Compute Value at Risk from equity returns."""
    returns = _period_returns(equity_values)
    if not returns:
        return 0.0
    sorted_returns = sorted(returns)
    idx = int((1 - confidence) * len(sorted_returns))
    return sorted_returns[max(0, idx)]


def _compute_cvar(equity_values: list[float], confidence: float) -> float:
    """Compute Conditional VaR from equity returns."""
    returns = _period_returns(equity_values)
    if not returns:
        return 0.0
    var = _compute_var(equity_values, confidence)
    tail = [r for r in returns if r <= var]
    return sum(tail) / len(tail) if tail else var


def _max_consecutive(trades: list[Trade], winning: bool) -> int:
    """Count max consecutive wins or losses."""
    longest = 0
    current = 0
    for trade in trades:
        if trade.is_winning == winning:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


__all__ = ["build_report_data"]
