# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Tests for reporting module."""

from __future__ import annotations

from datetime import datetime

from ai_quant.config.settings import (
    BacktestConfig,
    DataSourceConfig,
    ExecutorConfig,
    GlobalConfig,
    OutputConfig,
    RiskManagerConfig,
)
from ai_quant.core.models import Bar, Direction, Trade
from ai_quant.portfolio.manager import Portfolio
from ai_quant.reporting.html_generator import generate_html_report
from ai_quant.reporting.report_builder import build_report_data


def test_build_report_data_structure() -> None:
    """Report builder produces all required schema sections."""
    config = BacktestConfig(
        global_settings=GlobalConfig(initial_capital=100_000.0),
        data_source=DataSourceConfig(name="csv", params={}),
        risk_manager=RiskManagerConfig(name="simple", params={}),
        executor=ExecutorConfig(name="backtest", params={}),
        strategies=[],
        output=OutputConfig(console=False),
    )
    portfolio = Portfolio(100_000.0)
    portfolio.on_bar(
        Bar(
            timestamp=datetime(2024, 1, 1),
            symbol="TEST",
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0,
        )
    )

    results = {
        "bar_count": 1,
        "final_equity": 100_000.0,
        "portfolio_summary": portfolio.get_summary(),
        "performance": {
            "total_return": 0.0,
            "annualized_return": 0.0,
            "max_drawdown": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "calmar_ratio": 0.0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "annual_volatility": 0.0,
            "avg_bars_held": 0.0,
        },
    }

    report = build_report_data(config, portfolio, results)

    assert "meta" in report
    assert "returns" in report
    assert "risk" in report
    assert "trades" in report
    assert "ai_model" in report
    assert "benchmark" in report
    assert report["meta"]["initial_capital"] == 100_000.0


def test_generate_html_report(tmp_path) -> None:
    """HTML generator writes report files."""
    config = BacktestConfig(
        global_settings=GlobalConfig(initial_capital=100_000.0),
        data_source=DataSourceConfig(name="csv", params={}),
        risk_manager=RiskManagerConfig(name="simple", params={}),
        executor=ExecutorConfig(name="backtest", params={}),
        strategies=[],
        output=OutputConfig(console=False),
    )
    portfolio = Portfolio(100_000.0)

    trade = Trade(
        symbol="TEST",
        entry_time=datetime(2024, 1, 1),
        entry_price=100.0,
        quantity=100.0,
        direction=Direction.LONG,
    )
    trade.close_trade(datetime(2024, 1, 5), 105.0, 3.0)
    portfolio._trades.append(trade)

    results = {
        "bar_count": 5,
        "final_equity": 100_500.0,
        "portfolio_summary": portfolio.get_summary(),
        "performance": {
            "total_return": 0.005,
            "annualized_return": 0.05,
            "max_drawdown": 0.01,
            "sharpe_ratio": 1.2,
            "sortino_ratio": 1.5,
            "calmar_ratio": 2.0,
            "win_rate": 1.0,
            "profit_factor": 2.0,
            "annual_volatility": 0.1,
            "avg_bars_held": 4.0,
        },
    }

    html_path = tmp_path / "report.html"
    generate_html_report(config, portfolio, results, html_path)

    assert html_path.exists()
    content = html_path.read_text(encoding="utf-8")
    assert "量化回测 Dashboard" in content
    assert "REPORT_DATA" in content
    assert (tmp_path / "report.json").exists()
