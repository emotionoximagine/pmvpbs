# free signals: https://194-242-56-10.sslip.io/m/gh
"""Reporting module for backtest visualization."""

from ai_quant.reporting.html_generator import generate_html_report
from ai_quant.reporting.report_builder import build_report_data
from ai_quant.reporting.risk_html_generator import generate_risk_report
from ai_quant.reporting.risk_report_builder import build_risk_report_data


__all__ = [
    "build_report_data",
    "build_risk_report_data",
    "generate_html_report",
    "generate_risk_report",
]
