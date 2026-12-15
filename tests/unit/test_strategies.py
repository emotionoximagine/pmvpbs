# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Unit tests for strategies."""

from __future__ import annotations

from datetime import datetime

import pytest

from ai_quant.core.events import EventBus, EventType
from ai_quant.core.models import Bar, Direction, Signal
from ai_quant.strategy.bollinger import BollingerStrategy
from ai_quant.strategy.ma_cross import MACrossStrategy
from ai_quant.strategy.rsi import RSIStrategy


class TestMACrossStrategy:
    """Tests for Moving Average Crossover strategy."""

    @pytest.fixture
    def event_bus(self) -> EventBus:
        """Create test event bus."""
        return EventBus()

    def _create_bar(self, close: float, timestamp: datetime | None = None) -> Bar:
        """Helper to create a bar."""
        if timestamp is None:
            timestamp = datetime.now()
        return Bar(
            timestamp=timestamp,
            symbol="TEST",
            open=close - 1.0,
            high=close + 1.0,
            low=close - 2.0,
            close=close,
            volume=1_000_000.0,
        )

    def test_ma_cross_initialization(self) -> None:
        """Strategy initializes with correct parameters."""
        strategy = MACrossStrategy(
            "ma_test",
            {"fast_period": 5, "slow_period": 20},
        )

        assert strategy.fast_period == 5
        assert strategy.slow_period == 20

    def test_ma_cross_invalid_periods(self) -> None:
        """Strategy raises error if fast >= slow."""
        strategy = MACrossStrategy("ma_test", {"fast_period": 20, "slow_period": 5})
        with pytest.raises(ValueError, match="must be less than"):
            strategy.on_init()

    def test_ma_cross_no_signal_before_warmup(
        self,
        event_bus: EventBus,
    ) -> None:
        """No signals before enough bars for slow MA."""
        strategy = MACrossStrategy(
            "ma_test",
            {"fast_period": 5, "slow_period": 20},
        )
        strategy.set_event_bus(event_bus)
        strategy.set_strategy_name("ma_test")
        strategy.on_init()

        signals: list[Signal] = []

        def capture(event):
            if hasattr(event.data, "signal"):
                signals.append(event.data.signal)

        event_bus.subscribe(EventType.SIGNAL, capture)

        for i in range(10):
            bar = self._create_bar(100.0 + i)
            strategy.on_bar(bar)

        assert len(signals) == 0

    def test_ma_cross_golden_cross_generates_long_signal(
        self,
        event_bus: EventBus,
    ) -> None:
        """Golden cross generates LONG signal."""
        strategy = MACrossStrategy(
            "ma_test",
            {"fast_period": 3, "slow_period": 5},
        )
        strategy.set_event_bus(event_bus)
        strategy.set_strategy_name("ma_test")
        strategy.on_init()

        signals: list[Signal] = []

        def capture(event):
            if hasattr(event.data, "signal"):
                signals.append(event.data.signal)

        event_bus.subscribe(EventType.SIGNAL, capture)

        for i in range(25):
            bar = self._create_bar(100.0)
            strategy.on_bar(bar)

        bar = self._create_bar(120.0)
        strategy.on_bar(bar)

        assert len(signals) == 1
        assert signals[0].direction == Direction.LONG


class TestRSIStrategy:
    """Tests for RSI strategy."""

    def _create_bar(self, close: float) -> Bar:
        """Helper to create a bar."""
        return Bar(
            timestamp=datetime.now(),
            symbol="TEST",
            open=close - 0.5,
            high=close + 1.0,
            low=close - 2.0,
            close=close,
            volume=1_000_000.0,
        )

    def test_rsi_initialization(self) -> None:
        """Strategy initializes with correct parameters."""
        strategy = RSIStrategy(
            "rsi_test",
            {"period": 14, "oversold": 30, "overbought": 70},
        )

        assert strategy.period == 14
        assert strategy.oversold == 30
        assert strategy.overbought == 70


class TestBollingerStrategy:
    """Tests for Bollinger Bands strategy."""

    def _create_bar(self, close: float) -> Bar:
        """Helper to create a bar."""
        return Bar(
            timestamp=datetime.now(),
            symbol="TEST",
            open=close - 0.5,
            high=close + 1.0,
            low=close - 2.0,
            close=close,
            volume=1_000_000.0,
        )

    def test_bollinger_initialization(self) -> None:
        """Strategy initializes with correct parameters."""
        strategy = BollingerStrategy(
            "bb_test",
            {"period": 20, "std_mult": 2.0},
        )

        assert strategy.period == 20
        assert strategy.std_mult == 2.0

    def test_bollinger_indicators(self) -> None:
        """Bollinger bands calculated correctly."""
        strategy = BollingerStrategy("bb_test", {"period": 5, "std_mult": 2.0})

        for i in range(10):
            bar = self._create_bar(100.0 + i)
            strategy.on_bar(bar)

        indicators = strategy.get_indicators()
        assert indicators["middle_band"] is not None
        assert indicators["upper_band"] is not None
        assert indicators["lower_band"] is not None
        assert indicators["upper_band"] > indicators["middle_band"]
        assert indicators["lower_band"] < indicators["middle_band"]
