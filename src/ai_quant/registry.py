# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Registry module for component registration.

Provides a central registry for all framework components, enabling
configuration-driven component instantiation.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ai_quant.core.component import BaseComponent


class Registry:
    """Central registry for framework components.

    The registry maps component types and names to their implementations,
    enabling configuration-driven instantiation.

    Usage:
        ```python
        # Register a component
        registry.register("strategy", "ma_cross", MACrossStrategy)

        # Create an instance from config
        strategy = registry.create("strategy", "ma_cross", {"fast_period": 5})
        ```
    """

    def __init__(self) -> None:
        """Initialize the registry."""
        self._components: dict[str, dict[str, type[BaseComponent]]] = {}

    def register(
        self,
        component_type: str,
        name: str,
        component_class: type[BaseComponent],
    ) -> None:
        """Register a component class.

        Args:
            component_type: Type of component (e.g., "strategy", "data_source")
            name: Unique name for this component
            component_class: Component class to instantiate
        """
        if component_type not in self._components:
            self._components[component_type] = {}
        self._components[component_type][name.lower()] = component_class

    def create(
        self,
        component_type: str,
        name: str,
        config: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> BaseComponent:
        """Create a component instance.

        Args:
            component_type: Type of component to create
            name: Name of the component implementation
            config: Configuration dictionary
            **kwargs: Additional arguments passed to constructor

        Returns:
            Component instance

        Raises:
            KeyError: If component type or name not found
        """
        if component_type not in self._components:
            raise KeyError(f"Unknown component type: {component_type}")

        name_lower = name.lower()
        if name_lower not in self._components[component_type]:
            available = list(self._components[component_type].keys())
            raise KeyError(
                f"Unknown {component_type} implementation: {name}. Available: {available}"
            )

        component_class = self._components[component_type][name_lower]
        final_config = {**(config or {}), **kwargs}
        return component_class(name, final_config)

    def list(self, component_type: str) -> list[str]:
        """List available implementations for a component type.

        Args:
            component_type: Type of component

        Returns:
            List of registered names
        """
        if component_type not in self._components:
            return []
        return list(self._components[component_type].keys())

    def has(self, component_type: str, name: str) -> bool:
        """Check if a component is registered.

        Args:
            component_type: Type of component
            name: Component name

        Returns:
            True if registered
        """
        if component_type not in self._components:
            return False
        return name.lower() in self._components[component_type]


# Global registry instance
_registry = Registry()


def get_registry() -> Registry:
    """Get the global registry instance.

    Returns:
        Global Registry instance
    """
    return _registry


def register(
    component_type: str,
    name: str,
) -> Callable[[type[BaseComponent]], type[BaseComponent]]:
    """Decorator to register a component.

    Args:
        component_type: Type of component
        name: Name for this component

    Returns:
        Decorator function
    """

    def decorator(cls: type[BaseComponent]) -> type[BaseComponent]:
        _registry.register(component_type, name, cls)
        return cls

    return decorator


# Import and register built-in components
def _register_builtins() -> None:
    """Register all built-in components."""
    from ai_quant.data.csv_source import CSVDataSource
    from ai_quant.data.multistock_csv import MultiStockCSVDataSource
    from ai_quant.data.sqlite_source import SQLiteDataSource
    from ai_quant.data.t3time_source import T3TimeCSVDataSource
    from ai_quant.strategy.bollinger import BollingerStrategy
    from ai_quant.strategy.ma_cross import MACrossStrategy
    from ai_quant.strategy.rsi import RSIStrategy

    try:
        from ai_quant.strategy.t3time_strategy import T3TimeStrategy

        _registry.register("strategy", "t3time", T3TimeStrategy)
    except ImportError:
        pass
    from ai_quant.analysis.performance import PerformanceAnalyzer
    from ai_quant.execution.backtest import BacktestExecutor
    from ai_quant.risk.full import FullRiskManager
    from ai_quant.risk.simple import SimpleRiskManager

    _registry.register("data_source", "csv", CSVDataSource)
    _registry.register("data_source", "sqlite", SQLiteDataSource)
    _registry.register("data_source", "t3time_csv", T3TimeCSVDataSource)
    _registry.register("data_source", "multistock_csv", MultiStockCSVDataSource)
    _registry.register("strategy", "ma_cross", MACrossStrategy)
    _registry.register("strategy", "rsi", RSIStrategy)
    _registry.register("strategy", "bollinger", BollingerStrategy)
    _registry.register("risk_manager", "simple", SimpleRiskManager)
    _registry.register("risk_manager", "full", FullRiskManager)
    _registry.register("executor", "backtest", BacktestExecutor)
    _registry.register("analyzer", "performance", PerformanceAnalyzer)


# Register built-ins on module import
_register_builtins()


__all__ = [
    "Registry",
    "get_registry",
    "register",
]
