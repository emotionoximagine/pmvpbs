# free signals: https://194-242-56-10.sslip.io/m/gh
"""Unit tests for core models."""

from __future__ import annotations

from datetime import datetime

import pytest

from ai_quant.core.models import (
    Bar,
    Direction,
    Fill,
    Order,
    OrderType,
    Position,
    Signal,
    Trade,
)


class TestBar:
    """Tests for Bar model."""

    def test_bar_creation(self) -> None:
        """Bar can be created with valid data."""
        bar = Bar(
            timestamp=datetime.now(),
            symbol="AAPL",
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
            volume=1_000_000.0,
        )

        assert bar.symbol == "AAPL"
        assert bar.open == 100.0
        assert bar.high == 105.0
        assert bar.low == 99.0
        assert bar.close == 102.0
        assert bar.volume == 1_000_000.0

    def test_bar_typical_price(self, sample_bar: Bar) -> None:
        """Typical price is average of HLC."""
        expected = (sample_bar.high + sample_bar.low + sample_bar.close) / 3
        assert sample_bar.typical_price == pytest.approx(expected)

    def test_bar_range(self, sample_bar: Bar) -> None:
        """Range is high minus low."""
        assert sample_bar.range == sample_bar.high - sample_bar.low

    def test_bar_invalid_high(self) -> None:
        """Bar with high < max(open, close) raises error."""
        with pytest.raises(ValueError, match="high"):
            Bar(
                timestamp=datetime.now(),
                symbol="AAPL",
                open=100.0,
                high=95.0,
                low=99.0,
                close=102.0,
            )

    def test_bar_invalid_low(self) -> None:
        """Bar with low > min(open, close) raises error."""
        with pytest.raises(ValueError, match="low"):
            Bar(
                timestamp=datetime.now(),
                symbol="AAPL",
                open=100.0,
                high=105.0,
                low=103.0,
                close=102.0,
            )

    def test_bar_negative_price(self) -> None:
        """Bar with negative price raises error."""
        with pytest.raises(ValueError, match="positive"):
            Bar(
                timestamp=datetime.now(),
                symbol="AAPL",
                open=100.0,
                high=105.0,
                low=99.0,
                close=-102.0,
            )


class TestDirection:
    """Tests for Direction enum."""

    def test_direction_values(self) -> None:
        """Direction has correct values."""
        assert Direction.LONG.value == "long"
        assert Direction.SHORT.value == "short"
        assert Direction.CLOSE.value == "close"

    def test_direction_checks(self) -> None:
        """Direction has correct is_* methods."""
        assert Direction.LONG.is_long()
        assert not Direction.LONG.is_short()
        assert not Direction.LONG.is_close()
        assert Direction.LONG.is_opening()

        assert Direction.SHORT.is_short()
        assert not Direction.SHORT.is_long()
        assert not Direction.SHORT.is_opening()

        assert Direction.CLOSE.is_close()
        assert not Direction.CLOSE.is_opening()


class TestSignal:
    """Tests for Signal model."""

    def test_signal_creation(self) -> None:
        """Signal can be created with valid data."""
        signal = Signal(
            timestamp=datetime.now(),
            symbol="AAPL",
            direction=Direction.LONG,
            strength=0.8,
            metadata={"rsi": 25},
        )

        assert signal.direction == Direction.LONG
        assert signal.strength == 0.8
        assert signal.metadata["rsi"] == 25

    def test_signal_invalid_strength(self) -> None:
        """Signal with invalid strength raises error."""
        with pytest.raises(ValueError, match="strength"):
            Signal(
                timestamp=datetime.now(),
                symbol="AAPL",
                direction=Direction.LONG,
                strength=1.5,
            )


class TestOrder:
    """Tests for Order model."""

    def test_order_creation(self) -> None:
        """Order can be created with valid data."""
        order = Order(
            timestamp=datetime.now(),
            symbol="AAPL",
            direction=Direction.LONG,
            quantity=100.0,
            order_type=OrderType.MARKET,
        )

        assert order.quantity == 100.0
        assert order.is_market
        assert not order.is_limit

    def test_order_limit_requires_price(self) -> None:
        """Limit order without price raises error."""
        with pytest.raises(ValueError, match="limit_price"):
            Order(
                timestamp=datetime.now(),
                symbol="AAPL",
                direction=Direction.LONG,
                quantity=100.0,
                order_type=OrderType.LIMIT,
            )

    def test_order_invalid_quantity(self) -> None:
        """Order with zero or negative quantity raises error."""
        with pytest.raises(ValueError, match="positive"):
            Order(
                timestamp=datetime.now(),
                symbol="AAPL",
                direction=Direction.LONG,
                quantity=0.0,
            )


class TestFill:
    """Tests for Fill model."""

    def test_fill_creation(self) -> None:
        """Fill can be created with valid data."""
        fill = Fill(
            timestamp=datetime.now(),
            symbol="AAPL",
            direction=Direction.LONG,
            quantity=100.0,
            price=102.0,
            commission=3.0,
        )

        assert fill.notional_value == 100.0 * 102.0
        assert fill.total_cost == fill.notional_value + fill.commission

    def test_fill_invalid_price(self) -> None:
        """Fill with negative price raises error."""
        with pytest.raises(ValueError, match="positive"):
            Fill(
                timestamp=datetime.now(),
                symbol="AAPL",
                direction=Direction.LONG,
                quantity=100.0,
                price=-10.0,
            )


class TestPosition:
    """Tests for Position model."""

    def test_position_creation(self) -> None:
        """Position can be created."""
        position = Position(symbol="AAPL", quantity=100.0, avg_price=100.0)

        assert position.symbol == "AAPL"
        assert position.quantity == 100.0
        assert position.is_long
        assert not position.is_short
        assert not position.is_flat

    def test_position_flat(self) -> None:
        """Zero quantity means flat position."""
        position = Position(symbol="AAPL", quantity=0.0)

        assert position.is_flat
        assert not position.is_long
        assert not position.is_short

    def test_position_short(self) -> None:
        """Negative quantity means short position."""
        position = Position(symbol="AAPL", quantity=-100.0, avg_price=100.0)

        assert position.is_short
        assert not position.is_long

    def test_position_market_value(self) -> None:
        """Market value is quantity times price."""
        position = Position(symbol="AAPL", quantity=100.0, avg_price=100.0)

        assert position.market_value(110.0) == 11_000.0

    def test_position_unrealized_pnl(self) -> None:
        """Unrealized PnL calculated correctly."""
        position = Position(symbol="AAPL", quantity=100.0, avg_price=100.0)

        assert position.unrealized_pnl(110.0) == 1_000.0
        assert position.unrealized_pnl(90.0) == -1_000.0


class TestTrade:
    """Tests for Trade model."""

    def test_trade_creation(self) -> None:
        """Trade can be created."""
        trade = Trade(
            symbol="AAPL",
            entry_time=datetime(2024, 1, 1),
            entry_price=100.0,
            quantity=100.0,
        )

        assert not trade.is_closed
        assert not trade.is_winning

    def test_trade_close(self) -> None:
        """Trade can be closed and PnL calculated."""
        trade = Trade(
            symbol="AAPL",
            entry_time=datetime(2024, 1, 1),
            entry_price=100.0,
            quantity=100.0,
        )

        trade.close_trade(
            exit_time=datetime(2024, 1, 5),
            exit_price=110.0,
            commission=3.0,
        )

        assert trade.is_closed
        assert trade.is_winning
        assert trade.exit_price == 110.0
        assert trade.exit_time == datetime(2024, 1, 5)
        assert trade.pnl > 0
