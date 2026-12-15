"""Unit tests for portfolio."""

from __future__ import annotations

from datetime import datetime

import pytest

from ai_quant.core.models import Bar, Direction, Fill
from ai_quant.portfolio.manager import Portfolio


class TestPortfolio:
    """Tests for Portfolio manager."""

    def test_portfolio_initialization(self) -> None:
        """Portfolio initializes with correct capital."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        assert portfolio.initial_capital == 1_000_000.0
        assert portfolio.current_capital == 1_000_000.0
        assert portfolio.get_equity() == 1_000_000.0

    def test_portfolio_on_bar_updates_price(self) -> None:
        """on_bar updates current price."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        bar = Bar(
            timestamp=datetime.now(),
            symbol="TEST",
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
            volume=1_000_000.0,
        )

        portfolio.on_bar(bar)

        position = portfolio.get_position("TEST")
        assert position.symbol == "TEST"

    def test_portfolio_long_fill(self) -> None:
        """Portfolio correctly processes long fill."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        fill = Fill(
            timestamp=datetime.now(),
            symbol="TEST",
            direction=Direction.LONG,
            quantity=100.0,
            price=100.0,
            commission=3.0,
        )

        portfolio.on_fill(fill)

        assert portfolio.current_capital == pytest.approx(1_000_000.0 - 10_003.0)
        assert portfolio.get_position("TEST").quantity == 100.0
        assert portfolio.get_position("TEST").avg_price == 100.0

    def test_portfolio_short_fill(self) -> None:
        """Portfolio correctly processes short fill."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        fill = Fill(
            timestamp=datetime.now(),
            symbol="TEST",
            direction=Direction.SHORT,
            quantity=100.0,
            price=100.0,
            commission=3.0,
        )

        portfolio.on_fill(fill)

        assert portfolio.current_capital == pytest.approx(1_000_000.0 + 9_997.0)
        assert portfolio.get_position("TEST").quantity == -100.0

    def test_portfolio_buy_to_close(self) -> None:
        """Portfolio correctly closes long position."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        buy_fill = Fill(
            timestamp=datetime(2024, 1, 1),
            symbol="TEST",
            direction=Direction.LONG,
            quantity=100.0,
            price=100.0,
            commission=3.0,
        )
        portfolio.on_fill(buy_fill)

        sell_fill = Fill(
            timestamp=datetime(2024, 1, 2),
            symbol="TEST",
            direction=Direction.SHORT,
            quantity=100.0,
            price=110.0,
            commission=3.0,
        )
        portfolio.on_fill(sell_fill)

        assert portfolio.get_position("TEST").is_flat
        assert portfolio.current_capital == pytest.approx(1_000_000.0 - 10_003.0 + 10_997.0)

    def test_portfolio_equity_curve(self) -> None:
        """Portfolio tracks equity curve."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        for i in range(5):
            bar = Bar(
                timestamp=datetime(2024, 1, i + 1),
                symbol="TEST",
                open=100.0 + i,
                high=105.0 + i,
                low=99.0 + i,
                close=102.0 + i,
                volume=1_000_000.0,
            )
            portfolio.on_bar(bar)

        assert len(portfolio.get_equity_curve()) == 5

    def test_portfolio_get_summary(self) -> None:
        """Portfolio summary is correct."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        summary = portfolio.get_summary()

        assert summary["initial_capital"] == 1_000_000.0
        assert summary["final_equity"] == 1_000_000.0
        assert summary["total_trades"] == 0

    def test_portfolio_reset(self) -> None:
        """Portfolio can be reset."""
        portfolio = Portfolio(initial_capital=1_000_000.0)

        fill = Fill(
            timestamp=datetime.now(),
            symbol="TEST",
            direction=Direction.LONG,
            quantity=100.0,
            price=100.0,
            commission=3.0,
        )
        portfolio.on_fill(fill)

        portfolio.reset()

        assert portfolio.current_capital == 1_000_000.0
        assert portfolio.get_position("TEST").is_flat
