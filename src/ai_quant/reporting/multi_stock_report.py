# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Multi-stock visualization report generator.

Extends build_report_data() with per-symbol breakdown, then renders
via the same dashboard.html + dashboard.js as the single-stock report.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_quant.config import BacktestConfig
from ai_quant.reporting.report_builder import build_report_data


def _json_fallback(obj: Any) -> Any:
    import math

    if isinstance(obj, float) and (math.isinf(obj) or math.isnan(obj)):
        return None
    if hasattr(obj, "__dict__"):
        return str(obj)
    return None


def generate_multi_stock_report(
    config: BacktestConfig,
    portfolio: Any,
    results: dict[str, Any],
    output_path: str | Path,
    equity_history: list[tuple],
) -> dict[str, Any]:
    """Generate multi-stock backtest visualization report.

    Builds on build_report_data() and enriches it with per-symbol stats,
    then renders via the unified dashboard template.
    """
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Base report with all single-stock data.
    report = build_report_data(config, portfolio, results)

    # Annotate as multi-stock.
    symbols = [s.strip() for s in config.data_source.params.get("symbols", [])]
    report["is_multistock"] = len(symbols) > 1
    report["meta"]["symbols"] = symbols
    report["meta"]["n_symbols"] = len(symbols)

    # Per-symbol trade stats.
    all_trades = portfolio.get_trades()
    seen_trade_keys: set[tuple[str, Any]] = set()
    sym_trades: dict[str, list] = {s: [] for s in symbols}
    for t in all_trades:
        if t.is_closed:
            key = (t.symbol, t.entry_time)
            if key not in seen_trade_keys:
                seen_trade_keys.add(key)
                sym_trades[t.symbol].append(t)

    sym_stats: dict[str, dict[str, Any]] = {}
    for sym in symbols:
        trades = sym_trades[sym]
        if trades:
            wins = [t for t in trades if t.pnl > 0]
            losses = [t for t in trades if t.pnl < 0]
            total_pnl = sum(t.pnl for t in trades)
            avg_win = sum(t.pnl for t in wins) / len(wins) if wins else 0
            avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0
            pf_num = sum(t.pnl for t in wins)
            pf_den = abs(sum(t.pnl for t in losses))
            sym_stats[sym] = {
                "n_trades": len(trades),
                "wins": len(wins),
                "losses": len(losses),
                "win_rate": len(wins) / len(trades) if trades else 0,
                "total_pnl": total_pnl,
                "avg_win": avg_win,
                "avg_loss": avg_loss,
                "profit_factor": pf_num / pf_den if pf_den > 0 else 0,
            }
        else:
            sym_stats[sym] = {
                "n_trades": 0,
                "wins": 0,
                "losses": 0,
                "win_rate": 0,
                "total_pnl": 0,
                "avg_win": 0,
                "avg_loss": 0,
                "profit_factor": 0,
            }

    report["symbols"] = [
        {
            "symbol": sym,
            "stats": sym_stats.get(
                sym,
                {
                    "n_trades": 0,
                    "wins": 0,
                    "losses": 0,
                    "win_rate": 0,
                    "total_pnl": 0,
                    "avg_win": 0,
                    "avg_loss": 0,
                    "profit_factor": 0,
                },
            ),
        }
        for sym in symbols
    ]

    json_str = json.dumps(report, ensure_ascii=False, default=_json_fallback)

    # Re-use the standard HTML generator to render via dashboard template.
    from ai_quant.reporting.html_generator import _render_dashboard

    html = _render_dashboard(report)
    path.write_text(html, encoding="utf-8")

    json_path = path.with_suffix(".json")
    json_path.write_text(json_str, encoding="utf-8")

    return report


__all__ = ["generate_multi_stock_report"]
