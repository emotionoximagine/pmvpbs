# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Event system for the quant backtesting framework.

This module implements the event-driven architecture that connects all framework
components. Events flow through the system enabling loose coupling between layers.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from ai_quant.core.models import Bar, Fill, Order, Signal


class EventType(str, Enum):
    """Enumeration of all event types in the framework."""

    BAR = "bar"
    SIGNAL = "signal"
    ORDER = "order"
    FILL = "fill"
    BACKTEST_END = "backtest_end"
    MARKET_CLOSE = "market_close"
    RISK = "risk"


@dataclass(frozen=True)
class Event:
    """Base event class for all framework events.

    Events are immutable data carriers that flow through the event bus.
    Each event has a type, timestamp, and associated data.

    Attributes:
        event_type: Type of the event
        timestamp: When the event occurred
        data: Event-specific data payload
    """

    event_type: EventType
    timestamp: datetime
    data: Any = field(default=None)

    def __post_init__(self) -> None:
        """Validate event data consistency."""
        if not isinstance(self.event_type, EventType):
            raise TypeError(f"event_type must be EventType, got {type(self.event_type)}")


@dataclass(frozen=True)
class BarEventData:
    """Data payload for BAR events."""

    bar: Bar


@dataclass(frozen=True)
class SignalEventData:
    """Data payload for SIGNAL events."""

    signal: Signal
    strategy_name: str | None = None


@dataclass(frozen=True)
class OrderEventData:
    """Data payload for ORDER events."""

    order: Order
    risk_rule: str | None = None


@dataclass(frozen=True)
class FillEventData:
    """Data payload for FILL events."""

    fill: Fill
    order_id: str | None = None


@dataclass(frozen=True)
class BackTestEndData:
    """Data payload for BACKTEST_END events."""

    final_equity: float
    total_trades: int
    duration_bars: int


@dataclass(frozen=True)
class MarketCloseData:
    """Data payload for MARKET_CLOSE events."""

    timestamp: datetime
    symbols: tuple[str, ...]


# Type alias for event callbacks
EventCallback = Callable[[Event], None]


class EventBus:
    """Central event bus for the framework.

    Implements the publish-subscribe pattern for loose coupling between
    framework components. Components subscribe to event types and receive
    callbacks when matching events are published.

    Attributes:
        _subscribers: Mapping from event types to callback lists
        _event_history: Optional event history for debugging/replay
    """

    def __init__(self, history_size: int = 0) -> None:
        """Initialize the event bus.

        Args:
            history_size: Number of events to keep in history (0 = disabled)
        """
        self._subscribers: dict[EventType, list[EventCallback]] = defaultdict(list)
        self._event_history: list[Event] | None = [] if history_size > 0 else None
        self._history_size = history_size

    def subscribe(
        self,
        event_type: EventType,
        callback: EventCallback,
    ) -> None:
        """Subscribe to an event type.

        Args:
            event_type: Type of event to subscribe to
            callback: Function to call when event occurs
        """
        self._subscribers[event_type].append(callback)

    def unsubscribe(
        self,
        event_type: EventType,
        callback: EventCallback,
    ) -> None:
        """Unsubscribe from an event type.

        Args:
            event_type: Type of event to unsubscribe from
            callback: The callback to remove
        """
        if callback in self._subscribers[event_type]:
            self._subscribers[event_type].remove(callback)

    def publish(self, event: Event) -> None:
        """Publish an event to all subscribers.

        Args:
            event: Event to publish
        """
        if self._event_history is not None:
            self._event_history.append(event)
            if len(self._event_history) > self._history_size:
                self._event_history.pop(0)

        for callback in self._subscribers[event.event_type]:
            callback(event)

    def clear(self) -> None:
        """Clear all subscriptions and optionally history."""
        self._subscribers.clear()
        if self._event_history is not None:
            self._event_history.clear()

    def get_history(self) -> Sequence[Event]:
        """Get event history if enabled.

        Returns:
            List of historical events, or empty list if history disabled
        """
        return self._event_history or []

    def subscriber_count(self, event_type: EventType) -> int:
        """Get number of subscribers for an event type.

        Args:
            event_type: Event type to check

        Returns:
            Number of registered subscribers
        """
        return len(self._subscribers[event_type])


# Factory functions for creating events
def create_bar_event(bar: Bar) -> Event:
    """Create a BAR event.

    Args:
        bar: Bar data

    Returns:
        BarEvent with bar data
    """
    return Event(
        event_type=EventType.BAR,
        timestamp=bar.timestamp,
        data=BarEventData(bar=bar),
    )


def create_signal_event(
    signal: Signal,
    strategy_name: str | None = None,
) -> Event:
    """Create a SIGNAL event.

    Args:
        signal: Signal data
        strategy_name: Optional strategy identifier

    Returns:
        SignalEvent with signal data
    """
    return Event(
        event_type=EventType.SIGNAL,
        timestamp=signal.timestamp,
        data=SignalEventData(signal=signal, strategy_name=strategy_name),
    )


def create_order_event(
    order: Order,
    risk_rule: str | None = None,
) -> Event:
    """Create an ORDER event.

    Args:
        order: Order data
        risk_rule: Optional name of risk rule that approved the order

    Returns:
        OrderEvent with order data
    """
    return Event(
        event_type=EventType.ORDER,
        timestamp=order.timestamp,
        data=OrderEventData(order=order, risk_rule=risk_rule),
    )


def create_fill_event(
    fill: Fill,
    order_id: str | None = None,
) -> Event:
    """Create a FILL event.

    Args:
        fill: Fill data
        order_id: Optional order identifier

    Returns:
        FillEvent with fill data
    """
    return Event(
        event_type=EventType.FILL,
        timestamp=fill.timestamp,
        data=FillEventData(fill=fill, order_id=order_id),
    )


def create_backtest_end_event(
    final_equity: float,
    total_trades: int,
    duration_bars: int,
) -> Event:
    """Create a BACKTEST_END event.

    Args:
        final_equity: Final portfolio value
        total_trades: Number of completed trades
        duration_bars: Number of bars processed

    Returns:
        BackTestEndEvent
    """
    return Event(
        event_type=EventType.BACKTEST_END,
        timestamp=datetime.now(),
        data=BackTestEndData(
            final_equity=final_equity,
            total_trades=total_trades,
            duration_bars=duration_bars,
        ),
    )


def create_market_close_event(symbols: tuple[str, ...]) -> Event:
    """Create a MARKET_CLOSE event.

    Args:
        symbols: List of symbols that closed

    Returns:
        MarketCloseEvent
    """
    return Event(
        event_type=EventType.MARKET_CLOSE,
        timestamp=datetime.now(),
        data=MarketCloseData(timestamp=datetime.now(), symbols=symbols),
    )


@dataclass(frozen=True)
class RiskEventData:
    """Data payload for RISK events."""

    level: str  # info, warning, alert, critical
    rule: str  # which rule triggered
    message: str
    details: dict[str, Any] | None = None


def create_risk_event(
    level: str,
    rule: str,
    message: str,
    timestamp: datetime | None = None,
    details: dict[str, Any] | None = None,
) -> Event:
    """Create a RISK event.

    Args:
        level: Alert level (info, warning, alert, critical)
        rule: Name of the risk rule that triggered
        message: Human-readable message
        timestamp: When the event occurred (defaults to now)
        details: Additional structured details

    Returns:
        RISK Event with RiskEventData payload
    """
    return Event(
        event_type=EventType.RISK,
        timestamp=timestamp or datetime.now(),
        data=RiskEventData(level=level, rule=rule, message=message, details=details),
    )


# Export all public symbols
__all__ = [
    "BackTestEndData",
    "BarEventData",
    "Event",
    "EventBus",
    "EventCallback",
    "EventType",
    "FillEventData",
    "MarketCloseData",
    "OrderEventData",
    "SignalEventData",
    "create_backtest_end_event",
    "create_bar_event",
    "create_fill_event",
    "create_market_close_event",
    "create_order_event",
    "create_signal_event",
]
