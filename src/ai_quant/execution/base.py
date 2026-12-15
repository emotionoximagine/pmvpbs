# free signals: https://194-242-56-10.sslip.io/m/gh
"""Abstract base class for executors.

This module defines the Executor abstract class that all execution
implementations must inherit from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ai_quant.core.component import BaseComponent
from ai_quant.core.models import Fill, Order


if TYPE_CHECKING:
    pass


class Executor(BaseComponent, ABC):
    """Abstract base class for all executors.

    Executors receive orders from the risk manager and simulate or execute
    them, producing fills that update the portfolio.

    Key Responsibilities:
    - Order matching and fill simulation
    - Slippage modeling
    - Commission calculation
    - Fill event emission

    Usage:
        ```python
        class MyExecutor(Executor):
            def execute_order(self, order: Order, bar: Bar) -> Fill | None:
                # Simulate execution
                fill = self._match_order(order, bar)
                return fill
        ```
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize the executor.

        Args:
            name: Executor name
            config: Execution configuration parameters
        """
        super().__init__(name, config)
        self.commission_rate = float(self.config.get("commission_rate", 0.0003))
        self.slippage = float(self.config.get("slippage", 0.0001))

    def on_init(self) -> None:
        """Initialize the executor.

        Override to:
        - Read execution parameters
        - Initialize slippage models
        - Set up broker connections (for live trading)
        """
        pass

    @abstractmethod
    def execute_order(self, order: Order, bar: Bar) -> Fill | None:
        """Execute an order and return a fill if matched.

        This is the main execution method. Implementations should:
        1. Check if order can be filled based on market conditions
        2. Calculate execution price with slippage
        3. Calculate commission
        4. Return Fill object if executed, None if not filled

        Args:
            order: Order to execute
            bar: Current bar for price reference

        Returns:
            Fill object if order was filled, None otherwise
        """
        ...

    def emit_fill(self, fill: Fill) -> None:
        """Emit a fill event.

        Args:
            fill: Execution result
        """
        if not hasattr(self, "event_bus"):
            raise RuntimeError("Event bus not set. Call set_event_bus() first.")

        from ai_quant.core.events import create_fill_event

        event = create_fill_event(fill, order_id=self._current_order_id)
        self.event_bus.publish(event)

    def _set_current_order_id(self, order_id: str) -> None:
        """Set current order ID for fill emission."""
        self._current_order_id = order_id

    def calculate_commission(self, notional: float) -> float:
        """Calculate commission for a trade.

        Args:
            notional: Trade notional value (price * quantity)

        Returns:
            Commission amount
        """
        return notional * self.commission_rate

    def apply_slippage(
        self,
        price: float,
        direction: str,
    ) -> float:
        """Apply slippage to a price.

        Args:
            price: Base execution price
            direction: "buy" or "sell"

        Returns:
            Price after slippage adjustment
        """
        direction_multiplier = 1.0 if direction in ("buy", "long") else -1.0
        return price * (1.0 + self.slippage * direction_multiplier)


from ai_quant.core.models import Bar


__all__ = [
    "Executor",
]
