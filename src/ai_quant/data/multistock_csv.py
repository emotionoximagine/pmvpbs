# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Multi-stock CSV data source for simultaneous backtesting across symbols.

Publishes daily bars for N symbols in lock-step: on each date, all available
symbols publish their bar before moving to the next date.  This ensures the
portfolio gets a consistent snapshot each trading day.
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
from ai_quant.core.models import Bar
from ai_quant.data.base import DataSource


class MultiStockCSVDataSource(DataSource):
    """CSV data source for simultaneous multi-symbol backtesting.

    Configuration Parameters:
        csv_path: Path to wide-format CSV (date + symbol columns)
        symbols: List of symbol strings (e.g. ["000001.SZ", "000002.SZ"])
        split: "train", "val", or "test" (default: "test")
        year: Optional year filter (e.g. 2025)
        seq_len: Sequence length for split border padding (default: 96)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        super().__init__(name, config)
        self.csv_path = Path(self.config.get("csv_path", ""))
        self.symbols: list[str] = self.config.get("symbols", [])
        self.split = self.config.get("split", "test")
        self.year: int | None = self.config.get("year")
        self.start_date: str | None = self.config.get("start_date")
        self.end_date: str | None = self.config.get("end_date")
        self.seq_len = int(self.config.get("seq_len", 96))
        self._prices_df: pd.DataFrame | None = None

    def on_init(self) -> None:
        if not self.csv_path.exists():
            raise DataError(f"CSV not found: {self.csv_path}", source=str(self.csv_path))

        df = pd.read_csv(self.csv_path)
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)

        # Split boundaries (same logic as T3Time)
        split_map = {"train": 0, "val": 1, "test": 2}
        if self.split not in split_map:
            raise DataError(f"Invalid split: {self.split}")

        num_total = len(df)
        num_train = int(num_total * 0.7)
        num_test = int(num_total * 0.2)
        border1s = [0, num_train - self.seq_len, num_total - num_test - self.seq_len]
        border2s = [num_train, num_train + (num_total - num_train - num_test), num_total]
        idx = split_map[self.split]
        border1, border2 = border1s[idx], border2s[idx]

        subset = df.iloc[border1:border2].copy()

        if self.year is not None:
            subset = subset[subset["date"].dt.year == int(self.year)].copy()

        if self.start_date is not None:
            from datetime import datetime as dt
            start = pd.to_datetime(self.start_date)
            subset = subset[subset["date"] >= start]

        if self.end_date is not None:
            from datetime import datetime as dt
            end = pd.to_datetime(self.end_date)
            subset = subset[subset["date"] <= end]

        # Keep only requested symbols
        cols = ["date"] + [s for s in self.symbols if s in subset.columns]
        subset = subset[cols].copy()

        missing = [s for s in self.symbols if s not in df.columns]
        if missing:
            raise DataError(f"Symbols not in CSV: {missing}", source=str(self.csv_path))

        # Forward-fill then backward-fill price gaps (stop-trading days)
        subset = subset.sort_values("date").reset_index(drop=True)
        for sym in self.symbols:
            subset[sym] = pd.to_numeric(subset[sym], errors="coerce")
        subset = subset.ffill().bfill()

        self._prices_df = subset
        self.logger.info(
            f"MultiStock loaded: {len(self.symbols)} symbols, "
            f"{len(subset)} dates from {subset['date'].min().date()} to {subset['date'].max().date()}"
        )

    def load(self) -> None:
        if self._prices_df is None:
            raise DataError("Not initialized. Call on_init() first.")

        df = self._prices_df
        symbols = self.symbols
        bars_published = 0

        for _, row in df.iterrows():
            ts_raw = row["date"]
            ts = ts_raw.to_pydatetime() if not isinstance(ts_raw, datetime) else ts_raw

            for sym in symbols:
                price = float(row[sym])
                if price <= 0:
                    continue

                bar = Bar(
                    timestamp=ts,
                    symbol=sym,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=0.0,
                )
                self.event_bus.publish(create_bar_event(bar))
                bars_published += 1

        self.event_bus.publish(create_backtest_end_event(0.0, 0, bars_published))


__all__ = ["MultiStockCSVDataSource"]
