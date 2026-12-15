# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Abstract base class for data sources.

This module defines the DataSource abstract class that all data source
implementations must inherit from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ai_quant.core.component import BaseComponent


if TYPE_CHECKING:
    pass


class DataSource(BaseComponent, ABC):
    """Abstract base class for all data sources.

    Data sources are responsible for loading historical or simulated
    market data and publishing BarEvents to the event bus.

    Concrete implementations:
    - CSVDataSource: Loads data from CSV files

    Usage:
        ```python
        source = CSVDataSource("csv", {"file_path": "data.csv"})
        source.on_init()
        source.load()  # Publishes BarEvents to event bus
        source.on_stop()
        ```
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize the data source.

        Args:
            name: Data source name (e.g., "csv")
            config: Configuration parameters
        """
        super().__init__(name, config)

    def on_init(self) -> None:
        """Initialize the data source.

        Called once before loading begins. Use to:
        - Validate configuration
        - Open file handles or connections
        - Set up data buffers
        """
        pass

    def on_start(self) -> None:
        """Start the data source.

        Called after on_init, before load(). Use for:
        - Warming up cached data
        - Initializing streaming connections
        """
        pass

    @abstractmethod
    def load(self) -> None:
        """Load and publish bar data.

        This is the main method that drives the backtest loop.
        Implementations should:
        1. Load or generate bar data sequentially
        2. Publish a BarEvent for each bar via event_bus
        3. Publish a BACKTEST_END event when complete

        The event_bus is automatically injected before on_init is called.
        """
        ...

    def on_stop(self) -> None:
        """Stop the data source and clean up resources.

        Called after the backtest ends. Use to:
        - Close file handles
        - Close database connections
        - Flush buffers
        """
        pass


__all__ = [
    "DataSource",
]
