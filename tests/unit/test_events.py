# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Unit tests for events."""

from __future__ import annotations

from datetime import datetime

from ai_quant.core.events import (
    Event,
    EventBus,
    EventType,
    create_bar_event,
    create_fill_event,
    create_order_event,
    create_signal_event,
)
from ai_quant.core.models import Bar, Direction, Signal


class TestEventBus:
    """Tests for EventBus."""

    def test_event_bus_creation(self) -> None:
        """EventBus can be created."""
        bus = EventBus()
        assert bus.subscriber_count(EventType.BAR) == 0

    def test_subscribe(self) -> None:
        """Can subscribe to events."""
        bus = EventBus()
        callback = lambda e: None

        bus.subscribe(EventType.BAR, callback)
        assert bus.subscriber_count(EventType.BAR) == 1

    def test_unsubscribe(self) -> None:
        """Can unsubscribe from events."""
        bus = EventBus()
        callback = lambda e: None

        bus.subscribe(EventType.BAR, callback)
        bus.unsubscribe(EventType.BAR, callback)
        assert bus.subscriber_count(EventType.BAR) == 0

    def test_publish(self) -> None:
        """Published events trigger callbacks."""
        bus = EventBus()
        received: list[Event] = []

        def callback(event: Event) -> None:
            received.append(event)

        bus.subscribe(EventType.BAR, callback)

        bar = Bar(
            timestamp=datetime.now(),
            symbol="TEST",
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
        )
        event = create_bar_event(bar)
        bus.publish(event)

        assert len(received) == 1
        assert received[0].event_type == EventType.BAR

    def test_clear(self) -> None:
        """Clear removes all subscribers."""
        bus = EventBus()
        bus.subscribe(EventType.BAR, lambda e: None)
        bus.subscribe(EventType.SIGNAL, lambda e: None)

        bus.clear()

        assert bus.subscriber_count(EventType.BAR) == 0
        assert bus.subscriber_count(EventType.SIGNAL) == 0

    def test_history(self) -> None:
        """EventBus can track history."""
        bus = EventBus(history_size=10)

        bar = Bar(
            timestamp=datetime.now(),
            symbol="TEST",
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
        )
        event = create_bar_event(bar)
        bus.publish(event)

        history = bus.get_history()
        assert len(history) == 1

    def test_history_size_limit(self) -> None:
        """History respects size limit."""
        bus = EventBus(history_size=3)

        for i in range(5):
            bar = Bar(
                timestamp=datetime(2024, 1, i + 1),
                symbol="TEST",
                open=100.0,
                high=105.0,
                low=99.0,
                close=102.0,
            )
            bus.publish(create_bar_event(bar))

        assert len(bus.get_history()) == 3


class TestEventCreation:
    """Tests for event creation functions."""

    def test_create_bar_event(self) -> None:
        """create_bar_event creates correct event."""
        bar = Bar(
            timestamp=datetime.now(),
            symbol="TEST",
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
        )

        event = create_bar_event(bar)

        assert event.event_type == EventType.BAR
        assert event.data.bar == bar

    def test_create_signal_event(self) -> None:
        """create_signal_event creates correct event."""
        signal = Signal(
            timestamp=datetime.now(),
            symbol="TEST",
            direction=Direction.LONG,
        )

        event = create_signal_event(signal, strategy_name="test_strategy")

        assert event.event_type == EventType.SIGNAL
        assert event.data.signal == signal
        assert event.data.strategy_name == "test_strategy"

    def test_create_order_event(self) -> None:
        """create_order_event creates correct event."""
        from ai_quant.core.models import Order, OrderType

        order = Order(
            timestamp=datetime.now(),
            symbol="TEST",
            direction=Direction.LONG,
            quantity=100.0,
            order_type=OrderType.MARKET,
        )

        event = create_order_event(order, risk_rule="simple")

        assert event.event_type == EventType.ORDER
        assert event.data.order == order
        assert event.data.risk_rule == "simple"

    def test_create_fill_event(self) -> None:
        """create_fill_event creates correct event."""
        from ai_quant.core.models import Fill

        fill = Fill(
            timestamp=datetime.now(),
            symbol="TEST",
            direction=Direction.LONG,
            quantity=100.0,
            price=100.0,
        )

        event = create_fill_event(fill, order_id="order_123")

        assert event.event_type == EventType.FILL
        assert event.data.fill == fill
        assert event.data.order_id == "order_123"
