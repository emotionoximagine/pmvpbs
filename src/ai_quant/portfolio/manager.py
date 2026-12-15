"""Portfolio manager implementation.

Tracks positions, cash, equity, and manages trade lifecycle
from entry to exit with full PnL calculation.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from ai_quant.core.models import (
    Bar,
    Direction,
    Fill,
    Position,
    Trade,
)
from ai_quant.risk.base import PortfolioInterface


class Portfolio(PortfolioInterface):
    """Portfolio manager for tracking positions and trades.

    Manages:
    - Cash and position tracking
    - Trade lifecycle (open/close)
    - Equity calculation
    - Trade history for analysis

    Attributes:
        initial_capital: Starting cash amount
        current_capital: Current available cash
    """

    def __init__(self, initial_capital: float) -> None:
        """Initialize portfolio.

        Args:
            initial_capital: Starting capital
        """
        self.initial_capital = initial_capital
        self.current_capital = initial_capital

        self._positions: dict[str, Position] = defaultdict(lambda: Position(symbol=""))
        self._trades: list[Trade] = []
        self._open_trades: dict[str, Trade] = {}
        self._equity_curve: list[float] = []
        self._equity_history: list[tuple[datetime, float]] = []
        self._price_history: list[tuple[datetime, float]] = []
        self._current_prices: dict[str, float] = {}
        self._current_timestamp: datetime | None = None
        self._last_equity_ts: datetime | None = None  # last timestamp equity was recorded
        self._bar_count = 0
        self._primary_symbol: str | None = None

    def on_bar(self, bar: Bar) -> None:
        """Update portfolio with new bar data.

        Args:
            bar: Current bar
        """
        self._current_timestamp = bar.timestamp
        self._current_prices[bar.symbol] = bar.close
        if self._primary_symbol is None:
            self._primary_symbol = bar.symbol
        self._bar_count += 1
        self._update_equity()
        self._price_history.append((bar.timestamp, bar.close))

    def finalize(self, timestamp: datetime | None = None) -> None:
        """Record final equity at backtest end.

        Call this before closing positions so the equity curve ends at the
        true final portfolio value, not at the last bar's equity before
        positions are closed.
        """
        if self._current_timestamp is None:
            return
        equity = self.get_equity()
        ts = timestamp or self._current_timestamp
        if self._equity_history:
            self._equity_history[-1] = (ts, equity)
            self._equity_curve[-1] = equity
        else:
            self._equity_history.append((ts, equity))
            self._equity_curve.append(equity)
        self._last_equity_ts = ts

    def on_fill(self, fill: Fill) -> None:
        """Process a fill and update positions.

        Args:
            fill: Execution fill
        """
        self._process_fill(fill)
        self._update_equity(fill.timestamp)

    def _process_fill(self, fill: Fill) -> None:
        """Process fill and update positions/trades.

        Args:
            fill: Fill to process
        """
        position = self.get_position(fill.symbol)

        if fill.direction == Direction.LONG:
            self._process_buy_fill(fill, position)
        elif fill.direction == Direction.SHORT:
            self._process_sell_fill(fill, position)

    def _process_buy_fill(self, fill: Fill, position: Position) -> None:
        """Process a buy fill.

        Args:
            fill: Buy fill
            position: Current position
        """
        cost = fill.quantity * fill.price + fill.commission

        if position.is_short:
            self._close_short_position(fill, position)
        else:
            position.symbol = fill.symbol
            new_qty = position.quantity + fill.quantity
            avg_price = (
                (position.avg_price * position.quantity + fill.price * fill.quantity) / new_qty
                if position.quantity > 0
                else fill.price
            )
            position.quantity = new_qty
            position.avg_price = avg_price
            self.current_capital -= cost

        self._create_or_update_trade(fill, position)

    def _process_sell_fill(self, fill: Fill, position: Position) -> None:
        """Process a sell fill.

        Args:
            fill: Sell fill
            position: Current position
        """
        proceeds = fill.quantity * fill.price - fill.commission

        if position.is_long:
            self._close_long_position(fill, position)
        else:
            position.symbol = fill.symbol
            position.quantity -= fill.quantity
            position.avg_price = fill.price
            self.current_capital += proceeds

        if fill.symbol in self._open_trades:
            trade = self._open_trades[fill.symbol]
            trade.close_trade(
                fill.timestamp,
                fill.price,
                fill.commission,
            )
            if trade.is_closed:
                del self._open_trades[fill.symbol]

    def _close_long_position(self, fill: Fill, position: Position) -> None:
        """Close a long position.

        Args:
            fill: Sell fill
            position: Position to close
        """
        proceeds = fill.quantity * fill.price - fill.commission
        position.quantity -= fill.quantity

        if abs(position.quantity) < 0.5:
            position.quantity = 0.0
            position.avg_price = 0.0

        self.current_capital += proceeds

        if fill.symbol in self._open_trades:
            trade = self._open_trades[fill.symbol]
            trade.close_trade(
                fill.timestamp,
                fill.price,
                fill.commission,
            )
            if trade.is_closed:
                del self._open_trades[fill.symbol]

    def _close_short_position(self, fill: Fill, position: Position) -> None:
        """Close a short position.

        Args:
            fill: Buy fill to close short
            position: Position to close
        """
        cost = fill.quantity * fill.price + fill.commission
        position.quantity += fill.quantity

        if abs(position.quantity) < 0.5:
            position.quantity = 0.0
            position.avg_price = 0.0

        self.current_capital -= cost

        if fill.symbol in self._open_trades:
            trade = self._open_trades[fill.symbol]
            trade.close_trade(
                fill.timestamp,
                fill.price,
                fill.commission,
            )
            if trade.is_closed:
                del self._open_trades[fill.symbol]

    def _create_or_update_trade(self, fill: Fill, position: Position) -> None:
        """Create or update open trade for a position.

        Args:
            fill: Fill that opened/added to position
            position: Current position
        """
        symbol = fill.symbol

        if symbol in self._open_trades:
            return

        trade = Trade(
            symbol=symbol,
            entry_time=fill.timestamp,
            entry_price=fill.price,
            quantity=fill.quantity,
            direction=Direction.LONG if position.is_long else Direction.SHORT,
        )
        self._open_trades[symbol] = trade
        self._trades.append(trade)

    def _update_equity(self, timestamp: datetime | None = None) -> None:
        """Update equity curve with current values.

        Records one equity point per on_bar() call, producing a mark-to-market
        curve that reflects the portfolio value after each symbol's bar is
        processed.  In multi-stock backtests this gives N equity points per
        trading day (one per symbol), allowing the chart to show intra-day
        equity movement driven by position changes.

        Args:
            timestamp: Explicit timestamp for the equity point (uses
                _current_timestamp when None, e.g. from on_bar).
        """
        ts = timestamp if timestamp is not None else self._current_timestamp
        if ts is None:
            return
        equity = self.get_equity()
        self._equity_curve.append(equity)
        self._equity_history.append((ts, equity))
        self._last_equity_ts = ts

    def get_position(self, symbol: str) -> Position:
        """Get position for a symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Position object
        """
        if symbol not in self._positions:
            self._positions[symbol] = Position(symbol=symbol)
        return self._positions[symbol]

    def get_equity(self) -> float:
        """Get total equity (cash + market value of positions).

        Returns:
            Total portfolio value
        """
        position_value = sum(
            pos.market_value(self._current_prices.get(pos.symbol, pos.avg_price))
            for pos in self._positions.values()
            if not pos.is_flat
        )
        return self.current_capital + position_value

    def get_cash(self) -> float:
        """Get current cash.

        Returns:
            Available cash
        """
        return self.current_capital

    def get_trades(self) -> list[Trade]:
        """Get all trades (open and closed).

        Returns:
            List of trades
        """
        return self._trades

    def get_equity_curve(self) -> list[float]:
        """Get equity curve over time.

        Returns:
            List of equity values per bar
        """
        return self._equity_curve

    def get_equity_history(self) -> list[tuple[datetime, float]]:
        """Get equity curve with timestamps.

        Returns:
            List of (timestamp, equity) tuples per bar
        """
        return self._equity_history

    def get_price_history(self) -> list[tuple[datetime, float]]:
        """Get primary symbol close prices over time.

        Returns:
            List of (timestamp, close) tuples per bar
        """
        return self._price_history

    def get_primary_symbol(self) -> str | None:
        """Get the first symbol observed during the backtest."""
        return self._primary_symbol

    def get_summary(self) -> dict:
        """Get portfolio summary statistics.

        Returns:
            Dictionary with summary statistics
        """
        final_equity = self.get_equity()
        total_return = (final_equity - self.initial_capital) / self.initial_capital
        closed_trades = [t for t in self._trades if t.is_closed]
        winning_trades = [t for t in closed_trades if t.is_winning]

        return {
            "initial_capital": self.initial_capital,
            "final_equity": final_equity,
            "total_return": total_return,
            "total_return_pct": total_return * 100,
            "total_trades": len(closed_trades),
            "winning_trades": len(winning_trades),
            "losing_trades": len(closed_trades) - len(winning_trades),
            "bars_processed": self._bar_count,
        }

    def reset(self) -> None:
        """Reset portfolio to initial state."""
        self.current_capital = self.initial_capital
        self._positions.clear()
        self._trades.clear()
        self._open_trades.clear()
        self._equity_curve.clear()
        self._equity_history.clear()
        self._price_history.clear()
        self._current_prices.clear()
        self._primary_symbol = None
        self._current_timestamp = None
        self._bar_count = 0


__all__ = [
    "Portfolio",
]
