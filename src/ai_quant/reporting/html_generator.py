# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Generate HTML dashboard reports from backtest data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_quant.config import BacktestConfig
from ai_quant.portfolio.manager import Portfolio
from ai_quant.reporting.report_builder import build_report_data


_STATIC_DIR = Path(__file__).parent / "static"


def generate_html_report(
    config: BacktestConfig,
    portfolio: Portfolio,
    results: dict[str, Any],
    output_path: str | Path,
    *,
    embed_data: bool = True,
) -> dict[str, Any]:
    """Generate HTML dashboard and optional JSON sidecar.

    Args:
        config: Backtest configuration
        portfolio: Portfolio instance
        results: Engine results dictionary
        output_path: Path for HTML output
        embed_data: Whether to embed JSON in HTML (always True for standalone)

    Returns:
        Report data dictionary
    """
    report_data = build_report_data(config, portfolio, results)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    html = _render_dashboard(report_data)
    path.write_text(html, encoding="utf-8")

    _ = embed_data
    return report_data


def _render_dashboard(report_data: dict[str, Any]) -> str:
    """Render self-contained HTML dashboard."""
    template = (_STATIC_DIR / "dashboard.html").read_text(encoding="utf-8")
    css = (_STATIC_DIR / "dashboard.css").read_text(encoding="utf-8")
    js = (_STATIC_DIR / "dashboard.js").read_text(encoding="utf-8")
    json_str = json.dumps(report_data, ensure_ascii=False, default=str)

    html = template.replace("/* __CSS__ */", css)
    html = html.replace("/* __JS__ */", js)
    return html.replace("__REPORT_DATA__", json_str)


__all__ = ["generate_html_report"]
