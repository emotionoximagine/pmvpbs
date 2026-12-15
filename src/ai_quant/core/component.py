# free signals: https://194-242-56-10.sslip.io/m/gh
"""Base component class for all framework components.

This module defines the abstract base class that all framework components
inherit from, providing common lifecycle methods and shared functionality.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from ai_quant.config.logging import BoundLogger
    from ai_quant.core.events import EventBus


class BaseComponent(ABC):
    """Abstract base class for all framework components.

    All layers (DataSource, Strategy, RiskManager, Executor, Analyzer)
    inherit from this class to receive common lifecycle management
    and shared functionality.

    Attributes:
        name: Component name for identification
        config: Component configuration dictionary
        event_bus: Event bus reference (injected by Engine)
        logger: Logger instance (injected by Engine)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize the component.

        Args:
            name: Component name for identification
            config: Optional configuration dictionary
        """
        self.name = name
        self.config = config or {}

    def on_init(self) -> None:
        """Initialize the component.

        Called once before the backtest starts. Use for:
        - Reading configuration parameters
        - Initializing indicators and data structures
        - Setting up subscriptions
        """
        pass

    def on_start(self) -> None:
        """Start the component.

        Called after on_init, before the event loop starts. Use for:
        - Final preparations
        - Loading cached data
        """
        pass

    def on_stop(self) -> None:
        """Stop the component.

        Called after the backtest ends. Use for:
        - Cleaning up resources
        - Saving state
        - Closing connections
        """
        pass

    def set_event_bus(self, event_bus: EventBus) -> None:
        """Set the event bus reference.

        Args:
            event_bus: The framework's event bus
        """
        self.event_bus = event_bus

    def set_logger(self, logger: BoundLogger) -> None:
        """Set the logger instance.

        Args:
            logger: Structured logger for this component
        """
        self.logger = logger


class ComponentWithPortfolio(BaseComponent):
    """Component that needs access to portfolio state.

    Used by RiskManager to check current positions and equity
    before approving orders.
    """

    @abstractmethod
    def get_portfolio(self) -> PortfolioInterface:
        """Get portfolio interface for position queries.

        Returns:
            Interface for portfolio queries
        """
        ...

    def set_portfolio(self, portfolio: PortfolioInterface) -> None:
        """Set portfolio reference.

        Args:
            portfolio: Portfolio manager instance
        """
        self._portfolio = portfolio


class PortfolioInterface(ABC):
    """Interface for portfolio queries.

    Implemented by Portfolio class and used by components
    that need to query portfolio state (e.g., RiskManager).
    """

    @abstractmethod
    def get_position(self, symbol: str) -> PositionData:
        """Get current position for a symbol.

        Args:
            symbol: Instrument symbol

        Returns:
            Position data
        """
        ...

    @abstractmethod
    def get_equity(self) -> float:
        """Get current total equity.

        Returns:
            Total portfolio value
        """
        ...

    @abstractmethod
    def get_cash(self) -> float:
        """Get current cash.

        Returns:
            Available cash
        """
        ...


@dataclass
class PositionData:
    """Position data structure for portfolio queries."""

    symbol: str
    quantity: float
    avg_price: float

    @property
    def is_long(self) -> bool:
        """Check if position is long."""
        return self.quantity > 0

    @property
    def is_short(self) -> bool:
        """Check if position is short."""
        return self.quantity < 0

    @property
    def is_flat(self) -> bool:
        """Check if position is flat."""
        return self.quantity == 0


__all__ = [
    "BaseComponent",
    "ComponentWithPortfolio",
    "PortfolioInterface",
    "PositionData",
]
