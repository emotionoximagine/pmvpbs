# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Moving Average Cross strategy — per-symbol state.

Supports simultaneous multi-symbol backtesting: each symbol maintains
independent MA buffers and position tracking.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from ai_quant.core.models import Bar, Direction
from ai_quant.strategy.base import Strategy


@dataclass
class _SymbolState:
    """Per-symbol MA and position state."""

    fast_buf: list[float] = field(default_factory=list)
    slow_buf: list[float] = field(default_factory=list)
    last_fast_ma: float | None = None
    last_slow_ma: float | None = None
    position_open: bool = False
    entry_bar_index: int = 0


class MACrossStrategy(Strategy):
    """Moving Average Crossover Strategy (per-symbol state).

    Generates trading signals based on the crossover of two moving averages:
    - Golden Cross (fast MA crosses above slow MA): Generate LONG signal
    - Death Cross (fast MA crosses below slow MA): Generate CLOSE signal

    Configuration Parameters:
        fast_period: Period for fast MA (default: 5)
        slow_period: Period for slow MA (default: 20)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        super().__init__(name, config)
        self.fast_period = int(self.config.get("fast_period", 5))
        self.slow_period = int(self.config.get("slow_period", 20))
        self.max_holding_days = int(self.config.get("max_holding_days", 20))
        self._states: dict[str, _SymbolState] = defaultdict(_SymbolState)
        self._bar_index: int = 0
        self._last_bar_timestamp = None

    def on_init(self) -> None:
        if self.fast_period >= self.slow_period:
            raise ValueError(
                f"fast_period ({self.fast_period}) must be less than "
                f"slow_period ({self.slow_period})"
            )

    def on_bar(self, bar: Bar) -> None:
        self._current_bar = bar
        sym = bar.symbol
        state = self._states[sym]

        if bar.timestamp != self._last_bar_timestamp:
            self._last_bar_timestamp = bar.timestamp
            self._bar_index += 1

        # Warm up buffers
        state.fast_buf.append(bar.close)
        state.slow_buf.append(bar.close)
        if len(state.fast_buf) > self.fast_period:
            state.fast_buf.pop(0)
        if len(state.slow_buf) > self.slow_period:
            state.slow_buf.pop(0)

        if len(state.slow_buf) < self.slow_period:
            return  # Not enough data yet

        fast_ma = sum(state.fast_buf) / len(state.fast_buf)
        slow_ma = sum(state.slow_buf) / len(state.slow_buf)

        if state.last_fast_ma is not None and state.last_slow_ma is not None:
            golden = state.last_fast_ma <= state.last_slow_ma and fast_ma > slow_ma
            death = state.last_fast_ma >= state.last_slow_ma and fast_ma < slow_ma

            if golden and not state.position_open:
                self.emit_signal(
                    direction=Direction.LONG,
                    strength=1.0,
                    metadata={
                        "fast_ma": fast_ma,
                        "slow_ma": slow_ma,
                        "spread": fast_ma - slow_ma,
                    },
                )
                state.position_open = True
                state.entry_bar_index = self._bar_index

            elif death and state.position_open:
                self.emit_signal(
                    direction=Direction.CLOSE,
                    strength=1.0,
                    metadata={
                        "fast_ma": fast_ma,
                        "slow_ma": slow_ma,
                    },
                )
                state.position_open = False

            # Time stop: force close if held too long without death cross
            elif state.position_open:
                bars_held = self._bar_index - state.entry_bar_index
                if bars_held >= self.max_holding_days and fast_ma >= slow_ma:
                    self.emit_signal(
                        direction=Direction.CLOSE,
                        strength=0.5,
                        metadata={
                            "fast_ma": fast_ma,
                            "slow_ma": slow_ma,
                            "condition": "time_stop",
                            "bars_held": bars_held,
                            "max_holding_days": self.max_holding_days,
                        },
                    )
                    state.position_open = False

        state.last_fast_ma = fast_ma
        state.last_slow_ma = slow_ma

    def get_indicators(self, symbol: str | None = None) -> dict:
        """Get current MA values for a symbol."""
        if symbol is None:
            return {}
        state = self._states.get(symbol)
        if state is None or len(state.slow_buf) < self.slow_period:
            return {"fast_ma": None, "slow_ma": None, "spread": None}
        fast = sum(state.fast_buf) / len(state.fast_buf)
        slow = sum(state.slow_buf) / len(state.slow_buf)
        return {"fast_ma": fast, "slow_ma": slow, "spread": fast - slow}


__all__ = ["MACrossStrategy"]
