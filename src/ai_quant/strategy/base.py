# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Abstract base class for trading strategies.

This module defines the Strategy abstract class that all trading strategy
implementations must inherit from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ai_quant.core.component import BaseComponent
from ai_quant.core.models import Bar, Direction, Signal


if TYPE_CHECKING:
    pass


class Strategy(BaseComponent, ABC):
    """Abstract base class for all trading strategies.

    Strategies analyze market data and generate trading signals.
    The framework handles event subscription and signal emission;
    strategies only need to implement the trading logic.

    Usage:
        ```python
        class MyStrategy(Strategy):
            def on_init(self):
                self.fast_ma = []
                self.slow_ma = []

            def on_bar(self, bar: Bar):
                # Calculate indicators
                signal = self.calculate_signal(bar)
                if signal:
                    self.emit_signal(signal)
        ```

    Signals emitted by strategies:
    - direction=LONG: Indicates a buy opportunity
    - direction=SHORT: Indicates a sell/short opportunity
    - direction=CLOSE: Indicates to exit any position
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize the strategy.

        Args:
            name: Strategy name for identification
            config: Strategy configuration parameters
        """
        super().__init__(name, config)
        self._strategy_name: str | None = None

    def on_init(self) -> None:
        """Initialize the strategy.

        Override to:
        - Read configuration parameters
        - Initialize indicator data structures
        - Set up historical data buffers
        """
        pass

    @abstractmethod
    def on_bar(self, bar: Bar) -> None:
        """Process a new bar and generate signals.

        This is the main strategy callback, called for each bar.
        Implementations should:
        1. Update internal indicator calculations
        2. Check entry/exit conditions
        3. Call emit_signal() when conditions are met

        Args:
            bar: New bar data from the data source
        """
        ...

    def on_start(self) -> None:
        """Called before the backtest starts.

        Override for:
        - Loading cached indicator values
        - Initializing state from persistence
        """
        pass

    def on_stop(self) -> None:
        """Called after the backtest ends.

        Override for:
        - Saving strategy state
        - Logging final statistics
        """
        pass

    def set_strategy_name(self, name: str) -> None:
        """Set the strategy name (called by Engine).

        Args:
            name: Strategy instance name
        """
        self._strategy_name = name

    def emit_signal(
        self,
        direction: Direction,
        strength: float = 1.0,
        metadata: dict | None = None,
    ) -> Signal:
        """Emit a trading signal.

        Creates a Signal and publishes it via the event bus.
        Should be called from on_bar() when trading conditions are met.

        Args:
            direction: LONG, SHORT, or CLOSE
            strength: Signal strength from 0.0 to 1.0
            metadata: Additional data to attach (indicator values, etc.)

        Returns:
            The created Signal object
        """
        if not hasattr(self, "event_bus"):
            raise RuntimeError("Event bus not set. Call set_event_bus() first.")

        from ai_quant.core.events import create_signal_event

        signal = Signal(
            timestamp=self._current_bar.timestamp,
            symbol=self._current_bar.symbol,
            direction=direction,
            strength=strength,
            metadata=metadata or {},
        )

        event = create_signal_event(signal, strategy_name=self._strategy_name)
        self.event_bus.publish(event)
        return signal

    def _set_current_bar(self, bar: Bar) -> None:
        """Set current bar for signal emission (internal use).

        Args:
            bar: Current bar being processed
        """
        self._current_bar = bar


class MultiSignalStrategy(Strategy):
    """Strategy that can emit multiple signals per bar.

    Some strategies may want to emit signals for multiple symbols
    or multiple conditions in a single bar. This base class provides
    the infrastructure for managing multiple pending signals.
    """

    def on_bar(self, bar: Bar) -> None:
        """Process bar and generate signals (calls multi_signal logic)."""
        self._current_bar = bar
        self.on_bar_multi(bar)

    @abstractmethod
    def on_bar_multi(self, bar: Bar) -> None:
        """Process a bar with support for multiple signals.

        Override to emit multiple signals via emit_signal().

        Args:
            bar: New bar data
        """
        ...


__all__ = [
    "MultiSignalStrategy",
    "Strategy",
]
