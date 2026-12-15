# free signals: https://194-242-56-10.sslip.io/m/gh
"""Simple risk manager implementation.

A basic risk manager that implements fixed-percentage position sizing,
stop-loss, and take-profit rules.
"""

from __future__ import annotations

from ai_quant.core.models import Bar, Direction, Position, Signal
from ai_quant.risk.base import RiskManager


class SimpleRiskManager(RiskManager):
    """Simple risk manager with basic risk controls.

    Implements:
    - Fixed-percentage position sizing based on risk_per_trade
    - Stop-loss and take-profit management
    - Maximum position count limits
    - Maximum drawdown protection

    Configuration Parameters:
        risk_per_trade: Risk percentage per trade (default: 0.02 = 2%)
        stop_loss_pct: Stop-loss percentage (default: 0.05 = 5%)
        take_profit_pct: Take-profit percentage (default: 0.15 = 15%)
        max_positions: Maximum concurrent positions (default: 5)
        max_drawdown_pct: Maximum drawdown before stopping (default: 0.30 = 30%)
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize simple risk manager.

        Args:
            name: Risk manager name
            config: Configuration with risk_per_trade, stop_loss_pct, etc.
        """
        super().__init__(name, config)
        self.risk_per_trade = float(self.config.get("risk_per_trade", 0.02))
        self.stop_loss_pct = float(self.config.get("stop_loss_pct", 0.05))
        self.take_profit_pct = float(self.config.get("take_profit_pct", 0.15))
        self.max_positions = int(self.config.get("max_positions", 5))
        self.max_drawdown_pct = float(self.config.get("max_drawdown_pct", 0.30))

        self._entry_prices: dict[str, float] = {}
        self._stop_losses: dict[str, float] = {}
        self._take_profits: dict[str, float] = {}
        self._peak_equity: float = 0.0
        self._initial_capital: float = 0.0

    def on_init(self) -> None:
        """Initialize risk parameters."""
        self._initial_capital = self.get_portfolio().get_equity()
        self._peak_equity = self._initial_capital

    def on_bar(self, bar: Bar) -> None:
        """Check stop-loss and take-profit on each bar; emit closing orders if triggered."""
        portfolio = self.get_portfolio()
        current_price = bar.close
        changed = True
        while changed:
            changed = False
            for symbol in list(self._stop_losses.keys()):
                position = portfolio.get_position(symbol)
                if position.is_flat:
                    self._entry_prices.pop(symbol, None)
                    self._stop_losses.pop(symbol, None)
                    self._take_profits.pop(symbol, None)
                    continue

                if self.check_stop_loss(symbol, current_price):
                    portfolio.get_position(symbol)  # refresh
                    qty = abs(portfolio.get_position(symbol).quantity)
                    direction = (
                        Direction.SHORT
                        if portfolio.get_position(symbol).is_long
                        else Direction.LONG
                    )
                    self.emit_order(direction=direction, quantity=qty)
                    self._entry_prices.pop(symbol, None)
                    self._stop_losses.pop(symbol, None)
                    self._take_profits.pop(symbol, None)
                    changed = True
                    break

                if self.check_take_profit(symbol, current_price):
                    portfolio.get_position(symbol)  # refresh
                    qty = abs(portfolio.get_position(symbol).quantity)
                    direction = (
                        Direction.SHORT
                        if portfolio.get_position(symbol).is_long
                        else Direction.LONG
                    )
                    self.emit_order(direction=direction, quantity=qty)
                    self._entry_prices.pop(symbol, None)
                    self._stop_losses.pop(symbol, None)
                    self._take_profits.pop(symbol, None)
                    changed = True
                    break

        self._update_drawdown_tracking()

    def on_signal(self, signal: Signal) -> None:
        """Process signal and generate orders if risk checks pass."""
        self._set_current_context(signal.timestamp, signal.symbol)

        position = self.get_portfolio().get_position(signal.symbol)
        current_price = self._get_current_price(signal.symbol)

        if signal.direction == Direction.CLOSE:
            self._handle_close_signal(signal, position, current_price)
        elif signal.direction == Direction.LONG:
            self._handle_long_signal(signal, position, current_price)
        elif signal.direction == Direction.SHORT:
            self._handle_short_signal(signal, position, current_price)

        self._update_drawdown_tracking()

    def _handle_close_signal(
        self,
        signal: Signal,
        position: Position,
        current_price: float,
    ) -> None:
        """Handle close signals."""
        if position.is_flat:
            return

        quantity = abs(position.quantity)
        direction = Direction.SHORT if position.is_long else Direction.LONG
        self.emit_order(direction=direction, quantity=quantity)

        self._entry_prices.pop(signal.symbol, None)
        self._stop_losses.pop(signal.symbol, None)
        self._take_profits.pop(signal.symbol, None)

    def _handle_long_signal(
        self,
        signal: Signal,
        position: Position,
        current_price: float,
    ) -> None:
        """Handle long signals."""
        if position.is_short:
            quantity = abs(position.quantity)
            self.emit_order(direction=Direction.SHORT, quantity=quantity)
            self._entry_prices.pop(signal.symbol, None)
            self._stop_losses.pop(signal.symbol, None)
            self._take_profits.pop(signal.symbol, None)

        if not position.is_flat:
            return

        if not self._check_position_limit():
            return

        if self._check_max_drawdown():
            return

        quantity = self._calculate_position_size(
            signal.strength,
            current_price,
        )

        if quantity > 0:
            self.emit_order(direction=Direction.LONG, quantity=quantity)
            self._entry_prices[signal.symbol] = current_price
            self._stop_losses[signal.symbol] = current_price * (1 - self.stop_loss_pct)
            self._take_profits[signal.symbol] = current_price * (1 + self.take_profit_pct)

    def _handle_short_signal(
        self,
        signal: Signal,
        position: Position,
        current_price: float,
    ) -> None:
        """Handle short signals."""
        if position.is_long:
            quantity = abs(position.quantity)
            self.emit_order(direction=Direction.SHORT, quantity=quantity)
            self._entry_prices.pop(signal.symbol, None)
            self._stop_losses.pop(signal.symbol, None)
            self._take_profits.pop(signal.symbol, None)

        if not position.is_flat:
            return

        if not self._check_position_limit():
            return

        if self._check_max_drawdown():
            return

        quantity = self._calculate_position_size(
            signal.strength,
            current_price,
        )

        if quantity > 0:
            self.emit_order(direction=Direction.SHORT, quantity=quantity)
            self._entry_prices[signal.symbol] = current_price
            self._stop_losses[signal.symbol] = current_price * (1 + self.stop_loss_pct)
            self._take_profits[signal.symbol] = current_price * (1 - self.take_profit_pct)

    def _check_position_limit(self) -> bool:
        """Check if position limit is reached."""
        portfolio = self.get_portfolio()
        active_positions = sum(
            1 for symbol in self._entry_prices if not portfolio.get_position(symbol).is_flat
        )
        return active_positions < self.max_positions

    def _check_max_drawdown(self) -> bool:
        """Check if max drawdown is exceeded."""
        current_equity = self.get_portfolio().get_equity()
        if current_equity < self._peak_equity * (1 - self.max_drawdown_pct):
            return True
        return False

    def _update_drawdown_tracking(self) -> None:
        """Update peak equity tracking."""
        current_equity = self.get_portfolio().get_equity()
        if current_equity > self._peak_equity:
            self._peak_equity = current_equity

    def _calculate_position_size(
        self,
        strength: float,
        price: float,
    ) -> float:
        """Calculate position size based on risk parameters.

        Args:
            strength: Signal strength (0.0 to 1.0)
            price: Current price

        Returns:
            Position size in units
        """
        equity = self.get_portfolio().get_equity()
        risk_amount = equity * self.risk_per_trade * strength

        if self.stop_loss_pct > 0:
            position_value = risk_amount / self.stop_loss_pct
            quantity = position_value / price
        else:
            quantity = (equity * self.risk_per_trade * strength) / price

        return round(quantity, 0)

    def _get_current_price(self, symbol: str) -> float:
        """Get current price for a symbol."""
        position = self.get_portfolio().get_position(symbol)
        if position.avg_price > 0:
            return position.avg_price
        return 100.0

    def check_stop_loss(self, symbol: str, current_price: float) -> bool:
        """Check if stop-loss is triggered.

        Args:
            symbol: Trading symbol
            current_price: Current market price

        Returns:
            True if stop-loss is triggered
        """
        if symbol not in self._stop_losses:
            return False

        stop_price = self._stop_losses[symbol]
        entry_price = self._entry_prices.get(symbol, stop_price)

        if entry_price > stop_price and current_price <= stop_price:
            return True
        if entry_price < stop_price and current_price >= stop_price:
            return True

        return False

    def check_take_profit(self, symbol: str, current_price: float) -> bool:
        """Check if take-profit is triggered.

        Args:
            symbol: Trading symbol
            current_price: Current market price

        Returns:
            True if take-profit is triggered
        """
        if symbol not in self._take_profits:
            return False

        tp_price = self._take_profits[symbol]
        entry_price = self._entry_prices.get(symbol, tp_price)

        if entry_price < tp_price and current_price >= tp_price:
            return True
        if entry_price > tp_price and current_price <= tp_price:
            return True

        return False


__all__ = [
    "SimpleRiskManager",
]
