# ai_quant/__init__.py
"""ai_quant - Event-driven quantitative trading backtesting framework.

A modular, extensible framework for building and backtesting quantitative trading
strategies with event-driven architecture.
"""

__version__ = "0.1.0"

from ai_quant.core.events import Event, EventBus, EventType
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
from ai_quant.registry import Registry


__all__ = [
    "Bar",
    "Direction",
    "Event",
    "EventBus",
    "EventType",
    "Fill",
    "Order",
    "OrderType",
    "Position",
    "Registry",
    "Signal",
    "Trade",
    "__version__",
]
