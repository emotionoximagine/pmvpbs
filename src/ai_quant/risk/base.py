# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Abstract base class for risk managers.

This module defines the RiskManager abstract class that all risk management
implementations must inherit from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ai_quant.core.component import BaseComponent
from ai_quant.core.models import Direction, Order, Signal


if TYPE_CHECKING:
    from ai_quant.core.models import Position


class RiskManager(BaseComponent, ABC):
    """Abstract base class for all risk managers.

    Risk managers receive signals from strategies, evaluate risk rules,
    and generate orders that are sent to the execution layer.

    Key Responsibilities:
    - Position sizing based on risk parameters
    - Stop-loss and take-profit management
    - Maximum position and drawdown limits
    - Signal validation and rejection

    Usage:
        ```python
        class MyRiskManager(RiskManager):
            def on_signal(self, signal: Signal) -> None:
                # Check risk rules
                if self._check_risk(signal):
                    order = self._create_order(signal)
                    self.emit_order(order)
        ```
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize the risk manager.

        Args:
            name: Risk manager name
            config: Risk configuration parameters
        """
        super().__init__(name, config)
        self._portfolio: PortfolioInterface | None = None

    def on_init(self) -> None:
        """Initialize the risk manager.

        Override to:
        - Read risk parameters from config
        - Initialize position tracking
        - Set up stop-loss tracking
        """
        pass

    @abstractmethod
    def on_signal(self, signal: Signal) -> None:
        """Process a trading signal and generate orders.

        This is the main callback, called when a strategy emits a signal.
        Implementations should:
        1. Validate the signal against risk rules
        2. Calculate appropriate position size
        3. Call emit_order() for approved signals
        4. Track stop-loss and take-profit levels

        Args:
            signal: Trading signal from a strategy
        """
        ...

    def on_start(self) -> None:
        """Called before the backtest starts."""
        pass

    def on_stop(self) -> None:
        """Called after the backtest ends."""
        pass

    def set_portfolio(self, portfolio: PortfolioInterface) -> None:
        """Set portfolio interface for position queries.

        Args:
            portfolio: Portfolio manager interface
        """
        self._portfolio = portfolio

    def get_portfolio(self) -> PortfolioInterface:
        """Get portfolio interface.

        Returns:
            Portfolio interface for position/equity queries

        Raises:
            RuntimeError: If portfolio not set
        """
        if self._portfolio is None:
            raise RuntimeError("Portfolio not set. Call set_portfolio() first.")
        return self._portfolio

    def emit_order(
        self,
        direction: Direction,
        quantity: float,
        order_type: str = "market",
        limit_price: float | None = None,
    ) -> Order:
        """Emit an order to the execution layer.

        Creates an Order and publishes it via the event bus.

        Args:
            direction: LONG or SHORT for the order
            quantity: Order quantity
            order_type: "market" or "limit"
            limit_price: Limit price for limit orders

        Returns:
            The created Order object
        """
        if not hasattr(self, "event_bus"):
            raise RuntimeError("Event bus not set. Call set_event_bus() first.")

        from ai_quant.core.events import create_order_event
        from ai_quant.core.models import Order, OrderType

        order = Order(
            timestamp=self._current_timestamp,
            symbol=self._current_symbol,
            direction=direction,
            quantity=quantity,
            order_type=OrderType(order_type),
            limit_price=limit_price,
        )

        event = create_order_event(order, risk_rule=self.name)
        self.event_bus.publish(event)
        return order

    def _set_current_context(self, timestamp, symbol: str) -> None:
        """Set current context for order emission (internal use)."""
        self._current_timestamp = timestamp
        self._current_symbol = symbol


class PortfolioInterface(ABC):
    """Interface for portfolio queries used by risk managers."""

    @abstractmethod
    def get_position(self, symbol: str) -> Position:
        """Get current position for a symbol."""
        ...

    @abstractmethod
    def get_equity(self) -> float:
        """Get current total equity."""
        ...

    @abstractmethod
    def get_cash(self) -> float:
        """Get current cash."""
        ...


__all__ = [
    "PortfolioInterface",
    "RiskManager",
]
