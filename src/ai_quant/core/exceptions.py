# free signals: https://194-242-56-10.sslip.io/m/gh
"""Custom exceptions for the quant backtesting framework.

This module defines a hierarchy of custom exceptions for precise error handling
across all framework layers.
"""

from __future__ import annotations


class BaseQuantError(Exception):
    """Base exception for all framework-specific exceptions.

    All custom exceptions inherit from this class to enable consistent
    error handling across the framework.

    Attributes:
        message: Human-readable error description.
        code: Error code for programmatic handling.
    """

    def __init__(
        self,
        message: str,
        code: str | None = None,
    ) -> None:
        """Initialize the exception.

        Args:
            message: Human-readable error description.
            code: Optional error code for programmatic handling.
        """
        super().__init__(message)
        self.message = message
        self.code = code or self.__class__.__name__


class DataError(BaseQuantError):
    """Raised when data loading or processing fails.

    This exception indicates problems with data sources, data format,
    or data validation.
    """

    def __init__(self, message: str, source: str | None = None) -> None:
        """Initialize data error.

        Args:
            message: Description of the data failure.
            source: Optional data source identifier.
        """
        full_message = f"Data error: {message}"
        if source:
            full_message += f" (source: {source})"
        super().__init__(full_message, code="DATA_ERROR")
        self.source = source


class StrategyError(BaseQuantError):
    """Raised when a strategy encounters an error.

    This exception indicates problems in strategy computation,
    signal generation, or indicator calculation.
    """

    def __init__(self, message: str, symbol: str | None = None) -> None:
        """Initialize strategy error.

        Args:
            message: Description of the strategy failure.
            symbol: Optional symbol that caused the error.
        """
        full_message = f"Strategy error: {message}"
        if symbol:
            full_message += f" (symbol: {symbol})"
        super().__init__(full_message, code="STRATEGY_ERROR")
        self.symbol = symbol


class RiskError(BaseQuantError):
    """Raised when a risk rule is violated.

    This exception indicates that a trading signal was rejected
    due to risk management rules.
    """

    def __init__(self, message: str, rule: str | None = None) -> None:
        """Initialize risk error.

        Args:
            message: Description of the risk violation.
            rule: Optional name of the violated risk rule.
        """
        full_message = f"Risk error: {message}"
        if rule:
            full_message += f" (rule: {rule})"
        super().__init__(full_message, code="RISK_ERROR")
        self.rule = rule


class ExecutionError(BaseQuantError):
    """Raised when order execution fails.

    This exception indicates problems with order matching,
    fills, or slippage calculation.
    """

    def __init__(self, message: str, order_id: str | None = None) -> None:
        """Initialize execution error.

        Args:
            message: Description of the execution failure.
            order_id: Optional order identifier that failed.
        """
        full_message = f"Execution error: {message}"
        if order_id:
            full_message += f" (order: {order_id})"
        super().__init__(full_message, code="EXECUTION_ERROR")
        self.order_id = order_id


class ConfigurationError(BaseQuantError):
    """Raised when configuration is invalid.

    This exception indicates problems with YAML config parsing,
    missing required fields, or invalid parameter values.
    """

    def __init__(self, message: str, field: str | None = None) -> None:
        """Initialize configuration error.

        Args:
            message: Description of the configuration failure.
            field: Optional field name that is invalid.
        """
        full_message = f"Configuration error: {message}"
        if field:
            full_message += f" (field: {field})"
        super().__init__(full_message, code="CONFIG_ERROR")
        self.field = field


# Export all exceptions
__all__ = [
    "BaseQuantError",
    "ConfigurationError",
    "DataError",
    "ExecutionError",
    "RiskError",
    "StrategyError",
]
