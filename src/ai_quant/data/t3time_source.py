"""T3Time CSV data source for multivariate HS300 backtests."""

from __future__ import annotations

from collections import defaultdict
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


class T3TimeCSVDataSource(DataSource):
    """CSV data source aligned with T3Time embedding windows.

    Publishes daily bars for one or more target symbols within the chosen
    split.  When ``symbols`` is a list the source emits a ``BarEvent`` per
    symbol per timestamp (sorted by symbol so the event order is stable).
    Prefer real close prices from ``price_csv_path`` when the feature CSV
    stores amounts instead of prices.

    Configuration Parameters:
        csv_path: Path to HS300 multivariate CSV (date alignment)
        price_csv_path: Optional CSV with real close prices
        split: Data split (train, val, test)
        year: Optional year filter (e.g. 2025)
        symbols: Single symbol string or list of symbols like 000001.SZ
        seq_len: Sequence length for split borders (default: 96)
        pred_len: Prediction length for split borders (default: 96)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize T3Time CSV data source."""
        super().__init__(name, config)
        self.csv_path = Path(self.config.get("csv_path", ""))
        price_path = self.config.get("price_csv_path")
        self.price_csv_path = Path(price_path) if price_path else None
        self.split = self.config.get("split", "test")
        self.year = self.config.get("year")
        raw_symbols = self.config.get("symbols", self.config.get("target_symbol", "000001.SZ"))
        self.symbols: list[str] = raw_symbols if isinstance(raw_symbols, list) else [raw_symbols]
        self.seq_len = int(self.config.get("seq_len", 96))
        self.pred_len = int(self.config.get("pred_len", 96))
        self._rows: pd.DataFrame | None = None
        self._prices: dict[str, dict[pd.Timestamp, float]] = defaultdict(dict)

    def on_init(self) -> None:
        """Load CSV dates and resolve trading prices."""
        if not self.csv_path.exists():
            raise DataError(f"CSV file not found: {self.csv_path}", source=str(self.csv_path))

        df = pd.read_csv(self.csv_path)
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)

        split_map = {"train": 0, "val": 1, "test": 2}
        if self.split not in split_map:
            raise DataError(f"Invalid split: {self.split}")

        num_total = len(df)
        num_train = int(num_total * 0.7)
        num_test = int(num_total * 0.2)
        border1s = [0, num_train - self.seq_len, num_total - num_test - self.seq_len]
        border2s = [num_train, num_train + (num_total - num_train - num_test), num_total]
        split_idx = split_map[self.split]
        border1 = border1s[split_idx]
        border2 = border2s[split_idx]

        subset = df.iloc[border1:border2].copy()
        if self.year is not None:
            subset = subset[subset["date"].dt.year == int(self.year)]

        if subset.empty:
            raise DataError(
                f"No rows for split={self.split} year={self.year}",
                source=str(self.csv_path),
            )

        self._prices = self._load_prices(df.columns, subset)
        self._rows = subset
        self.symbol = self.symbols[0] if len(self.symbols) == 1 else ",".join(self.symbols)

    def _load_prices(
        self,
        columns: pd.Index,
        subset: pd.DataFrame,
    ) -> dict[str, dict[pd.Timestamp, float]]:
        """Load close prices for all configured symbols."""
        if self.price_csv_path and self.price_csv_path.exists():
            price_df = pd.read_csv(self.price_csv_path)
            price_df["date"] = pd.to_datetime(price_df["date"])
            result: dict[str, dict[pd.Timestamp, float]] = defaultdict(dict)
            for symbol in self.symbols:
                if symbol not in price_df.columns:
                    raise DataError(
                        f"Symbol {symbol} not found in price CSV",
                        source=str(self.price_csv_path),
                    )
                for _, row in price_df.iterrows():
                    ts = pd.Timestamp(row["date"])
                    val = float(row[symbol])
                    if val > 0:
                        result[symbol][ts] = val
            return result

        result: dict[str, dict[pd.Timestamp, float]] = defaultdict(dict)
        for symbol in self.symbols:
            for col in (symbol, f"close_{symbol}"):
                if col in columns:
                    for _, row in subset.iterrows():
                        ts = pd.Timestamp(row["date"])
                        val = float(row[col])
                        if val > 0:
                            result[symbol][ts] = val
                    break
            else:
                amount_col = f"amount_{symbol}"
                if amount_col in columns:
                    values = subset[amount_col].astype(float)
                    scale = values.median() / 10.0 if values.median() > 0 else 1.0
                    for _, row in subset.iterrows():
                        ts = pd.Timestamp(row["date"])
                        val = float(row[amount_col])
                        if val > 0:
                            result[symbol][ts] = val / scale
                else:
                    raise DataError(
                        f"Symbol price not found for {symbol}",
                        source=str(self.csv_path),
                    )
        return result

    def load(self) -> None:
        """Publish daily bars for all configured symbols."""
        if self._rows is None:
            raise DataError("CSV not loaded. Call on_init() first.")

        bars_published = 0
        for _, row in self._rows.iterrows():
            ts = pd.Timestamp(row["date"])
            for symbol in self.symbols:
                prices = self._prices.get(symbol, {})
                price = prices.get(ts)
                if price is None or price <= 0:
                    continue

                bar = Bar(
                    timestamp=ts.to_pydatetime() if not isinstance(ts, datetime) else ts,
                    symbol=symbol,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=0.0,
                )
                self.event_bus.publish(create_bar_event(bar))
                bars_published += 1

        self.event_bus.publish(create_backtest_end_event(0.0, 0, bars_published))


__all__ = ["T3TimeCSVDataSource"]
