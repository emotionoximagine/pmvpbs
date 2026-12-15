# free signals: https://194-242-56-10.sslip.io/m/gh
"""SQLite data source for loading historical market data."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from ai_quant.core.events import (
    create_backtest_end_event,
    create_bar_event,
)
from ai_quant.core.exceptions import DataError
from ai_quant.core.models import Bar
from ai_quant.data.base import DataSource


class SQLiteDataSource(DataSource):
    """SQLite data source for daily and minute stock data.

    Supports databases under ``./data`` with tables:
    - ``daily``: ts_code, trade_date, open, high, low, close, vol
    - ``stocks``: code, date, time, open, high, low, close, volume

    Configuration Parameters:
        db_path: Path to SQLite database file (required)
        table_name: Table name (default: auto-detect)
        symbol: Filter by symbol (optional, null = all symbols)
    """

    _SYMBOL_COLS = ("ts_code", "code", "symbol", "ticker")
    _DATE_COLS = ("trade_date", "date", "datetime")
    _VOLUME_COLS = ("vol", "volume")

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize SQLite data source."""
        super().__init__(name, config)
        db_path = self.config.get("db_path", "")
        self.db_path = Path(db_path).expanduser()
        self.table_name: str | None = self.config.get("table_name")
        self.symbol_filter: str | None = self.config.get("symbol")
        self.symbol_col = "ts_code"
        self.date_col = "trade_date"
        self.time_col = "time"
        self.open_col = "open"
        self.high_col = "high"
        self.low_col = "low"
        self.close_col = "close"
        self.volume_col = "vol"
        self._data_type = "daily"
        self._conn: sqlite3.Connection | None = None

    def on_init(self) -> None:
        """Open database and detect schema."""
        if not self.db_path.exists():
            raise DataError(
                f"Database file not found: {self.db_path}",
                source=str(self.db_path),
            )
        try:
            self._conn = sqlite3.connect(str(self.db_path))
            self._resolve_table_and_columns()
        except DataError:
            raise
        except Exception as e:
            raise DataError(
                f"Failed to connect to database: {e}",
                source=str(self.db_path),
            ) from e

    def on_stop(self) -> None:
        """Close database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None

    def _resolve_table_and_columns(self) -> None:
        """Detect table name and column mapping from schema."""
        if self._conn is None:
            return

        cursor = self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        if not tables:
            raise DataError("No tables found in database", source=str(self.db_path))

        if self.table_name is None:
            if "daily" in tables:
                self.table_name = "daily"
            elif "stocks" in tables:
                self.table_name = "stocks"
            else:
                self.table_name = tables[0]

        col_rows = self._conn.execute(f"PRAGMA table_info({self.table_name})").fetchall()
        columns = {row[1] for row in col_rows}

        self.symbol_col = self._pick_column(columns, self._SYMBOL_COLS, "symbol")
        self.date_col = self._pick_column(columns, self._DATE_COLS, "date")
        self.volume_col = self._pick_column(columns, self._VOLUME_COLS, "volume")
        self._data_type = "minute" if "time" in columns else "daily"

    @staticmethod
    def _pick_column(columns: set[str], candidates: tuple[str, ...], fallback: str) -> str:
        """Pick the first matching column name."""
        for candidate in candidates:
            if candidate in columns:
                return candidate
        return fallback

    def load(self) -> None:
        """Publish bar events grouped by date."""
        if self._conn is None or self.table_name is None:
            raise DataError("Database not connected. Call on_init() first.")

        query, params = self._build_query()
        bars_published = 0

        try:
            rows = list(self._conn.execute(query, params))
            if not rows:
                self.event_bus.publish(create_backtest_end_event(0.0, 0, 0))
                return

            grouped: dict[str, list[tuple[Any, ...]]] = defaultdict(list)
            for row in rows:
                grouped[str(row[1])].append(row)

            for date_key in sorted(grouped.keys()):
                for row in grouped[date_key]:
                    bar = self._row_to_bar(row)
                    self.event_bus.publish(create_bar_event(bar))
                    bars_published += 1
        except DataError:
            raise
        except Exception as e:
            raise DataError(f"Failed to query data: {e}") from e

        self.event_bus.publish(create_backtest_end_event(0.0, 0, bars_published))

    def _build_query(self) -> tuple[str, list[str]]:
        """Build SQL query with optional symbol filter."""
        columns = [
            self.symbol_col,
            self.date_col,
            self.open_col,
            self.high_col,
            self.low_col,
            self.close_col,
        ]
        if self._data_type == "minute":
            columns.append(self.time_col)
        columns.append(self.volume_col)

        query = f"SELECT {', '.join(columns)} FROM {self.table_name}"
        params: list[str] = []
        if self.symbol_filter:
            query += f" WHERE {self.symbol_col} = ?"
            params.append(self.symbol_filter)

        if self._data_type == "daily":
            query += f" ORDER BY {self.date_col}, {self.symbol_col}"
        else:
            query += f" ORDER BY {self.date_col}, {self.time_col}, {self.symbol_col}"
        return query, params

    def _row_to_bar(self, row: tuple[Any, ...]) -> Bar:
        """Convert a database row to a Bar."""
        symbol = str(row[0])
        date_val = row[1]
        open_price = float(row[2])
        high = float(row[3])
        low = float(row[4])
        close = float(row[5])
        time_val = row[6] if self._data_type == "minute" else None
        volume = float(row[-1])
        timestamp = self._parse_timestamp(date_val, time_val)

        return Bar(
            timestamp=timestamp,
            symbol=symbol,
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=volume,
        )

    def _parse_timestamp(self, date_val: Any, time_val: Any | None = None) -> datetime:
        """Parse timestamp from date and optional time values."""
        date_str = str(date_val)
        if self._data_type == "minute" and time_val is not None:
            return datetime.strptime(f"{date_str} {time_val}", "%Y-%m-%d %H:%M")
        if len(date_str) == 8 and date_str.isdigit():
            return datetime.strptime(date_str, "%Y%m%d")
        return datetime.strptime(date_str[:10], "%Y-%m-%d")


__all__ = ["SQLiteDataSource"]
