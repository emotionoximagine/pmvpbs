# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Tests for SQLite data source."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_quant.core.events import EventBus, EventType
from ai_quant.data.sqlite_source import SQLiteDataSource


DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DAILY_DB = DATA_DIR / "hs300_daily_2025.db"


@pytest.fixture
def event_bus() -> EventBus:
    """Create event bus for data source tests."""
    return EventBus(history_size=10000)


@pytest.mark.skipif(not DAILY_DB.exists(), reason="daily database not available")
def test_sqlite_daily_load(event_bus: EventBus) -> None:
    """SQLite source loads daily bars from ./data."""
    source = SQLiteDataSource(
        "sqlite",
        {"db_path": str(DAILY_DB), "symbol": "000333.SZ"},
    )
    source.set_event_bus(event_bus)
    source.on_init()
    source.load()
    source.on_stop()

    bar_events = [e for e in event_bus.get_history() if e.event_type == EventType.BAR]
    assert len(bar_events) > 0


@pytest.mark.skipif(not DAILY_DB.exists(), reason="daily database not available")
def test_sqlite_auto_detect_columns(event_bus: EventBus) -> None:
    """SQLite source auto-detects daily table schema."""
    source = SQLiteDataSource("sqlite", {"db_path": str(DAILY_DB)})
    source.set_event_bus(event_bus)
    source.on_init()

    assert source.table_name == "daily"
    assert source.symbol_col == "ts_code"
    assert source.date_col == "trade_date"
    assert source.volume_col == "vol"
    assert source._data_type == "daily"
    source.on_stop()
