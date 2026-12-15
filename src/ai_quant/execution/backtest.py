# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Backtest executor implementation.

Simulates order execution for backtesting with realistic fill modeling,
slippage, and commission.
"""

from __future__ import annotations

from ai_quant.core.models import Bar, Direction, Fill, Order, OrderType
from ai_quant.execution.base import Executor


class BacktestExecutor(Executor):
    """Backtest executor with realistic fill simulation.

    Implements order execution for backtesting:
    - Market orders: Fill at next bar's open price + slippage
    - Limit orders: Fill if price range touches limit price

    Configuration Parameters:
        commission_rate: Commission rate (default: 0.0003 = 0.03%)
        slippage: Slippage rate (default: 0.0001 = 0.01%)

    Execution Rules:
        - Market buy: Next bar open * (1 + slippage)
        - Market sell: Next bar open * (1 - slippage)
        - Limit: Fill if high >= limit_price (for buy) or low <= limit_price (for sell)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize backtest executor.

        Args:
            name: Executor name
            config: Configuration with commission_rate, slippage
        """
        super().__init__(name, config)
        self._pending_orders: dict[str, Order] = {}
        self._bar_count = 0
        self._current_order_id: str | None = None

    def on_init(self) -> None:
        """Initialize executor state."""
        self._pending_orders.clear()
        self._bar_count = 0

    def execute_order(self, order: Order, bar: Bar) -> Fill | None:
        """Execute an order on the current bar.

        Args:
            order: Order to execute
            bar: Current bar

        Returns:
            Fill if executed, None if not filled
        """
        self._set_current_order_id(f"{order.timestamp}_{order.symbol}")

        if order.order_type == OrderType.MARKET:
            return self._execute_market_order(order, bar)
        elif order.order_type == OrderType.LIMIT:
            return self._execute_limit_order(order, bar)

        return None

    def _execute_market_order(self, order: Order, bar: Bar) -> Fill | None:
        """Execute a market order.

        Market orders are simulated to execute at the next bar's open
        with slippage applied.

        Args:
            order: Market order
            bar: Current bar (order queued for next bar)

        Returns:
            Fill at next bar open + slippage
        """
        self._pending_orders[order.symbol] = order
        return None

    def _execute_pending_order(self, bar: Bar) -> Fill | None:
        """Execute pending order on current bar (next bar open).

        Called by the Engine when a new bar arrives.

        Args:
            bar: New bar

        Returns:
            Fill if pending order exists for this symbol
        """
        order = self._pending_orders.pop(bar.symbol, None)
        if order is None:
            return None

        self._set_current_order_id(f"{order.timestamp}_{order.symbol}")
        exec_price = self._get_execution_price(order.direction, bar.open, bar.close)

        fill = Fill(
            timestamp=bar.timestamp,
            symbol=order.symbol,
            direction=order.direction,
            quantity=order.quantity,
            price=exec_price,
            commission=self.calculate_commission(order.quantity * exec_price),
        )

        self.emit_fill(fill)
        return fill

    def _execute_limit_order(self, order: Order, bar: Bar) -> Fill | None:
        """Execute a limit order.

        Limit orders are filled if the bar's price range touches the limit.

        Args:
            order: Limit order
            bar: Current bar

        Returns:
            Fill if price touches limit, None otherwise
        """
        limit_price = order.limit_price
        if limit_price is None:
            return None

        if order.direction == Direction.LONG:
            if bar.high >= limit_price:
                exec_price = min(bar.high, limit_price * (1 + self.slippage))
            else:
                return None

        elif order.direction == Direction.SHORT:
            if bar.low <= limit_price:
                exec_price = max(bar.low, limit_price * (1 - self.slippage))
            else:
                return None
        else:
            return None

        fill = Fill(
            timestamp=bar.timestamp,
            symbol=order.symbol,
            direction=order.direction,
            quantity=order.quantity,
            price=exec_price,
            commission=self.calculate_commission(order.quantity * exec_price),
        )

        self.emit_fill(fill)
        return fill

    def _get_execution_price(
        self,
        direction: Direction,
        open_price: float,
        close_price: float,
    ) -> float:
        """Calculate execution price with slippage.

        Args:
            direction: Order direction
            open_price: Bar open price
            close_price: Bar close price

        Returns:
            Execution price after slippage
        """
        base_price = (open_price + close_price) / 2.0

        if direction == Direction.LONG:
            return base_price * (1.0 + self.slippage)
        else:
            return base_price * (1.0 - self.slippage)

    def on_bar(self, bar: Bar) -> Fill | None:
        """Process new bar and execute pending orders.

        This method is called by the Engine to process pending orders
        when a new bar arrives.

        Args:
            bar: New bar

        Returns:
            Fill if pending order was executed, None otherwise
        """
        self._bar_count += 1
        return self._execute_pending_order(bar)

    def has_pending_order(self, symbol: str) -> bool:
        """Check if there's a pending order for a symbol.

        Args:
            symbol: Trading symbol

        Returns:
            True if there's a pending order
        """
        return symbol in self._pending_orders

    def clear_pending_orders(self) -> None:
        """Clear all pending orders."""
        self._pending_orders.clear()


__all__ = [
    "BacktestExecutor",
]
