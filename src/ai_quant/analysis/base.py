# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Abstract base class for analyzers.

This module defines the Analyzer abstract class that all analysis
implementations must inherit from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ai_quant.core.component import BaseComponent
from ai_quant.core.models import Bar, Fill


if TYPE_CHECKING:
    pass


class Analyzer(BaseComponent, ABC):
    """Abstract base class for all analyzers.

    Analyzers collect data during the backtest and compute
    performance metrics at the end.

    Key Responsibilities:
    - Collect trade and bar data
    - Calculate performance metrics
    - Generate reports

    Usage:
        ```python
        class MyAnalyzer(Analyzer):
            def on_fill(self, fill: Fill):
                self._collect_fill(fill)

            def on_bar(self, bar: Bar):
                self._update_metrics(bar)

            def get_results(self) -> dict:
                return self._calculate_metrics()
        ```
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize the analyzer.

        Args:
            name: Analyzer name
            config: Analysis configuration
        """
        super().__init__(name, config)

    def on_init(self) -> None:
        """Initialize the analyzer.

        Override to:
        - Initialize data collection structures
        - Set up calculation parameters
        """
        pass

    @abstractmethod
    def on_bar(self, bar: Bar) -> None:
        """Process a bar for analysis.

        Args:
            bar: Current bar
        """
        ...

    @abstractmethod
    def on_fill(self, fill: Fill) -> None:
        """Process a fill for analysis.

        Args:
            fill: Execution fill
        """
        ...

    @abstractmethod
    def get_results(self) -> dict:
        """Get analysis results.

        Returns:
            Dictionary with computed metrics
        """
        ...

    def on_backtest_end(self) -> None:
        """Called when backtest ends.

        Override to:
        - Finalize calculations
        - Generate reports
        """
        pass


__all__ = [
    "Analyzer",
]
