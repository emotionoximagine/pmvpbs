# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""FullRiskManager — production-grade six-dimension risk engine.

Implements all risk dimensions defined in RiskManagerFullConfig and publishes
RISK events to the event bus for audit trails and alerting.

Architecture:
    Signal (strategy) → PreTrade checks → on_signal() → emit_order()
    Bar (market data)  → Stop/Trail/CB checks → on_bar()     → emit_order()
    Fill (execution)   → Anomaly checks       → on_fill()    → emit_order()
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any

import numpy as np

from ai_quant.core.models import (
    Bar,
    Direction,
    Fill,
    Position,
    Signal,
)
from ai_quant.risk.base import RiskManager


class FullRiskManager(RiskManager):
    """Production-grade risk manager with six-dimension controls.

    Uses RiskManagerFullConfig (six layers):
        1. Pre-trade  — sizing, limits, liquidity, filters
        2. Stop/profit — stop-loss (fixed/ATR), take-profit, trailing, time
        3. CircuitBreaker — daily/weekly/monthly loss + drawdown + kill switch
        4. Portfolio  — exposure, concentration, correlation, factor, VaR
        5. Anomaly    — trade, PnL, execution
        6. Alerting   — multi-level, multi-channel
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        super().__init__(name, config)
        self.cfg = config or {}

        # RiskEvent audit log collected during the run (fed to risk report)
        self.risk_events: list[dict[str, Any]] = []

        # ── Signal-block counters (for anomaly detection) ──────────────────
        self._signals_today: int = 0
        self._orders_today: int = 0
        self._cancel_count: int = 0
        self._cancel_total: int = 0

        # ── Position tracking ───────────────────────────────────────────────
        self._entry_prices: dict[str, float] = {}
        self._stop_losses: dict[str, float] = {}
        self._take_profits: dict[str, float] = {}
        self._trail_high: dict[str, float] = {}  # for trailing stop
        self._trail_low: dict[str, float] = {}  # for short trailing stop
        self._entry_bar_index: dict[str, int] = {}  # bars held per symbol

        # ── Equity tracking ─────────────────────────────────────────────────
        self._peak_equity: float = 0.0
        self._initial_capital: float = 0.0
        self._bar_index: int = 0
        self._last_bar_timestamp: datetime | None = None  # deduplicate bar_index per timestamp
        # Daily equity snapshots: date → equity value (for calendar-day CB)
        self._daily_equity: dict[date, float] = {}
        self._last_daily_equity: float = 0.0
        # Rolling equity list for VaR / anomaly
        self._equity_history: list[float] = []
        self._seen_trades: set[tuple] = set()
        self._consecutive_losses: int = 0
        self._consecutive_wins: int = 0

        # ── Circuit breaker state ──────────────────────────────────────────
        self._pause_until_bar: int = 0  # pause trading until this bar index
        self._cooldown_until: date | None = None
        self._kill_switched: bool = False
        self._dd_paused: bool = False  # drawdown CB triggered — stay paused until recovered

        # ── Price context ──────────────────────────────────────────────────
        self._current_bar: Bar | None = None
        self._current_timestamp: datetime | None = None
        # Rolling ATR (simple EMA variant)
        self._atr_cache: dict[str, float] = {}
        self._high_history: dict[str, list[float]] = defaultdict(list)
        self._low_history: dict[str, list[float]] = defaultdict(list)
        self._close_history: dict[str, list[float]] = defaultdict(list)

        # ── Anomaly state ─────────────────────────────────────────────────
        self._pnl_streak: list[bool] = []  # True=win, False=loss per closed trade

        # ── Helpers ───────────────────────────────────────────────────────
        self._R = self._risk_event  # shorthand

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_init(self) -> None:
        self._initial_capital = self.get_portfolio().get_equity()
        self._peak_equity = self._initial_capital

    def on_start(self) -> None:
        pass

    def on_stop(self) -> None:
        self._log(
            "info",
            "backtest_end",
            "Backtest ended",
            {
                "final_equity": self.get_portfolio().get_equity(),
                "peak_equity": self._peak_equity,
            },
        )

    # ------------------------------------------------------------------
    # Signal → PreTrade checks (emit_order or reject)
    # ------------------------------------------------------------------

    def on_signal(self, signal: Signal) -> None:
        self._current_timestamp = signal.timestamp
        self._current_symbol = signal.symbol

        if self._kill_switched:
            self._R("alert", "kill_switch", f"Kill switch active — rejecting {signal}")
            return

        if self._bar_index < self._pause_until_bar:
            self._R(
                "warning",
                "circuit_breaker_pause",
                f"Circuit breaker pause — rejecting signal for {signal.symbol}",
            )
            return

        self._signals_today += 1

        # ── 1. Pre-trade: blacklist / whitelist filters ─────────────────
        if not self._check_filters(signal):
            return

        # ── 1. Pre-trade: position limit ────────────────────────────────
        if not self._check_position_limits(signal):
            return

        # ── 1. Pre-trade: cash reserve check ────────────────────────────
        if not self._check_cash_reserve():
            return

        position = self.get_portfolio().get_position(signal.symbol)
        price = self._get_price_or_estimate(signal.symbol)

        # ── CLOSE ──────────────────────────────────────────────────────
        if signal.direction == Direction.CLOSE:
            self._handle_close(signal, position, price)
            return

        # ── LONG / SHORT ───────────────────────────────────────────────
        self._handle_open(signal, position, price)

    # ------------------------------------------------------------------
    # Bar → Stop/Profit + CB + Portfolio + Anomaly checks
    # ------------------------------------------------------------------

    def on_bar(self, bar: Bar) -> None:
        self._current_bar = bar
        self._current_timestamp = bar.timestamp
        self._current_symbol = bar.symbol

        # Deduplicate: one bar-index increment per timestamp (multi-stock).
        if bar.timestamp != self._last_bar_timestamp:
            self._last_bar_timestamp = bar.timestamp
            self._bar_index += 1

        self._update_price_history(bar)
        self._update_equity_tracking(bar)
        self._check_circuit_breakers(bar)
        self._check_portfolio_risk(bar)

        if self._kill_switched:
            return
        if self._bar_index < self._pause_until_bar:
            return
        if self._dd_paused:
            return

        # ── Stop-loss / take-profit / trailing for all open positions ─
        self._check_exit_rules(bar)

        # ── Time stop ──────────────────────────────────────────────────
        self._check_time_stop(bar)

        # ── Anomaly checks ──────────────────────────────────────────────
        self._check_anomaly()

    # ------------------------------------------------------------------
    # Fill → Anomaly tracking (consecutive streaks)
    # ------------------------------------------------------------------

    def on_fill(self, fill: Fill) -> None:
        self._orders_today += 1
        self._current_timestamp = fill.timestamp
        self._current_symbol = fill.symbol

        # Update trailing stop high/low after each fill
        price = fill.price
        if fill.direction == Direction.LONG:
            self._trail_high[fill.symbol] = max(self._trail_high.get(fill.symbol, price), price)
        else:
            self._trail_low[fill.symbol] = min(self._trail_low.get(fill.symbol, price), price)

        # Track entry prices
        if fill.direction == Direction.LONG:
            self._entry_prices[fill.symbol] = price
            self._stop_losses[fill.symbol] = self._calc_stop_loss(fill.symbol, price, "LONG")
            self._take_profits[fill.symbol] = self._calc_take_profit(fill.symbol, price)
            self._trail_high[fill.symbol] = price
            self._entry_bar_index[fill.symbol] = self._bar_index
        elif fill.direction == Direction.SHORT:
            self._entry_prices[fill.symbol] = price
            self._stop_losses[fill.symbol] = self._calc_stop_loss(fill.symbol, price, "SHORT")
            self._take_profits[fill.symbol] = self._calc_take_profit(fill.symbol, price)
            self._trail_low[fill.symbol] = price
            self._entry_bar_index[fill.symbol] = self._bar_index

        self._log(
            "info",
            "fill_received",
            f"Fill {fill.direction.value} {fill.symbol} qty={fill.quantity} @ {price:.4f}",
            {
                "fill": {
                    "symbol": fill.symbol,
                    "direction": fill.direction.value,
                    "quantity": fill.quantity,
                    "price": fill.price,
                    "commission": fill.commission,
                }
            },
        )

    # ------------------------------------------------------------------
    # Open / close signal handlers
    # ------------------------------------------------------------------

    def _handle_close(
        self,
        signal: Signal,
        position: Position,
        price: float,
    ) -> None:
        if position.is_flat:
            self._R("info", "pre_trade", f"No position to close for {signal.symbol}")
            return

        qty = abs(position.quantity)
        close_dir = Direction.SHORT if position.is_long else Direction.LONG
        self._do_emit_order(close_dir, qty)
        self._clear_tracking(signal.symbol)

    def _handle_open(
        self,
        signal: Signal,
        position: Position,
        price: float,
    ) -> None:
        # ── Reverse existing position ───────────────────────────────────
        if position.is_long and signal.direction == Direction.SHORT:
            qty = abs(position.quantity)
            self._do_emit_order(Direction.SHORT, qty)
            self._clear_trading_state(signal.symbol)
            # Don't return — allow re-opening short below

        if position.is_short and signal.direction == Direction.LONG:
            qty = abs(position.quantity)
            self._do_emit_order(Direction.LONG, qty)
            self._clear_trading_state(signal.symbol)
            # Don't return

        if not position.is_flat:
            return  # already in a position

        # ── Position sizing ─────────────────────────────────────────────
        qty = self._calc_position_size(signal, price)
        if qty <= 0:
            self._R(
                "warning",
                "position_sizing",
                f"Position size zero for {signal.symbol} (risk budget exceeded)",
            )
            return

        self._do_emit_order(signal.direction, qty)

    # ------------------------------------------------------------------
    # Exit rules (stop-loss, take-profit, trailing stop) on each bar
    # ------------------------------------------------------------------

    def _check_exit_rules(self, bar: Bar) -> None:
        symbol = bar.symbol
        position = self.get_portfolio().get_position(symbol)
        if position.is_flat or symbol not in self._entry_prices:
            return

        price = self._get_bar_price(bar)
        entry = self._entry_prices[symbol]

        # ── Stop-loss ───────────────────────────────────────────────────
        sl = self._stop_losses.get(symbol)
        if sl is not None:
            triggered = False
            if (position.is_long and price <= sl) or (position.is_short and price >= sl):
                triggered = True
            if triggered:
                self._R(
                    "alert",
                    "stop_loss",
                    f"Stop-loss triggered for {symbol} @ {price:.4f} (entry={entry:.4f})",
                    {
                        "symbol": symbol,
                        "entry": entry,
                        "stop": sl,
                        "current": price,
                    },
                )
                self._exit_position(symbol, position)
                return

        # ── Take-profit ────────────────────────────────────────────────
        tp = self._take_profits.get(symbol)
        if tp is not None:
            triggered = False
            if (position.is_long and price >= tp) or (position.is_short and price <= tp):
                triggered = True
            if triggered:
                self._R(
                    "alert",
                    "take_profit",
                    f"Take-profit triggered for {symbol} @ {price:.4f} (entry={entry:.4f})",
                    {
                        "symbol": symbol,
                        "entry": entry,
                        "target": tp,
                        "current": price,
                    },
                )
                self._exit_position(symbol, position)
                return

        # ── Trailing stop ───────────────────────────────────────────────
        if self._cfg().trailing_stop.enabled:
            self._check_trailing_stop(symbol, position, price)

    def _check_trailing_stop(
        self,
        symbol: str,
        position: Position,
        price: float,
    ) -> None:
        cfg = self._cfg().trailing_stop
        pct_trail = cfg.pct_trail_pct
        activation = cfg.pct_activation_pct

        entry = self._entry_prices[symbol]

        if position.is_long:
            self._trail_high[symbol] = max(self._trail_high.get(symbol, price), price)
            trail_price = self._trail_high[symbol] * (1 - pct_trail)
            # Only activate after profit exceeds activation threshold
            if self._trail_high[symbol] >= entry * (1 + activation) and price <= trail_price:
                self._R(
                    "alert",
                    "trailing_stop",
                    f"Trailing stop for {symbol} @ {price:.4f}",
                    {
                        "symbol": symbol,
                        "entry": entry,
                        "trail_high": self._trail_high[symbol],
                        "trail_price": trail_price,
                    },
                )
                self._exit_position(symbol, position)

        elif position.is_short:
            self._trail_low[symbol] = min(self._trail_low.get(symbol, price), price)
            trail_price = self._trail_low[symbol] * (1 + pct_trail)
            if self._trail_low[symbol] <= entry * (1 - activation) and price >= trail_price:
                self._R(
                    "alert",
                    "trailing_stop",
                    f"Trailing stop (short) for {symbol} @ {price:.4f}",
                    {
                        "symbol": symbol,
                        "entry": entry,
                        "trail_low": self._trail_low[symbol],
                        "trail_price": trail_price,
                    },
                )
                self._exit_position(symbol, position)

    def _check_time_stop(self, bar: Bar) -> None:
        cfg = self._cfg().stop_profit.time_stop
        if not cfg.enabled:
            return

        for symbol in list(self._entry_prices.keys()):
            entry_bar = self._entry_bar_index.get(symbol, self._bar_index)
            bars_held = self._bar_index - entry_bar
            if bars_held >= cfg.max_holding_days:
                position = self.get_portfolio().get_position(symbol)
                if not position.is_flat:
                    self._R(
                        "warning",
                        "time_stop",
                        f"Time stop: {symbol} held {bars_held} bars (limit={cfg.max_holding_days})",
                        {
                            "symbol": symbol,
                            "bars_held": bars_held,
                            "max_days": cfg.max_holding_days,
                        },
                    )
                    self._exit_position(symbol, position)

    # ------------------------------------------------------------------
    # Circuit breakers
    # ------------------------------------------------------------------

    def _check_circuit_breakers(self, bar: Bar) -> None:
        today = bar.timestamp.date() if bar.timestamp else date.today()

        # ── Daily loss ─────────────────────────────────────────────────
        cb = self._cfg().circuit_breaker.daily_loss
        if cb.enabled:
            prev_equity = self._daily_equity.get(today, self._initial_capital)
            # update snapshot
            self._daily_equity[today] = self.get_portfolio().get_equity()
            equity = self._daily_equity[today]

            if prev_equity > 0 and equity > 0:
                daily_ret = (equity - prev_equity) / prev_equity
                if daily_ret <= -cb.max_daily_loss_pct:
                    self._R(
                        "critical",
                        "daily_loss_cb",
                        f"Daily loss CB: {daily_ret:.2%} > {-cb.max_daily_loss_pct:.2%}",
                        {
                            "daily_ret": daily_ret,
                            "limit": -cb.max_daily_loss_pct,
                            "action": cb.action,
                        },
                    )
                    self._apply_cb_action(cb.action, cb.reduce_pct, bar)

        # ── Weekly loss ────────────────────────────────────────────────
        cb_w = self._cfg().circuit_breaker.weekly_loss
        if cb_w.enabled:
            week_equities = [
                v
                for d, v in self._daily_equity.items()
                if d.isocalendar()[1] == today.isocalendar()[1] and d.year == today.year
            ]
            if len(week_equities) >= 2 and week_equities[0] > 0:
                week_ret = (week_equities[-1] - week_equities[0]) / week_equities[0]
                if week_ret <= -cb_w.max_weekly_loss_pct:
                    self._R(
                        "critical",
                        "weekly_loss_cb",
                        f"Weekly loss CB: {week_ret:.2%} > {-cb_w.max_weekly_loss_pct:.2%}",
                        {
                            "weekly_ret": week_ret,
                            "limit": -cb_w.max_weekly_loss_pct,
                        },
                    )
                    self._pause_trading(cb_w.pause_duration_bars)

        # ── Monthly loss ───────────────────────────────────────────────
        cb_m = self._cfg().circuit_breaker.monthly_loss
        if cb_m.enabled:
            month_equities = [
                v
                for d, v in self._daily_equity.items()
                if d.month == today.month and d.year == today.year
            ]
            if len(month_equities) >= 2 and month_equities[0] > 0:
                month_ret = (month_equities[-1] - month_equities[0]) / month_equities[0]
                if month_ret <= -cb_m.max_monthly_loss_pct:
                    self._R(
                        "critical",
                        "monthly_loss_cb",
                        f"Monthly loss CB: {month_ret:.2%} > {-cb_m.max_monthly_loss_pct:.2%}",
                        {
                            "monthly_ret": month_ret,
                            "limit": -cb_m.max_monthly_loss_pct,
                        },
                    )
                    self._pause_trading(cb_m.pause_duration_bars)

        # ── Drawdown ───────────────────────────────────────────────────
        cb_dd = self._cfg().circuit_breaker.drawdown
        if cb_dd.enabled:
            equity = self.get_portfolio().get_equity()
            if equity > self._peak_equity:
                self._peak_equity = equity
            dd_pct = (
                (self._peak_equity - equity) / self._peak_equity if self._peak_equity > 0 else 0
            )

            if dd_pct >= cb_dd.max_drawdown_pct:
                if not self._dd_paused:
                    self._R(
                        "critical",
                        "drawdown_cb",
                        f"Drawdown CB: {dd_pct:.2%} >= {cb_dd.max_drawdown_pct:.2%}",
                        {
                            "dd_pct": dd_pct,
                            "limit": cb_dd.max_drawdown_pct,
                            "extreme_limit": cb_dd.extreme_drawdown_pct,
                        },
                    )
                    self._dd_paused = True
                    self._pause_trading(cb_dd.cooldown_days or 5)

                if cb_dd.extreme_drawdown_pct and dd_pct >= cb_dd.extreme_drawdown_pct:
                    self._R(
                        "critical",
                        "extreme_drawdown_cb",
                        f"Extreme drawdown: {dd_pct:.2%} >= {cb_dd.extreme_drawdown_pct:.2%}",
                        {"dd_pct": dd_pct, "extreme_limit": cb_dd.extreme_drawdown_pct},
                    )
                    self._pause_trading(cb_dd.cooldown_days)
            else:
                # Recovery: only allow new trades once drawdown is back below threshold
                recovery_threshold = cb_dd.max_drawdown_pct * (
                    1 - (cb_dd.recovery_threshold_pct or 0.05)
                )
                if self._dd_paused and dd_pct <= recovery_threshold:
                    self._R(
                        "info",
                        "drawdown_recovered",
                        f"Drawdown recovered: {dd_pct:.2%} <= {recovery_threshold:.2%}",
                        {},
                    )
                    self._dd_paused = False

        # ── Kill switch ────────────────────────────────────────────────
        cb_ks = self._cfg().circuit_breaker.kill_switch
        if cb_ks.enabled and not self._kill_switched:
            if self._consecutive_losses >= cb_ks.consecutive_losses:
                self._R(
                    "critical",
                    "kill_switch",
                    f"Kill switch: {self._consecutive_losses} consecutive losses >= {cb_ks.consecutive_losses}",
                    {
                        "consecutive_losses": self._consecutive_losses,
                        "limit": cb_ks.consecutive_losses,
                    },
                )
                if cb_ks.action == "liquidate":
                    self._liquidate_all()
                self._kill_switched = True

    def _apply_cb_action(
        self,
        action: str,
        reduce_pct: float,
        bar: Bar,
    ) -> None:
        if action == "reduce":
            self._R(
                "alert",
                "cb_action",
                f"CB action=reduce: scaling down positions by {reduce_pct:.0%}",
                {
                    "action": action,
                    "reduce_pct": reduce_pct,
                },
            )
            # Reduce all open positions by reduce_pct
            for symbol in list(self._entry_prices.keys()):
                position = self.get_portfolio().get_position(symbol)
                if not position.is_flat:
                    qty = abs(position.quantity) * reduce_pct
                    close_dir = Direction.SHORT if position.is_long else Direction.LONG
                    self._do_emit_order(close_dir, qty)
        elif action == "pause":
            cb_w = self._cfg().circuit_breaker.weekly_loss
            self._pause_trading(cb_w.pause_duration_bars)

    def _pause_trading(self, bars: int) -> None:
        self._pause_until_bar = self._bar_index + bars
        self._R(
            "alert",
            "pause_trading",
            f"Trading paused for next {bars} bars (until bar {self._pause_until_bar})",
            {
                "pause_bars": bars,
                "resume_bar": self._pause_until_bar,
            },
        )

    def _liquidate_all(self) -> None:
        for symbol in list(self._entry_prices.keys()):
            position = self.get_portfolio().get_position(symbol)
            if not position.is_flat:
                qty = abs(position.quantity)
                close_dir = Direction.SHORT if position.is_long else Direction.LONG
                self._do_emit_order(close_dir, qty)
                self._clear_trading_state(symbol)

    # ------------------------------------------------------------------
    # Portfolio-level risk checks
    # ------------------------------------------------------------------

    def _check_portfolio_risk(self, bar: Bar) -> None:
        cfg = self._cfg().portfolio

        equity = self.get_portfolio().get_equity()
        cash = self.get_portfolio().get_cash()

        # ── Gross / net exposure ───────────────────────────────────────
        exp_cfg = cfg.exposure
        if exp_cfg.enabled:
            gross = (equity - cash) / equity if equity > 0 else 0.0
            if exp_cfg.enforce_gross_limit and gross > exp_cfg.max_gross_exposure:
                self._R(
                    "alert",
                    "gross_exposure",
                    f"Gross exposure {gross:.2%} exceeds limit {exp_cfg.max_gross_exposure:.2%}",
                    {
                        "current": gross,
                        "limit": exp_cfg.max_gross_exposure,
                    },
                )

        # ── VaR budget check ────────────────────────────────────────────
        rb = cfg.risk_budget
        if rb.enabled and len(self._equity_history) >= 20:
            returns = [
                (self._equity_history[i] - self._equity_history[i - 1])
                / max(self._equity_history[i - 1], 1)
                for i in range(1, len(self._equity_history))
            ]
            if returns:
                sorted_ret = sorted(returns)
                idx = int((1 - rb.confidence_level) * len(sorted_ret))
                var = abs(sorted_ret[max(0, idx)])
                if var > rb.max_daily_var_pct:
                    self._R(
                        "alert",
                        "var_breach",
                        f"VaR {var:.2%} exceeds daily limit {rb.max_daily_var_pct:.2%}",
                        {
                            "var_pct": var,
                            "limit": rb.max_daily_var_pct,
                            "confidence": rb.confidence_level,
                        },
                    )

    # ------------------------------------------------------------------
    # Anomaly detection
    # ------------------------------------------------------------------

    def _check_anomaly(self) -> None:
        cfg = self._cfg().anomaly
        if not cfg.enabled:
            return

        # ── Trade anomaly: excessive signals / orders ───────────────────
        ta = cfg.trade_anomaly
        if ta.enabled and ta.max_order_rate_per_min > 0:
            if self._orders_today > ta.max_order_rate_per_min:
                self._R(
                    "warning",
                    "trade_anomaly",
                    f"Order rate {self._orders_today}/day exceeds limit {ta.max_order_rate_per_min}",
                    {
                        "orders_today": self._orders_today,
                        "limit": ta.max_order_rate_per_min,
                    },
                )

        # ── PnL anomaly: extreme z-score ───────────────────────────────
        pa = cfg.pnl_anomaly
        if pa.enabled and len(self._pnl_streak) >= pa.min_trades_for_stats:
            wins = [1 if w else 0 for w in self._pnl_streak]
            if np.std(wins) > 1e-9:
                z = abs((np.mean(wins) - 0.5) / (np.std(wins) / np.sqrt(len(wins))))
                if z > pa.zscore_threshold:
                    self._R(
                        "warning",
                        "pnl_anomaly",
                        f"PnL z-score {z:.2f} exceeds threshold {pa.zscore_threshold}",
                        {
                            "zscore": z,
                            "threshold": pa.zscore_threshold,
                            "n_trades": len(self._pnl_streak),
                        },
                    )

    # ------------------------------------------------------------------
    # Pre-trade helpers
    # ------------------------------------------------------------------

    def _check_filters(self, signal: Signal) -> bool:
        pt = self._cfg().pre_trade
        if not pt.filters.enabled:
            return True

        f = pt.filters
        if signal.symbol in f.blacklist_symbols:
            self._R(
                "warning",
                "blacklist_filter",
                f"Signal blocked: {signal.symbol} in blacklist",
                {"symbol": signal.symbol, "blacklist": f.blacklist_symbols},
            )
            return False

        if f.whitelist_enabled and signal.symbol not in f.whitelist_symbols:
            self._R(
                "warning",
                "whitelist_filter",
                f"Signal blocked: {signal.symbol} not in whitelist",
                {"symbol": signal.symbol, "whitelist": f.whitelist_symbols},
            )
            return False

        return True

    def _check_position_limits(self, signal: Signal) -> bool:
        pt = self._cfg().pre_trade
        limits = pt.position_limits

        # Count active positions
        active = sum(
            1 for s in self._entry_prices if not self.get_portfolio().get_position(s).is_flat
        )
        if active >= limits.max_positions:
            self._R(
                "warning",
                "position_limit",
                f"Max positions {active}/{limits.max_positions} reached",
                {"active": active, "limit": limits.max_positions},
            )
            return False

        return True

    def _check_cash_reserve(self) -> bool:
        pt = self._cfg().pre_trade
        limits = pt.position_limits
        equity = self.get_portfolio().get_equity()
        cash = self.get_portfolio().get_cash()
        cash_pct = cash / equity if equity > 0 else 1.0

        if cash_pct < limits.min_cash_pct:
            self._R(
                "warning",
                "cash_reserve",
                f"Cash {cash_pct:.2%} below minimum reserve {limits.min_cash_pct:.2%}",
                {
                    "cash_pct": cash_pct,
                    "min_cash_pct": limits.min_cash_pct,
                },
            )
            return False
        return True

    def _calc_position_size(self, signal: Signal, price: float) -> float:
        sizing = self._cfg().pre_trade.position_sizing
        equity = self.get_portfolio().get_equity()
        risk_amount = equity * sizing.risk_per_trade * signal.strength

        sl = self._calc_stop_loss(
            signal.symbol, price, "LONG" if signal.direction == Direction.LONG else "SHORT"
        )
        sl_pct = abs(price - sl) / price if price > 0 else sizing.risk_per_trade
        if sl_pct < 1e-9:
            sl_pct = sizing.risk_per_trade

        position_value = risk_amount / sl_pct
        qty = position_value / price
        return max(round(qty, 0), 0)

    # ------------------------------------------------------------------
    # Exit helpers
    # ------------------------------------------------------------------

    def _exit_position(self, symbol: str, position: Position) -> None:
        if position.is_flat:
            return
        qty = abs(position.quantity)
        close_dir = Direction.SHORT if position.is_long else Direction.LONG
        self._do_emit_order(close_dir, qty)
        self._clear_trading_state(symbol)

    def _clear_trading_state(self, symbol: str) -> None:
        self._entry_prices.pop(symbol, None)
        self._stop_losses.pop(symbol, None)
        self._take_profits.pop(symbol, None)
        self._trail_high.pop(symbol, None)
        self._trail_low.pop(symbol, None)
        self._entry_bar_index.pop(symbol, None)

    def _clear_tracking(self, symbol: str) -> None:
        self._entry_prices.pop(symbol, None)
        self._stop_losses.pop(symbol, None)
        self._take_profits.pop(symbol, None)
        self._trail_high.pop(symbol, None)
        self._trail_low.pop(symbol, None)
        self._entry_bar_index.pop(symbol, None)

    # ------------------------------------------------------------------
    # Price / ATR helpers
    # ------------------------------------------------------------------

    def _update_price_history(self, bar: Bar) -> None:
        sym = bar.symbol
        self._high_history[sym].append(bar.high)
        self._low_history[sym].append(bar.low)
        self._close_history[sym].append(bar.close)
        period = self._cfg().stop_profit.stop_loss.atr_period
        for key in [self._high_history, self._low_history, self._close_history]:
            if len(key[sym]) > period * 2:
                key[sym] = key[sym][-period * 2 :]

    def _calc_atr(self, symbol: str) -> float:
        period = self._cfg().stop_profit.stop_loss.atr_period
        h = self._high_history.get(symbol, [])
        l = self._low_history.get(symbol, [])
        c = self._close_history.get(symbol, [])
        if len(c) < period + 1:
            return 0.0
        trs = []
        for i in range(1, min(period + 1, len(c))):
            tr = max(
                h[i] - l[i],
                abs(h[i] - c[i - 1]),
                abs(l[i] - c[i - 1]),
            )
            trs.append(tr)
        return sum(trs) / len(trs) if trs else 0.0

    def _calc_stop_loss(
        self,
        symbol: str,
        entry_price: float,
        direction: str,
    ) -> float:
        sl_cfg = self._cfg().stop_profit.stop_loss
        if not sl_cfg.enabled:
            return entry_price * (0.95 if direction == "LONG" else 1.05)

        if sl_cfg.method == "atr":
            atr = self._calc_atr(symbol)
            mult = sl_cfg.atr_multiplier
            if direction == "LONG":
                sl = entry_price - atr * mult
                sl = max(sl, entry_price * (1 - sl_cfg.atr_max_stop_pct))
                sl = min(sl, entry_price * (1 - sl_cfg.atr_min_stop_pct))
            else:
                sl = entry_price + atr * mult
                sl = min(sl, entry_price * (1 + sl_cfg.atr_max_stop_pct))
                sl = max(sl, entry_price * (1 + sl_cfg.atr_min_stop_pct))
            return sl
        else:
            # fixed
            if direction == "LONG":
                return entry_price * (1 - sl_cfg.fixed_pct)
            else:
                return entry_price * (1 + sl_cfg.fixed_pct)

    def _calc_take_profit(self, symbol: str, entry_price: float) -> float:
        tp_cfg = self._cfg().stop_profit.take_profit
        if not tp_cfg.enabled:
            return entry_price * 1.15
        return entry_price * (1 + tp_cfg.fixed_pct)

    def _get_price_or_estimate(self, symbol: str) -> float:
        position = self.get_portfolio().get_position(symbol)
        if position.avg_price > 0:
            return position.avg_price
        if self._current_bar and self._current_bar.symbol == symbol:
            return self._get_bar_price(self._current_bar)
        return 100.0

    def _get_bar_price(self, bar: Bar) -> float:
        return (bar.open + bar.close) / 2.0

    # ------------------------------------------------------------------
    # Equity tracking
    # ------------------------------------------------------------------

    def _update_equity_tracking(self, bar: Bar) -> None:
        equity = self.get_portfolio().get_equity()
        self._equity_history.append(equity)
        if len(self._equity_history) > 1000:
            self._equity_history = self._equity_history[-1000:]

        today = bar.timestamp.date() if bar.timestamp else date.today()
        if not self._daily_equity or today not in self._daily_equity:
            self._daily_equity[today] = equity
            self._orders_today = 0  # reset daily order counter

        # Update peak equity
        if equity > self._peak_equity:
            self._peak_equity = equity

        # Update consecutive win/loss streak after each bar
        trades = self.get_portfolio().get_trades()
        for trade in trades:
            if not trade.is_closed:
                continue
            trade_key = (trade.symbol, trade.entry_time)
            if trade_key in self._seen_trades:
                continue
            self._seen_trades.add(trade_key)
            pnl = trade.pnl
            if pnl > 0:
                self._consecutive_wins += 1
                self._consecutive_losses = 0
                self._pnl_streak.append(True)
            elif pnl < 0:
                self._consecutive_losses += 1
                self._consecutive_wins = 0
                self._pnl_streak.append(False)

    # ------------------------------------------------------------------
    # Order emission
    # ------------------------------------------------------------------

    def _do_emit_order(
        self,
        direction: Direction,
        quantity: float,
    ) -> None:
        if quantity <= 0:
            return
        self.emit_order(
            direction=direction,
            quantity=quantity,
            order_type="market",
            limit_price=None,
        )
        self._orders_today += 1

    # ------------------------------------------------------------------
    # Config accessor
    # ------------------------------------------------------------------

    def _cfg(self):
        from ai_quant.config.settings import RiskManagerFullConfig

        raw = self.config.get("_full_params")
        if raw is not None:
            if isinstance(raw, RiskManagerFullConfig):
                return raw
            return RiskManagerFullConfig(**raw)
        return RiskManagerFullConfig()

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _risk_event(
        self,
        level: str,
        rule: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        level_upper = level.upper()
        log_msg = f"[{level_upper}] {rule}: {message}"
        # structlog only has info/warning/error/debug; map custom levels
        _LEVEL_MAP = {
            "info": "info",
            "warning": "warning",
            "alert": "error",
            "critical": "error",
        }
        log_key = _LEVEL_MAP.get(level.lower(), "info")
        log_fn = getattr(self.logger, log_key)
        log_fn(log_msg, level=level, rule=rule, **(details or {}))
        ev = {
            "timestamp": (self._current_timestamp or datetime.now()).isoformat(),
            "level": level,
            "rule": rule,
            "message": message,
            "details": details or {},
        }
        self.risk_events.append(ev)
        if hasattr(self, "event_bus") and self.event_bus:
            from ai_quant.core.events import create_risk_event

            self.event_bus.publish(
                create_risk_event(
                    level=level,
                    rule=rule,
                    message=message,
                    timestamp=self._current_timestamp,
                    details=details,
                )
            )

    def _log(
        self,
        level: str,
        rule: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._risk_event(level, rule, message, details)


__all__ = ["FullRiskManager"]
