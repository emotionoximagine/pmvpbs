"""RSI (Relative Strength Index) strategy implementation.

A mean-reversion strategy that generates signals based on RSI levels,
buying when oversold and selling/closing when overbought.

Supports simultaneous multi-symbol backtesting: each symbol maintains
independent RSI buffers and position tracking.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from ai_quant.core.models import Bar, Direction
from ai_quant.strategy.base import Strategy


@dataclass
class _SymbolState:
    """Per-symbol RSI and position state."""

    gains: deque[float] = field(default_factory=deque)
    losses: deque[float] = field(default_factory=deque)
    last_close: float | None = None
    position_open: bool = False
    entry_bar_index: int = 0


class RSIStrategy(Strategy):
    """RSI (Relative Strength Index) Strategy.

    Generates trading signals based on RSI indicator levels:
    - RSI below oversold threshold: Generate LONG signal
    - RSI above overbought threshold: Generate CLOSE signal

    Configuration Parameters:
        period: RSI period (default: 14)
        oversold: Oversold threshold (default: 30)
        overbought: Overbought threshold (default: 70)

    Signal Rules:
        - RSI < oversold -> LONG(1.0)
        - RSI > overbought -> CLOSE(1.0)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize RSI strategy.

        Args:
            name: Strategy name
            config: Configuration with period, oversold, overbought
        """
        super().__init__(name, config)
        self.period = int(self.config.get("period", 14))
        self.oversold = float(self.config.get("oversold", 30.0))
        self.overbought = float(self.config.get("overbought", 70.0))
        self.max_holding_days = int(self.config.get("max_holding_days", 30))
        self._states: dict[str, _SymbolState] = {}
        self._bar_index: int = 0
        self._last_bar_timestamp = None

    def _get_state(self, symbol: str) -> _SymbolState:
        if symbol not in self._states:
            self._states[symbol] = _SymbolState(
                gains=deque(maxlen=self.period),
                losses=deque(maxlen=self.period),
            )
        return self._states[symbol]

    def on_bar(self, bar: Bar) -> None:
        """Process bar and check for RSI signals."""
        self._current_bar = bar
        state = self._get_state(bar.symbol)

        if bar.timestamp != self._last_bar_timestamp:
            self._last_bar_timestamp = bar.timestamp
            self._bar_index += 1

        if state.last_close is not None:
            change = bar.close - state.last_close
            state.gains.append(max(change, 0.0))
            state.losses.append(max(-change, 0.0))

        state.last_close = bar.close

        if len(state.gains) < self.period:
            return

        rsi = self._calculate_rsi(state)
        self._check_signals(rsi, bar, state)

    def _calculate_rsi(self, state: _SymbolState) -> float:
        """Calculate current RSI value.

        Returns:
            RSI value between 0 and 100
        """
        avg_gain = sum(state.gains) / self.period
        avg_loss = sum(state.losses) / self.period

        if avg_loss == 0:
            return 100.0

        rs = avg_gain / avg_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))
        return rsi

    def _check_signals(self, rsi: float, bar: Bar, state: _SymbolState) -> None:
        """Check RSI levels and emit signals."""
        if rsi < self.oversold and not state.position_open:
            self.emit_signal(
                direction=Direction.LONG,
                strength=1.0,
                metadata={
                    "rsi": rsi,
                    "threshold": self.oversold,
                    "condition": "oversold",
                },
            )
            state.position_open = True
            state.entry_bar_index = self._bar_index

        elif rsi > self.overbought and state.position_open:
            self.emit_signal(
                direction=Direction.CLOSE,
                strength=1.0,
                metadata={
                    "rsi": rsi,
                    "threshold": self.overbought,
                    "condition": "overbought",
                },
            )
            state.position_open = False

        # Time stop: force close if held too long without hitting TP
        elif state.position_open:
            bars_held = self._bar_index - state.entry_bar_index
            if bars_held >= self.max_holding_days and rsi < self.overbought:
                self.emit_signal(
                    direction=Direction.CLOSE,
                    strength=0.5,
                    metadata={
                        "rsi": rsi,
                        "condition": "time_stop",
                        "bars_held": bars_held,
                        "max_holding_days": self.max_holding_days,
                    },
                )
                state.position_open = False

    def get_indicators(self, symbol: str | None = None) -> dict:
        """Get current indicator values.

        Returns:
            Dictionary with rsi value
        """
        if symbol is None:
            return {}
        state = self._states.get(symbol)
        if state is None or len(state.gains) < self.period:
            return {"rsi": 0.0}
        return {"rsi": self._calculate_rsi(state)}


__all__ = [
    "RSIStrategy",
]
