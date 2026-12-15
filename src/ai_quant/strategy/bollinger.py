# free signals: https://194-242-56-10.sslip.io/m/gh
"""Bollinger Bands strategy implementation.

A mean-reversion strategy that generates signals based on price
interaction with Bollinger Bands, buying at lower bands and selling at upper bands.

Supports simultaneous multi-symbol backtesting: each symbol maintains
independent price buffers and position tracking.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from math import sqrt

from ai_quant.core.models import Bar, Direction
from ai_quant.strategy.base import Strategy


@dataclass
class _SymbolState:
    """Per-symbol price buffer and position state."""

    prices: deque[float] = field(default_factory=lambda: deque())
    position_open: bool = False
    entry_bar_index: int = 0


class BollingerStrategy(Strategy):
    """Bollinger Bands Strategy.

    Generates trading signals based on price interaction with Bollinger Bands:
    - Price touches lower band: Generate LONG signal
    - Price touches upper band: Generate CLOSE signal

    Configuration Parameters:
        period: Period for SMA and std calculation (default: 20)
        std_mult: Standard deviation multiplier (default: 2.0)

    Signal Rules:
        - Price <= lower band -> LONG(1.0)
        - Price >= upper band -> CLOSE(1.0)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize Bollinger Bands strategy.

        Args:
            name: Strategy name
            config: Configuration with period, std_mult
        """
        super().__init__(name, config)
        self.period = int(self.config.get("period", 20))
        self.std_mult = float(self.config.get("std_mult", 2.0))
        self.max_holding_days = int(self.config.get("max_holding_days", 20))
        self._states: dict[str, _SymbolState] = {}
        self._bar_index: int = 0
        self._last_bar_timestamp = None

    def _get_state(self, symbol: str) -> _SymbolState:
        if symbol not in self._states:
            self._states[symbol] = _SymbolState(prices=deque(maxlen=self.period))
        return self._states[symbol]

    def on_bar(self, bar: Bar) -> None:
        """Process bar and check for Bollinger Band signals."""
        self._current_bar = bar
        state = self._get_state(bar.symbol)

        if bar.timestamp != self._last_bar_timestamp:
            self._last_bar_timestamp = bar.timestamp
            self._bar_index += 1

        state.prices.append(bar.close)

        if len(state.prices) < self.period:
            return

        middle, upper, lower = self._calculate_bands(state.prices)
        self._check_signals(bar, upper, lower, middle, state)

    def _calculate_bands(self, prices: deque[float]) -> tuple[float, float, float]:
        """Calculate Bollinger Bands.

        Returns:
            Tuple of (middle_band, upper_band, lower_band)
        """
        price_list = list(prices)
        middle = sum(price_list) / len(price_list)

        variance = sum((p - middle) ** 2 for p in price_list) / len(price_list)
        std_dev = sqrt(variance)

        upper = middle + (self.std_mult * std_dev)
        lower = middle - (self.std_mult * std_dev)

        return middle, upper, lower

    def _check_signals(
        self,
        bar: Bar,
        upper: float,
        lower: float,
        middle: float,
        state: _SymbolState,
    ) -> None:
        """Check price position relative to bands and emit signals."""
        price = bar.close

        if price <= lower and not state.position_open:
            self.emit_signal(
                direction=Direction.LONG,
                strength=1.0,
                metadata={
                    "price": price,
                    "lower_band": lower,
                    "middle_band": middle,
                    "upper_band": upper,
                    "band_position": (price - lower) / (upper - lower) if upper != lower else 0.5,
                },
            )
            state.position_open = True
            state.entry_bar_index = self._bar_index

        elif price >= upper and state.position_open:
            self.emit_signal(
                direction=Direction.CLOSE,
                strength=1.0,
                metadata={
                    "price": price,
                    "lower_band": lower,
                    "middle_band": middle,
                    "upper_band": upper,
                },
            )
            state.position_open = False

        # Time stop: force close if held too long without hitting upper band
        elif state.position_open:
            bars_held = self._bar_index - state.entry_bar_index
            if bars_held >= self.max_holding_days and price < upper:
                self.emit_signal(
                    direction=Direction.CLOSE,
                    strength=0.5,
                    metadata={
                        "price": price,
                        "condition": "time_stop",
                        "bars_held": bars_held,
                        "max_holding_days": self.max_holding_days,
                    },
                )
                state.position_open = False

    def get_indicators(self, symbol: str | None = None) -> dict:
        """Get current indicator values.

        Returns:
            Dictionary with band values and position for all symbols,
            or for a specific symbol if `symbol` is provided.
        """
        if symbol is not None:
            state = self._states.get(symbol)
            if state is None or len(state.prices) < self.period:
                return {
                    "middle_band": None,
                    "upper_band": None,
                    "lower_band": None,
                }
            middle, upper, lower = self._calculate_bands(state.prices)
            return {
                "middle_band": middle,
                "upper_band": upper,
                "lower_band": lower,
            }
        # Backward-compat: return first available symbol's indicators
        if not self._states:
            return {}
        first = next(iter(self._states.values()))
        if len(first.prices) < self.period:
            return {
                "middle_band": None,
                "upper_band": None,
                "lower_band": None,
            }
        middle, upper, lower = self._calculate_bands(first.prices)
        return {
            "middle_band": middle,
            "upper_band": upper,
            "lower_band": lower,
        }


__all__ = [
    "BollingerStrategy",
]
