"""Performance analyzer implementation.

Calculates comprehensive performance metrics including returns,
risk metrics, and trade statistics.
"""

from __future__ import annotations

from collections import deque
from datetime import date, datetime
from math import sqrt

from ai_quant.analysis.base import Analyzer
from ai_quant.core.models import Bar, Fill, Trade


class PerformanceAnalyzer(Analyzer):
    """Performance analyzer with comprehensive metrics.

    Calculates:
    - Return metrics (total, annualized)
    - Risk metrics (volatility, max drawdown)
    - Risk-adjusted metrics (Sharpe, Calmar, Sortino)
    - Trade statistics (win rate, profit factor, avg bars held)

    Configuration Parameters:
        risk_free_rate: Annual risk-free rate for Sharpe calculation (default: 0.03)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize performance analyzer.

        Args:
            name: Analyzer name
            config: Configuration with risk_free_rate
        """
        super().__init__(name, config)
        self.risk_free_rate = float(self.config.get("risk_free_rate", 0.03))
        self._equity_curve: deque[float] = deque(maxlen=10000)
        self._returns: deque[float] = deque(maxlen=10000)
        self._trades: list[Trade] = []
        self._initial_capital: float = 1_000_000.0
        self._trading_days: int = 0
        self._bars_processed: int = 0
        self._last_bar_date: date | None = None
        self._prev_bar_date: date | None = None
        self._start_date: datetime | None = None
        self._end_date: datetime | None = None
        self._peak_equity: float = 0.0
        self._max_drawdown: float = 0.0
        self._current_equity: float = 0.0

    def on_init(self) -> None:
        """Initialize data structures."""
        self._equity_curve.clear()
        self._returns.clear()
        self._trades.clear()
        self._trading_days = 0
        self._bars_processed = 0
        self._last_bar_date = None
        self._prev_bar_date = None
        self._start_date: datetime | None = None
        self._end_date: datetime | None = None
        self._max_drawdown = 0.0
        self._peak_equity = self._initial_capital
        self._current_equity = self._initial_capital

    def set_initial_capital(self, capital: float) -> None:
        """Set initial capital for accurate calculations.

        Args:
            capital: Initial capital amount
        """
        self._initial_capital = capital
        self._peak_equity = capital
        self._current_equity = capital
        self._equity_curve.append(capital)

    def on_bar(self, bar: Bar) -> None:
        """Count bars and unique trading days; track date range for annualized metrics."""
        bar_date = bar.timestamp.date()
        if bar_date != self._prev_bar_date:
            self._trading_days += 1
            self._prev_bar_date = bar_date
        if self._start_date is None:
            self._start_date = bar.timestamp
        self._end_date = bar.timestamp
        self._bars_processed += 1
        self._update_drawdown()

    def _update_drawdown(self) -> None:
        """Update peak equity and max drawdown."""
        current_equity = self._current_equity

        if current_equity > self._peak_equity:
            self._peak_equity = current_equity

        if self._peak_equity > 0:
            drawdown = (self._peak_equity - current_equity) / self._peak_equity
            self._max_drawdown = max(self._max_drawdown, drawdown)

    def update_equity(self, equity: float) -> None:
        """Record marked-to-market portfolio equity for the current bar.

        Args:
            equity: Current portfolio equity (cash + positions)
        """
        self._record_equity(equity)

    def _record_equity(self, equity: float) -> None:
        """Append equity point only if it differs from last recorded value.

        In multi-stock backtests, on_bar is called N times per trading day
        (once per symbol). We only want one equity point per trading day to
        avoid diluting volatility calculations with repeated identical values.
        """
        if self._equity_curve and equity == self._equity_curve[-1]:
            return
        prev = self._equity_curve[-1] if self._equity_curve else self._initial_capital
        self._current_equity = equity
        self._equity_curve.append(equity)

        if prev > 0:
            self._returns.append((equity - prev) / prev)

        self._update_drawdown()

    def on_fill(self, fill: Fill) -> None:
        """Record fill event (equity is updated via marked-to-market values).

        Args:
            fill: Execution fill
        """
        # Intentionally do not adjust equity from fill cashflows.
        # Buying/selling changes cash and position offsetting each other;
        # only commission and price moves change true equity.
        _ = fill

    def sync_trades(self, trades: list[Trade]) -> None:
        """Replace trade list with portfolio-closed trades.

        Args:
            trades: Closed trades from Portfolio
        """
        self._trades = [t for t in trades if t.is_closed]

    def get_results(self) -> dict:
        """Calculate and return performance metrics.

        Returns:
            Dictionary with all computed metrics
        """
        if not self._equity_curve:
            return self._empty_results()

        final_equity = self._equity_curve[-1]
        total_return = (final_equity - self._initial_capital) / self._initial_capital

        closed_trades = [t for t in self._trades if t.is_closed]
        metrics = {
            "initial_capital": self._initial_capital,
            "final_equity": final_equity,
            "total_return": total_return,
            "total_return_pct": total_return * 100,
            "annualized_return": self._calculate_annualized_return(total_return),
            "max_drawdown": self._max_drawdown,
            "max_drawdown_pct": self._max_drawdown * 100,
            "annual_volatility": self._calculate_annual_volatility(),
            "sharpe_ratio": self._calculate_sharpe_ratio(),
            "sortino_ratio": self._calculate_sortino_ratio(),
            "calmar_ratio": self._calculate_calmar_ratio(),
            "total_trades": len(closed_trades),
            "winning_trades": len([t for t in closed_trades if t.is_winning]),
            "losing_trades": len([t for t in closed_trades if not t.is_winning]),
            "win_rate": self._calculate_win_rate(closed_trades),
            "profit_factor": self._calculate_profit_factor(closed_trades),
            "avg_win": self._calculate_avg_win(closed_trades),
            "avg_loss": self._calculate_avg_loss(closed_trades),
            "avg_bars_held": self._calculate_avg_bars_held(closed_trades),
            "bars_processed": self._bars_processed,
            "equity_curve": list(self._equity_curve),
        }

        return metrics

    def _empty_results(self) -> dict:
        """Return empty results when no data."""
        return {
            "initial_capital": self._initial_capital,
            "final_equity": self._initial_capital,
            "total_return": 0.0,
            "total_return_pct": 0.0,
            "annualized_return": 0.0,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "annual_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "calmar_ratio": 0.0,
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "avg_bars_held": 0.0,
            "bars_processed": self._bars_processed,
            "equity_curve": list(self._equity_curve),
        }

    def _calculate_annualized_return(self, total_return: float) -> float:
        """Calculate annualized return using actual calendar time."""
        if self._start_date is None or self._end_date is None:
            return 0.0
        delta = self._end_date - self._start_date
        if delta.total_seconds() == 0:
            return 0.0
        years = delta.total_seconds() / (365.25 * 24 * 3600)
        return (1 + total_return) ** (1 / years) - 1

    def _calculate_annual_volatility(self) -> float:
        """Calculate annualized volatility from actual trading days in dataset."""
        if len(self._returns) < 2:
            return 0.0
        mean_return = sum(self._returns) / len(self._returns)
        variance = sum((r - mean_return) ** 2 for r in self._returns) / len(self._returns)
        daily_vol = sqrt(variance)
        if self._start_date is not None and self._end_date is not None:
            delta = self._end_date - self._start_date
            days = delta.days
            if days > 0:
                trading_days_per_year = self._trading_days / days * 365.25
                return daily_vol * sqrt(trading_days_per_year)
        return daily_vol * sqrt(252)

    def _calculate_sharpe_ratio(self) -> float:
        """Calculate Sharpe ratio."""
        if not self._equity_curve or len(self._equity_curve) < 2:
            return 0.0

        total_return = (self._equity_curve[-1] - self._initial_capital) / self._initial_capital
        annual_return = self._calculate_annualized_return(total_return)

        if not isinstance(annual_return, (int, float)):
            return 0.0

        volatility = self._calculate_annual_volatility()
        if volatility == 0:
            return 0.0
        return (annual_return - self.risk_free_rate) / volatility

    def _calculate_sortino_ratio(self) -> float:
        """Calculate Sortino ratio."""
        if not self._equity_curve or len(self._equity_curve) < 2:
            return 0.0

        total_return = (self._equity_curve[-1] - self._initial_capital) / self._initial_capital
        annual_return = self._calculate_annualized_return(total_return)

        if not isinstance(annual_return, (int, float)) or annual_return <= 0:
            return 0.0

        downside_returns = [r for r in self._returns if isinstance(r, (int, float)) and r < 0]
        if not downside_returns:
            return float("inf") if annual_return > 0 else 0.0

        downside_variance = sum(r**2 for r in downside_returns) / len(downside_returns)
        downside_vol_daily = sqrt(downside_variance)
        if self._start_date is not None and self._end_date is not None:
            delta = self._end_date - self._start_date
            days = delta.days
            if days > 0:
                trading_days_per_year = self._trading_days / days * 365.25
                downside_vol = downside_vol_daily * sqrt(trading_days_per_year)
            else:
                downside_vol = downside_vol_daily * sqrt(252)
        else:
            downside_vol = downside_vol_daily * sqrt(252)
        if downside_vol == 0:
            return 0.0
        return (annual_return - self.risk_free_rate) / downside_vol

    def _calculate_calmar_ratio(self) -> float:
        """Calculate Calmar ratio."""
        annual_return = self._calculate_annualized_return(
            (self._equity_curve[-1] - self._initial_capital) / self._initial_capital
        )
        if self._max_drawdown == 0:
            return 0.0
        return annual_return / self._max_drawdown

    def _calculate_win_rate(self, trades: list[Trade]) -> float:
        """Calculate win rate."""
        if not trades:
            return 0.0
        winning = len([t for t in trades if t.is_winning])
        return winning / len(trades)

    def _calculate_profit_factor(self, trades: list[Trade]) -> float:
        """Calculate profit factor."""
        gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
        gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
        if gross_loss == 0:
            return float("inf") if gross_profit > 0 else 0.0
        return gross_profit / gross_loss

    def _calculate_avg_win(self, trades: list[Trade]) -> float:
        """Calculate average winning trade."""
        winners = [t.pnl for t in trades if t.is_winning]
        return sum(winners) / len(winners) if winners else 0.0

    def _calculate_avg_loss(self, trades: list[Trade]) -> float:
        """Calculate average losing trade."""
        losers = [t.pnl for t in trades if not t.is_winning]
        return sum(losers) / len(losers) if losers else 0.0

    def _calculate_avg_bars_held(self, trades: list[Trade]) -> float:
        """Calculate average bars held."""
        if not trades:
            return 0.0
        return sum(t.bars_held for t in trades) / len(trades)

    def add_trade(self, trade: Trade) -> None:
        """Add a closed trade for analysis.

        Args:
            trade: Closed trade
        """
        self._trades.append(trade)


__all__ = [
    "PerformanceAnalyzer",
]
