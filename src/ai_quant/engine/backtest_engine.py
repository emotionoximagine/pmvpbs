# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Backtest engine implementation.

The Engine is the central coordinator that orchestrates all framework
components, manages the event loop, and produces results.
"""

from __future__ import annotations

from typing import Any

from ai_quant.analysis.base import Analyzer
from ai_quant.config import BacktestConfig
from ai_quant.config.logging import get_logger
from ai_quant.core.component import BaseComponent
from ai_quant.core.events import (
    Event,
    EventBus,
    EventType,
)
from ai_quant.execution.backtest import BacktestExecutor
from ai_quant.portfolio.manager import Portfolio
from ai_quant.registry import get_registry


class BacktestEngine:
    """Main backtest engine coordinating all components.

    The Engine:
    1. Loads and validates configuration
    2. Creates components via the Registry
    3. Wires components together with EventBus
    4. Runs the event loop
    5. Collects and outputs results

    Usage:
        ```python
        config = load_config_from_yaml("config.yaml")
        engine = BacktestEngine(config)
        results = engine.run()
        ```
    """

    def __init__(self, config: BacktestConfig) -> None:
        """Initialize the engine.

        Args:
            config: Backtest configuration
        """
        self.config = config
        self.logger = get_logger("engine")

        self.event_bus = EventBus(history_size=0)
        self.portfolio = Portfolio(config.global_settings.initial_capital)
        self.strategies: list[BaseComponent] = []
        self.analyzers: list[Analyzer] = []
        self.data_source: BaseComponent | None = None
        self.risk_manager: BaseComponent | None = None
        self.executor: BacktestExecutor | None = None

        self._components: list[BaseComponent] = []
        self._bar_count = 0
        self._results: dict[str, Any] = {}
        self._risk_events: list[dict[str, Any]] = []

    def setup(self) -> None:
        """Set up all components from configuration."""
        registry = get_registry()
        self.logger.info("Setting up backtest engine")

        self.data_source = registry.create(
            "data_source",
            self.config.data_source.name,
            self.config.data_source.params,
        )

        self.strategies = [
            registry.create("strategy", s.name, s.params) for s in self.config.strategies
        ]

        self.risk_manager = registry.create(
            "risk_manager",
            self.config.risk_manager.name,
            self.config.risk_manager.params,
            _full_params=self.config.risk_manager.full_params,
        )

        self.executor = registry.create(
            "executor",
            self.config.executor.name,
            self.config.executor.params,
        )

        self.analyzers = [
            registry.create("analyzer", a.name, a.params) for a in self.config.analyzers
        ]

        self._components = [
            self.data_source,
            self.risk_manager,
            self.executor,
            *self.strategies,
            *self.analyzers,
        ]

        for strategy in self.strategies:
            strategy.set_strategy_name(strategy.name)

        self._wire_components()
        self._initialize_components()

        self.logger.info(
            "Engine setup complete",
            strategies=len(self.strategies),
            analyzers=len(self.analyzers),
        )

    def _wire_components(self) -> None:
        """Wire components together with EventBus and dependencies."""
        for component in self._components:
            component.set_event_bus(self.event_bus)
            component.set_logger(get_logger(component.name))

        if self.risk_manager:
            self.risk_manager.set_portfolio(self.portfolio)

        self.event_bus.subscribe(EventType.BAR, self._on_bar)
        self.event_bus.subscribe(EventType.SIGNAL, self._on_signal)
        self.event_bus.subscribe(EventType.ORDER, self._on_order)
        self.event_bus.subscribe(EventType.FILL, self._on_fill)
        self.event_bus.subscribe(EventType.BACKTEST_END, self._on_backtest_end)
        self.event_bus.subscribe(EventType.RISK, self._on_risk)

    def _initialize_components(self) -> None:
        """Initialize all components in order."""
        for component in self._components:
            component.on_init()

        for component in self._components:
            component.on_start()

        for analyzer in self.analyzers:
            analyzer.set_initial_capital(self.config.global_settings.initial_capital)

    def run(self) -> dict[str, Any]:
        """Run the backtest.

        Returns:
            Dictionary with results from all analyzers
        """
        self.logger.info(
            "Starting backtest",
            initial_capital=self.config.global_settings.initial_capital,
        )

        try:
            self.data_source.load()
        except Exception as e:
            self.logger.error("Backtest failed", error=str(e))
            raise

        for component in reversed(self._components):
            component.on_stop()

        self._results = self._collect_results()
        self._output_results()

        self.logger.info(
            "Backtest complete",
            final_equity=self._results.get("final_equity", 0),
        )

        return self._results

    def _on_bar(self, event: Event) -> None:
        """Handle BAR event."""
        from ai_quant.core.events import BarEventData

        data = event.data
        if not isinstance(data, BarEventData):
            return

        bar = data.bar
        self._bar_count += 1

        self.portfolio.on_bar(bar)

        # Risk manager processes bar for stop-loss / CB / portfolio checks
        if self.risk_manager and hasattr(self.risk_manager, "on_bar"):
            self.risk_manager.on_bar(bar)

        for strategy in self.strategies:
            strategy.on_bar(bar)

        if self.executor:
            self.executor.on_bar(bar)

        # Mark-to-market equity after fills that may occur on this bar.
        equity = self.portfolio.get_equity()
        for analyzer in self.analyzers:
            if hasattr(analyzer, "update_equity"):
                analyzer.update_equity(equity)
            analyzer.on_bar(bar)

    def _on_signal(self, event: Event) -> None:
        """Handle SIGNAL event."""
        from ai_quant.core.events import SignalEventData

        data = event.data
        if not isinstance(data, SignalEventData):
            return

        signal = data.signal

        if self.risk_manager:
            self.risk_manager.on_signal(signal)

    def _on_order(self, event: Event) -> None:
        """Handle ORDER event."""
        from ai_quant.core.events import OrderEventData

        data = event.data
        if not isinstance(data, OrderEventData):
            return

        order = data.order
        if self.executor:
            self.executor._pending_orders[order.symbol] = order

    def _on_fill(self, event: Event) -> None:
        """Handle FILL event."""
        from ai_quant.core.events import FillEventData

        data = event.data
        if not isinstance(data, FillEventData):
            return

        fill = data.fill
        self.portfolio.on_fill(fill)

        if self.risk_manager and hasattr(self.risk_manager, "on_fill"):
            self.risk_manager.on_fill(fill)

        for analyzer in self.analyzers:
            analyzer.on_fill(fill)

    def _on_backtest_end(self, event: Event) -> None:
        """Handle BACKTEST_END event."""
        # Ensure the equity curve ends at the true final portfolio value.
        self.portfolio.finalize()
        closed_trades = [t for t in self.portfolio.get_trades() if t.is_closed]
        for analyzer in self.analyzers:
            if hasattr(analyzer, "sync_trades"):
                analyzer.sync_trades(closed_trades)
            analyzer.on_backtest_end()

        # Collect risk events from FullRiskManager
        if self.risk_manager and hasattr(self.risk_manager, "risk_events"):
            self._risk_events = list(self.risk_manager.risk_events)

    def _on_risk(self, event: Event) -> None:
        """Handle RISK event from the event bus."""
        from ai_quant.core.events import RiskEventData

        data = event.data
        if not isinstance(data, RiskEventData):
            return
        self._risk_events.append(
            {
                "timestamp": event.timestamp.isoformat(),
                "level": data.level,
                "rule": data.rule,
                "message": data.message,
                "details": data.details or {},
            }
        )

    def _collect_results(self) -> dict[str, Any]:
        """Collect results from all analyzers."""
        results: dict[str, Any] = {
            "bar_count": self._bar_count,
            "portfolio_summary": self.portfolio.get_summary(),
            "final_equity": self.portfolio.get_equity(),
            "risk_events": list(self._risk_events),
        }

        for analyzer in self.analyzers:
            analyzer_results = analyzer.get_results()
            results[analyzer.name] = analyzer_results

        return results

    def _output_results(self) -> None:
        """Output results based on configuration."""
        if self.config.output.console:
            self._print_results()

        if self.config.output.json_path:
            import json
            from pathlib import Path

            json_path = Path(self.config.output.json_path)
            json_path.parent.mkdir(parents=True, exist_ok=True)
            with open(json_path, "w") as f:
                json.dump(self._results, f, indent=2, default=str)
            self.logger.info("Results saved to JSON", path=str(json_path))

        if self.config.output.html_report:
            from ai_quant.reporting import generate_html_report

            generate_html_report(
                self.config,
                self.portfolio,
                self._results,
                self.config.output.html_report,
            )
            self.logger.info(
                "HTML report generated",
                path=self.config.output.html_report,
            )

        if self.config.output.risk_report:
            from ai_quant.reporting import generate_risk_report

            generate_risk_report(
                self.config,
                self.portfolio,
                self._results,
                self.config.output.risk_report,
                risk_events=self._risk_events,
            )
            self.logger.info(
                "Risk report generated",
                path=self.config.output.risk_report,
            )

        if self.config.output.multi_stock_report:
            from ai_quant.reporting.multi_stock_report import (
                generate_multi_stock_report,
            )

            generate_multi_stock_report(
                self.config,
                self.portfolio,
                self._results,
                self.config.output.multi_stock_report,
                self.portfolio.get_equity_history(),
            )
            self.logger.info(
                "Multi-stock report generated",
                path=self.config.output.multi_stock_report,
            )

    def _print_results(self) -> None:
        """Print results to console."""
        print("\n" + "=" * 60)
        print("BACKTEST RESULTS")
        print("=" * 60)

        portfolio = self._results.get("portfolio_summary", {})
        print("\nPortfolio:")
        print(f"  Initial Capital: ${portfolio.get('initial_capital', 0):,.2f}")
        print(f"  Final Equity:   ${self._results.get('final_equity', 0):,.2f}")
        print(f"  Total Return:   {portfolio.get('total_return_pct', 0):.2f}%")
        print(f"  Total Trades:   {portfolio.get('total_trades', 0)}")

        perf = self._results.get("performance", {})
        if perf:
            print("\nRisk Metrics:")
            print(f"  Max Drawdown:    {perf.get('max_drawdown_pct', 0):.2f}%")
            print(f"  Sharpe Ratio:    {perf.get('sharpe_ratio', 0):.2f}")
            print(f"  Sortino Ratio:  {perf.get('sortino_ratio', 0):.2f}")
            print(f"  Calmar Ratio:   {perf.get('calmar_ratio', 0):.2f}")

            print("\nTrade Statistics:")
            print(f"  Win Rate:       {perf.get('win_rate', 0) * 100:.1f}%")
            print(f"  Profit Factor:  {perf.get('profit_factor', 0):.2f}")
            print(f"  Avg Win:        ${perf.get('avg_win', 0):,.2f}")
            print(f"  Avg Loss:       ${perf.get('avg_loss', 0):,.2f}")

        print("\n" + "=" * 60 + "\n")


__all__ = [
    "BacktestEngine",
]
