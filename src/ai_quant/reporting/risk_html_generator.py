# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Generate standalone HTML risk report from backtest results."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING:
    from ai_quant.config import BacktestConfig
    from ai_quant.portfolio.manager import Portfolio

_STATIC_DIR = Path(__file__).parent / "static"


def generate_risk_report(
    config: BacktestConfig,
    portfolio: Portfolio,
    results: dict[str, Any],
    output_path: str | Path,
    *,
    embed_data: bool = True,
    risk_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate standalone HTML risk report.

    Args:
        config: Backtest configuration
        portfolio: Portfolio with history and trades
        results: Engine results dictionary
        output_path: Output HTML file path
        embed_data: Whether to embed JSON data in HTML (True = single file)
        risk_events: Optional list of risk events for the alerting section

    Returns:
        Structured risk report data (same as build_risk_report_data)
    """
    from ai_quant.reporting.risk_report_builder import build_risk_report_data

    report_data = build_risk_report_data(
        config=config,
        portfolio=portfolio,
        results=results,
        risk_events=risk_events or [],
    )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    html = _render_risk_dashboard(report_data)
    path.write_text(html, encoding="utf-8")

    json_path = path.with_suffix(".json")
    json_path.write_text(_json_dumps(report_data), encoding="utf-8")

    return report_data


def _render_risk_dashboard(report_data: dict[str, Any]) -> str:
    """Render self-contained risk HTML dashboard."""
    template = (_STATIC_DIR / "risk_report.html").read_text(encoding="utf-8")
    css = (_STATIC_DIR / "risk_report.css").read_text(encoding="utf-8")
    js = (_STATIC_DIR / "risk_report.js").read_text(encoding="utf-8")
    json_str = _json_dumps(report_data)

    html = template.replace("/* __CSS__ */", css)
    html = html.replace("/* __JS__ */", js)
    return html.replace("/* __REPORT_DATA__ */", json_str)


def _json_dumps(data: dict[str, Any]) -> str:
    """Serialize report data to JSON string (handles infinity/NaN)."""
    import json

    return json.dumps(data, ensure_ascii=False, default=_json_fallback)


def _json_fallback(obj: Any) -> Any:
    """Handle non-serializable objects in JSON."""
    import math

    if isinstance(obj, float) and (math.isinf(obj) or math.isnan(obj)):
        return None
    if hasattr(obj, "__dict__"):
        return str(obj)
    return None


__all__ = ["generate_risk_report"]
