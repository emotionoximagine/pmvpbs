# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""conftest.py - Shared test fixtures."""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime

import pytest

from ai_quant.config.logging import setup_logging
from ai_quant.core.events import EventBus
from ai_quant.core.models import Bar, Position
from ai_quant.portfolio.manager import Portfolio


@pytest.fixture(autouse=True)
def setup_logging_fixture() -> Generator[None, None, None]:
    """Set up logging for tests."""
    setup_logging("ERROR")
    yield


@pytest.fixture
def sample_bar() -> Bar:
    """Create a sample bar for testing."""
    return Bar(
        timestamp=datetime(2024, 1, 1, 9, 30),
        symbol="TEST",
        open=100.0,
        high=105.0,
        low=99.0,
        close=102.0,
        volume=1_000_000.0,
    )


@pytest.fixture
def sample_bar_2() -> Bar:
    """Create a second sample bar."""
    return Bar(
        timestamp=datetime(2024, 1, 1, 10, 30),
        symbol="TEST",
        open=102.0,
        high=107.0,
        low=101.0,
        close=104.0,
        volume=1_100_000.0,
    )


@pytest.fixture
def event_bus() -> EventBus:
    """Create a test event bus."""
    return EventBus()


@pytest.fixture
def sample_portfolio() -> Portfolio:
    """Create a portfolio with initial capital."""
    return Portfolio(initial_capital=1_000_000.0)


@pytest.fixture
def sample_position() -> Position:
    """Create a sample position."""
    return Position(symbol="TEST", quantity=100.0, avg_price=100.0)
