# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Integration tests for backtest engine."""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ai_quant.config import BacktestConfig
from ai_quant.config.settings import (
    AnalyzerConfig,
    DataSourceConfig,
    ExecutorConfig,
    GlobalConfig,
    OutputConfig,
    RiskManagerConfig,
    StrategyConfig,
)
from ai_quant.engine import BacktestEngine


def _create_test_csv(path: str, num_bars: int, seed: int = 42) -> str:
    """Create a test CSV file with synthetic OHLCV data."""
    np.random.seed(seed)
    start_price = 100.0
    dates = pd.date_range("2024-01-01", periods=num_bars, freq="D")

    drift = 0.0005
    volatility = 0.02
    returns = np.random.normal(drift, volatility, num_bars)
    close_prices = start_price * np.exp(np.cumsum(returns))

    open_prices = close_prices * (1 + np.random.uniform(-0.005, 0.005, num_bars))
    close_prices = close_prices * (1 + np.random.uniform(-0.003, 0.003, num_bars))
    high_prices = np.maximum(open_prices, close_prices) * (
        1 + np.random.uniform(0.001, 0.01, num_bars)
    )
    low_prices = np.minimum(open_prices, close_prices) * (
        1 - np.random.uniform(0.001, 0.01, num_bars)
    )

    df = pd.DataFrame(
        {
            "date": dates,
            "open": open_prices,
            "high": high_prices,
            "low": low_prices,
            "close": close_prices,
            "volume": np.random.randint(1000000, 10000000, num_bars),
        }
    )

    df.to_csv(path, index=False)
    return path


@pytest.fixture
def test_csv_path() -> str:
    """Create a temporary test CSV file."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        path = f.name
    _create_test_csv(path, num_bars=50, seed=42)
    yield path
    Path(path).unlink(missing_ok=True)


@pytest.fixture
def test_config(test_csv_path: str) -> BacktestConfig:
    """Create test configuration with CSV data source."""
    return BacktestConfig(
        global_settings=GlobalConfig(
            initial_capital=100_000.0,
            commission_rate=0.0003,
            slippage=0.0001,
            log_level="ERROR",
        ),
        data_source=DataSourceConfig(
            name="csv",
            params={"file_path": test_csv_path},
        ),
        strategies=[
            StrategyConfig(
                name="ma_cross",
                params={"fast_period": 5, "slow_period": 10},
            ),
        ],
        risk_manager=RiskManagerConfig(
            name="simple",
            params={
                "risk_per_trade": 0.02,
                "stop_loss_pct": 0.05,
                "take_profit_pct": 0.15,
                "max_positions": 5,
            },
        ),
        executor=ExecutorConfig(
            name="backtest",
            params={"commission_rate": 0.0003, "slippage": 0.0001},
        ),
        analyzers=[
            AnalyzerConfig(
                name="performance",
                params={"risk_free_rate": 0.03},
            ),
        ],
        output=OutputConfig(console=False),
    )


class TestBacktestEngine:
    """Tests for BacktestEngine."""

    def test_engine_setup(self, test_config: BacktestConfig) -> None:
        """Engine can be set up."""
        engine = BacktestEngine(test_config)
        engine.setup()

        assert engine.data_source is not None
        assert len(engine.strategies) == 1
        assert engine.risk_manager is not None
        assert engine.executor is not None
        assert len(engine.analyzers) == 1

    def test_engine_run(self, test_config: BacktestConfig) -> None:
        """Engine can run a backtest."""
        engine = BacktestEngine(test_config)
        engine.setup()
        results = engine.run()

        assert "bar_count" in results
        assert results["bar_count"] == 50
        assert "final_equity" in results
        assert "portfolio_summary" in results

    def test_engine_results_structure(self, test_config: BacktestConfig) -> None:
        """Results have correct structure."""
        engine = BacktestEngine(test_config)
        engine.setup()
        results = engine.run()

        portfolio = results["portfolio_summary"]
        assert "initial_capital" in portfolio
        assert "final_equity" in portfolio
        assert "total_return_pct" in portfolio
        assert "total_trades" in portfolio

        perf = results.get("performance", {})
        if perf:
            assert "total_return" in perf
            assert "max_drawdown" in perf
            assert "sharpe_ratio" in perf


class TestIntegration:
    """Integration tests with real data flow."""

    @pytest.fixture
    def high_volatility_csv_path(self) -> str:
        """Create high volatility test CSV file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        _create_test_csv(path, num_bars=100, seed=123)
        yield path
        Path(path).unlink(missing_ok=True)

    @pytest.fixture
    def high_volatility_config(self, high_volatility_csv_path: str) -> BacktestConfig:
        """Create high volatility config for stress testing."""
        return BacktestConfig(
            global_settings=GlobalConfig(
                initial_capital=1_000_000.0,
                log_level="ERROR",
            ),
            data_source=DataSourceConfig(
                name="csv",
                params={"file_path": high_volatility_csv_path},
            ),
            strategies=[
                StrategyConfig(
                    name="ma_cross",
                    params={"fast_period": 5, "slow_period": 20},
                ),
            ],
            risk_manager=RiskManagerConfig(
                name="simple",
                params={
                    "risk_per_trade": 0.01,
                    "stop_loss_pct": 0.02,
                    "take_profit_pct": 0.05,
                    "max_positions": 3,
                },
            ),
            executor=ExecutorConfig(
                name="backtest",
                params={},
            ),
            analyzers=[
                AnalyzerConfig(
                    name="performance",
                    params={},
                ),
            ],
            output=OutputConfig(console=False),
        )

    def test_high_volatility_backtest(
        self,
        high_volatility_config: BacktestConfig,
    ) -> None:
        """Engine handles high volatility without crashes."""
        engine = BacktestEngine(high_volatility_config)
        engine.setup()
        results = engine.run()

        assert results["bar_count"] == 100
        assert results["final_equity"] >= 0

    @pytest.fixture
    def small_csv_path(self) -> str:
        """Create a small test CSV file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            path = f.name
        _create_test_csv(path, num_bars=10, seed=999)
        yield path
        Path(path).unlink(missing_ok=True)

    def test_empty_strategies_config(self, small_csv_path: str) -> None:
        """Engine handles empty strategies list."""
        config = BacktestConfig(
            global_settings=GlobalConfig(initial_capital=100_000.0),
            data_source=DataSourceConfig(
                name="csv",
                params={"file_path": small_csv_path},
            ),
            strategies=[],
            risk_manager=RiskManagerConfig(name="simple", params={}),
            executor=ExecutorConfig(name="backtest", params={}),
            analyzers=[],
            output=OutputConfig(console=False),
        )

        engine = BacktestEngine(config)
        engine.setup()
        results = engine.run()

        assert results["bar_count"] == 10
        assert results["final_equity"] == 100_000.0
