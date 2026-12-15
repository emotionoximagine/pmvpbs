# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""CSV data source for loading historical market data.

Loads OHLCV bar data from CSV files, supporting multiple formats
through column name detection.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from ai_quant.core.events import (
    create_backtest_end_event,
    create_bar_event,
)
from ai_quant.core.exceptions import DataError
from ai_quant.data.base import DataSource


class CSVDataSource(DataSource):
    """CSV data source for historical market data.

    Loads OHLCV data from CSV files with flexible column name handling.
    Supports common column naming conventions (timestamp, date, time, etc.)

    Configuration Parameters:
        file_path: Path to CSV file (required)
        symbol: Instrument symbol (optional, can be inferred from filename)
        timestamp_column: Name of timestamp column (default: auto-detect)
        datetime_format: strftime format for parsing timestamps
        timezone: Timezone for timestamps (default: UTC)

    Example CSV format:
        timestamp,open,high,low,close,volume
        2024-01-01 09:30:00,100.0,101.0,99.5,100.5,1000000
    """

    COLUMN_MAPPINGS = {
        "timestamp": ["timestamp", "date", "datetime", "time", "bar_time"],
        "symbol": ["symbol", "ticker", "instrument"],
        "open": ["open", "o"],
        "high": ["high", "h"],
        "low": ["low", "l"],
        "close": ["close", "c"],
        "volume": ["volume", "vol", "v"],
    }

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize CSV data source.

        Args:
            name: Data source name
            config: Configuration with file_path, symbol, etc.
        """
        super().__init__(name, config)
        self.file_path = Path(self.config.get("file_path", ""))
        self.symbol = self.config.get("symbol", self._infer_symbol())
        self.timestamp_column = self.config.get("timestamp_column", None)
        self.datetime_format = self.config.get("datetime_format", None)
        self._df: pd.DataFrame | None = None

    def _infer_symbol(self) -> str:
        """Infer symbol from filename."""
        if not self.file_path:
            return "UNKNOWN"
        return self.file_path.stem.upper()

    def on_init(self) -> None:
        """Load CSV data into memory."""
        if not self.file_path.exists():
            raise DataError(
                f"CSV file not found: {self.file_path}",
                source=str(self.file_path),
            )

        try:
            self._df = pd.read_csv(self.file_path)
            self._validate_and_normalize_columns()
        except Exception as e:
            raise DataError(
                f"Failed to load CSV: {e}",
                source=str(self.file_path),
            ) from e

    def _validate_and_normalize_columns(self) -> None:
        """Validate required columns and normalize column names."""
        if self._df is None:
            return

        df_columns = {c.lower().strip(): c for c in self._df.columns}
        self._column_map: dict[str, str] = {}

        for target, aliases in self.COLUMN_MAPPINGS.items():
            for alias in aliases:
                if alias in df_columns:
                    self._column_map[target] = df_columns[alias]
                    break

        required = ["open", "high", "low", "close"]
        missing = [c for c in required if c not in self._column_map]
        if missing:
            raise DataError(
                f"Missing required columns: {missing}",
                source=str(self.file_path),
            )

    def load(self) -> None:
        """Publish bar events from loaded CSV data."""
        if self._df is None:
            raise DataError("CSV not loaded. Call on_init() first.")

        bars_published = 0
        for _, row in self._df.iterrows():
            ts = self._parse_timestamp(row)
            bar = Bar(
                timestamp=ts,
                symbol=self.symbol,
                open=float(row[self._column_map["open"]]),
                high=float(row[self._column_map["high"]]),
                low=float(row[self._column_map["low"]]),
                close=float(row[self._column_map["close"]]),
                volume=float(row.get(self._column_map.get("volume", ""), 0.0)),
            )

            self.event_bus.publish(create_bar_event(bar))
            bars_published += 1

        end_event = create_backtest_end_event(
            final_equity=0.0,
            total_trades=0,
            duration_bars=bars_published,
        )
        self.event_bus.publish(end_event)

    def _parse_timestamp(self, row: pd.Series) -> datetime:
        """Parse timestamp from row."""
        col = self._column_map.get("timestamp", "timestamp")
        value = row[col]

        if isinstance(value, str):
            return pd.to_datetime(value, format=self.datetime_format)
        elif isinstance(value, datetime):
            return value
        elif hasattr(value, "to_pydatetime"):
            return value.to_pydatetime()
        else:
            return pd.to_datetime(value)


from ai_quant.core.models import Bar


__all__ = [
    "CSVDataSource",
]
