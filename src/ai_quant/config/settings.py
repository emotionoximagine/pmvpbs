"""Configuration settings for the backtesting framework.

This module uses Pydantic Settings for type-safe configuration management
with YAML file loading and environment variable support.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class GlobalConfig(BaseModel):
    """Global backtest configuration.

    Attributes:
        initial_capital: Starting capital for the backtest
        commission_rate: Commission rate (e.g., 0.0003 = 0.03%)
        slippage: Slippage rate for simulated fills (e.g., 0.0001 = 0.01%)
        risk_free_rate: Risk-free rate for Sharpe ratio calculation (e.g., 0.03 = 3%)
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
    """

    initial_capital: float = Field(default=1_000_000.0, gt=0)
    commission_rate: float = Field(default=0.0003, ge=0, le=1)
    slippage: float = Field(default=0.0001, ge=0, le=1)
    risk_free_rate: float = Field(default=0.03, ge=0, le=1)
    log_level: str = Field(default="INFO")

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is one of the allowed values."""
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR"}
        if v.upper() not in allowed:
            raise ValueError(f"log_level must be one of {allowed}")
        return v.upper()

    @field_validator("commission_rate", "slippage")
    @classmethod
    def validate_rates(cls, v: float) -> float:
        """Ensure rates are within reasonable bounds."""
        if v > 0.01:
            raise ValueError(f"Rate {v} seems too high (> 1%)")
        return v


class DataSourceConfig(BaseModel):
    """Data source configuration.

    Attributes:
        name: Data source type name (csv, sqlite)
        params: Source-specific parameters
    """

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class StrategyConfig(BaseModel):
    """Strategy configuration.

    Attributes:
        name: Strategy type name
        params: Strategy-specific parameters
    """

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class RiskManagerConfig(BaseModel):
    """Risk manager configuration.

    Supports two modes:
    - Simple mode: pass a flat dict via `params` (legacy, backward-compatible)
    - Full mode:  pass a structured dict via `full_params` with all risk dimensions

    Attributes:
        name: Risk manager type name
        params: Simple flat parameters (legacy/simple mode)
        full_params: Structured full risk config (six-dimension mode)
    """

    name: str
    params: dict[str, Any] = Field(default_factory=dict)
    full_params: RiskManagerFullConfig | None = None


# ----------------------------------------------------------------------
# ① Pre-trade risk
# ----------------------------------------------------------------------


class PreTradePositionSizingConfig(BaseModel):
    """Position sizing configuration."""

    method: str = Field(default="fixed_fractional")
    risk_per_trade: float = Field(default=0.01, ge=0, le=1)
    max_leverage: float = Field(default=1.0, ge=1.0)
    kelly_fraction: float = Field(default=0.25, ge=0.01, le=1)
    lookback_trades: int = Field(default=100, ge=10)
    target_annual_vol: float = Field(default=0.15, gt=0)
    vol_lookback: int = Field(default=60, ge=5)
    vol_floor: float = Field(default=0.02, gt=0)


class PreTradePositionLimitsConfig(BaseModel):
    """Position limit configuration."""

    max_positions: int = Field(default=10, ge=1)
    max_position_pct: float = Field(default=0.10, ge=0, le=1)
    min_position_pct: float = Field(default=0.01, ge=0, le=1)
    max_sector_pct: float = Field(default=0.30, ge=0, le=1)
    max_gross_exposure: float = Field(default=1.0, ge=0, le=3)
    max_net_exposure: float = Field(default=0.30, ge=-1, le=1)
    min_cash_pct: float = Field(default=0.10, ge=0, le=1)


class PreTradeLiquidityConfig(BaseModel):
    """Liquidity filter configuration."""

    enabled: bool = True
    min_avg_daily_volume: float = Field(default=1_000_000, ge=0)
    max_participation_rate: float = Field(default=0.05, ge=0, le=1)
    min_market_cap: float = Field(default=5_000_000_000, ge=0)


class PreTradeFiltersConfig(BaseModel):
    """Symbol and market filters."""

    enabled: bool = True
    blacklist_symbols: list[str] = Field(default_factory=list)
    blacklist_sectors: list[str] = Field(default_factory=list)
    blacklist_keywords: list[str] = Field(default_factory=list)
    whitelist_enabled: bool = False
    whitelist_symbols: list[str] = Field(default_factory=list)
    exclude_suspended: bool = True
    exclude_limit_up_down: bool = True
    exclude_new_listing_days: int = Field(default=60, ge=0)


class PreTradeConfig(BaseModel):
    """Pre-trade risk layer."""

    enabled: bool = True
    position_sizing: PreTradePositionSizingConfig = Field(
        default_factory=PreTradePositionSizingConfig
    )
    position_limits: PreTradePositionLimitsConfig = Field(
        default_factory=PreTradePositionLimitsConfig
    )
    liquidity: PreTradeLiquidityConfig = Field(default_factory=PreTradeLiquidityConfig)
    filters: PreTradeFiltersConfig = Field(default_factory=PreTradeFiltersConfig)


# ----------------------------------------------------------------------
# ② Stop-loss / take-profit
# ----------------------------------------------------------------------


class StopLossConfig(BaseModel):
    """Stop-loss configuration."""

    enabled: bool = True
    method: str = Field(default="fixed")
    fixed_pct: float = Field(default=0.05, ge=0, le=1)
    atr_period: int = Field(default=14, ge=1)
    atr_multiplier: float = Field(default=2.0, ge=0.1)
    atr_min_stop_pct: float = Field(default=0.02, ge=0)
    atr_max_stop_pct: float = Field(default=0.10, ge=0)
    volatility_lookback: int = Field(default=20, ge=2)
    volatility_multiplier: float = Field(default=1.5, ge=0.1)
    technical_ma_period: int = Field(default=20, ge=1)


class TakeProfitPartialLevelConfig(BaseModel):
    """Single partial take-profit level."""

    at_pct: float
    exit_pct: float


class TakeProfitConfig(BaseModel):
    """Take-profit configuration."""

    enabled: bool = True
    method: str = Field(default="fixed")
    fixed_pct: float = Field(default=0.15, ge=0, le=10)
    risk_reward_ratio: float = Field(default=2.0, ge=0)
    partial_enabled: bool = False
    partial_levels: list[TakeProfitPartialLevelConfig] = Field(default_factory=list)


class TrailingStopConfig(BaseModel):
    """Trailing stop configuration."""

    enabled: bool = False
    method: str = Field(default="pct")
    pct_trail_pct: float = Field(default=0.08, ge=0, le=1)
    pct_activation_pct: float = Field(default=0.05, ge=0, le=1)
    atr_period: int = Field(default=14, ge=1)
    atr_multiplier: float = Field(default=3.0, ge=0.1)
    atr_activation_atr: float = Field(default=1.0, ge=0)


class TimeStopConfig(BaseModel):
    """Time-based stop configuration."""

    enabled: bool = False
    max_holding_days: int = Field(default=30, ge=1)
    reduce_after_days: int = Field(default=20, ge=1)


class StopProfitConfig(BaseModel):
    """Stop-profit layer (aggregates all exit rules)."""

    enabled: bool = True
    stop_loss: StopLossConfig = Field(default_factory=StopLossConfig)
    take_profit: TakeProfitConfig = Field(default_factory=TakeProfitConfig)
    trailing_stop: TrailingStopConfig = Field(default_factory=TrailingStopConfig)
    time_stop: TimeStopConfig = Field(default_factory=TimeStopConfig)


# ----------------------------------------------------------------------
# ③ Circuit breaker
# ----------------------------------------------------------------------


class CircuitBreakerDailyLossConfig(BaseModel):
    """Daily loss circuit breaker."""

    enabled: bool = True
    max_daily_loss_pct: float = Field(default=0.02, ge=0, le=1)
    action: str = Field(default="reduce")
    reduce_pct: float = Field(default=0.50, ge=0, le=1)


class CircuitBreakerWeeklyLossConfig(BaseModel):
    """Weekly loss circuit breaker."""

    enabled: bool = True
    max_weekly_loss_pct: float = Field(default=0.05, ge=0, le=1)
    action: str = Field(default="pause")
    pause_duration_bars: int = Field(default=5, ge=1)


class CircuitBreakerMonthlyLossConfig(BaseModel):
    """Monthly loss circuit breaker."""

    enabled: bool = True
    max_monthly_loss_pct: float = Field(default=0.10, ge=0, le=1)
    action: str = Field(default="pause")
    pause_duration_bars: int = Field(default=20, ge=1)


class CircuitBreakerDrawdownConfig(BaseModel):
    """Drawdown circuit breaker."""

    enabled: bool = True
    max_drawdown_pct: float = Field(default=0.15, ge=0, le=1)
    extreme_drawdown_pct: float = Field(default=0.25, ge=0, le=1)
    cooldown_days: int = Field(default=10, ge=0)
    recovery_enabled: bool = True
    recovery_threshold_pct: float = Field(default=0.05, ge=0, le=1)
    recovery_scale_up_pct: float = Field(default=0.50, ge=0, le=1)


class CircuitBreakerKillSwitchConfig(BaseModel):
    """Kill switch circuit breaker."""

    enabled: bool = True
    consecutive_losses: int = Field(default=8, ge=1)
    max_intraday_trades: int = Field(default=50, ge=1)
    max_intraday_turnover: float = Field(default=5.0, ge=0)
    abnormal_pnl_zscore: float = Field(default=4.0, ge=0)
    action: str = Field(default="liquidate")
    require_manual_reset: bool = False


class CircuitBreakerConfig(BaseModel):
    """Circuit breaker layer (multi-level loss limits)."""

    enabled: bool = True
    daily_loss: CircuitBreakerDailyLossConfig = Field(default_factory=CircuitBreakerDailyLossConfig)
    weekly_loss: CircuitBreakerWeeklyLossConfig = Field(
        default_factory=CircuitBreakerWeeklyLossConfig
    )
    monthly_loss: CircuitBreakerMonthlyLossConfig = Field(
        default_factory=CircuitBreakerMonthlyLossConfig
    )
    drawdown: CircuitBreakerDrawdownConfig = Field(default_factory=CircuitBreakerDrawdownConfig)
    kill_switch: CircuitBreakerKillSwitchConfig = Field(
        default_factory=CircuitBreakerKillSwitchConfig
    )


# ----------------------------------------------------------------------
# ④ Portfolio-level risk
# ----------------------------------------------------------------------


class PortfolioExposureConfig(BaseModel):
    """Portfolio exposure control."""

    enabled: bool = True
    rebalance_frequency: str = Field(default="daily")
    max_gross_exposure: float = Field(default=1.0, ge=0, le=3)
    max_net_exposure: float = Field(default=0.30, ge=-1, le=1)
    enforce_gross_limit: bool = True
    enforce_net_limit: bool = True
    enforce_long_short_balance: bool = True
    max_long_short_ratio: float = Field(default=2.0, ge=0)


class PortfolioConcentrationConfig(BaseModel):
    """Position concentration control."""

    enabled: bool = True
    max_top1_pct: float = Field(default=0.15, ge=0, le=1)
    max_top3_pct: float = Field(default=0.40, ge=0, le=1)
    hhi_limit: float = Field(default=1500, ge=0, le=10000)


class PortfolioCorrelationConfig(BaseModel):
    """Correlation monitoring and enforcement."""

    enabled: bool = True
    max_pairwise_corr: float = Field(default=0.80, ge=0, le=1)
    lookback_days: int = Field(default=60, ge=5)
    rebalance_threshold: float = Field(default=0.85, ge=0, le=1)
    method: str = Field(default="rolling")


class PortfolioFactorExposureConfig(BaseModel):
    """Factor exposure limits."""

    enabled: bool = False
    beta_max: float = Field(default=0.50, ge=0)
    beta_target: float = Field(default=0.0)
    size_max: float = Field(default=0.30, ge=0)
    value_max: float = Field(default=0.30, ge=0)
    momentum_max: float = Field(default=0.30, ge=0)
    volatility_max: float = Field(default=0.30, ge=0)
    neutralization_method: str = Field(default="regression")


class PortfolioRiskBudgetConfig(BaseModel):
    """VaR-based risk budget."""

    enabled: bool = True
    method: str = Field(default="var")
    confidence_level: float = Field(default=0.95, ge=0, le=1)
    horizon_days: int = Field(default=1, ge=1)
    max_daily_var_pct: float = Field(default=0.02, ge=0, le=1)
    max_weekly_var_pct: float = Field(default=0.05, ge=0, le=1)
    max_monthly_var_pct: float = Field(default=0.10, ge=0, le=1)
    var_method: str = Field(default="historical")
    monte_carlo_simulations: int = Field(default=10000, ge=1000)


class PortfolioConfig(BaseModel):
    """Portfolio-level risk layer."""

    enabled: bool = True
    exposure: PortfolioExposureConfig = Field(default_factory=PortfolioExposureConfig)
    concentration: PortfolioConcentrationConfig = Field(
        default_factory=PortfolioConcentrationConfig
    )
    correlation: PortfolioCorrelationConfig = Field(default_factory=PortfolioCorrelationConfig)
    factor_exposure: PortfolioFactorExposureConfig = Field(
        default_factory=PortfolioFactorExposureConfig
    )
    risk_budget: PortfolioRiskBudgetConfig = Field(default_factory=PortfolioRiskBudgetConfig)


# ----------------------------------------------------------------------
# ⑤ Anomaly detection
# ----------------------------------------------------------------------


class AnomalyTradeAnomalyConfig(BaseModel):
    """Trade behavior anomaly detection."""

    enabled: bool = True
    max_order_rate_per_min: int = Field(default=20, ge=1)
    max_cancel_rate: float = Field(default=0.80, ge=0, le=1)
    max_order_size_pct: float = Field(default=0.15, ge=0, le=1)
    detect_pump_dump: bool = True
    pump_dump_window: int = Field(default=5, ge=1)
    pump_dump_threshold: float = Field(default=0.05, ge=0)


class AnomalyPnlAnomalyConfig(BaseModel):
    """PnL anomaly detection."""

    enabled: bool = True
    rolling_window: int = Field(default=60, ge=5)
    zscore_threshold: float = Field(default=3.0, ge=0)
    min_trades_for_stats: int = Field(default=20, ge=1)
    check_drawdown_velocity: bool = True
    max_drawdown_velocity: float = Field(default=0.05, ge=0)


class AnomalyExecutionAnomalyConfig(BaseModel):
    """Execution quality anomaly detection."""

    enabled: bool = True
    max_slippage_pct: float = Field(default=0.005, ge=0, le=1)
    max_fill_delay_seconds: int = Field(default=5, ge=0)
    min_fill_rate: float = Field(default=0.95, ge=0, le=1)
    data_staleness_seconds: int = Field(default=60, ge=0)


class AnomalyConfig(BaseModel):
    """Anomaly detection layer."""

    enabled: bool = True
    trade_anomaly: AnomalyTradeAnomalyConfig = Field(default_factory=AnomalyTradeAnomalyConfig)
    pnl_anomaly: AnomalyPnlAnomalyConfig = Field(default_factory=AnomalyPnlAnomalyConfig)
    execution_anomaly: AnomalyExecutionAnomalyConfig = Field(
        default_factory=AnomalyExecutionAnomalyConfig
    )


# ----------------------------------------------------------------------
# ⑥ Alerting
# ----------------------------------------------------------------------


class AlertingLevelConfig(BaseModel):
    """Single alerting level definition."""

    color: str
    channels: list[str]


class AlertingTriggerConfig(BaseModel):
    """Single alerting trigger definition."""

    level: str
    threshold_pct: float | None = None


class AlertingChannelEmailConfig(BaseModel):
    """Email alerting channel."""

    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    username: str = ""
    password: str = ""
    from_addr: str = ""
    to_addrs: list[str] = Field(default_factory=list)


class AlertingChannelSmsConfig(BaseModel):
    """SMS alerting channel."""

    enabled: bool = False
    provider: str = "twilio"
    api_key: str = ""
    phone_numbers: list[str] = Field(default_factory=list)


class AlertingChannelWebhookConfig(BaseModel):
    """Webhook alerting channel."""

    enabled: bool = False
    url: str = ""
    method: str = "POST"
    timeout_seconds: int = Field(default=5, ge=1)


class AlertingRateLimitConfig(BaseModel):
    """Alert rate limiting."""

    enabled: bool = True
    min_interval_seconds: int = Field(default=60, ge=1)
    max_alerts_per_hour: int = Field(default=30, ge=1)


class AlertingConfig(BaseModel):
    """Alerting layer."""

    levels: dict[str, AlertingLevelConfig] = Field(
        default_factory=lambda: {
            "info": AlertingLevelConfig(color="blue", channels=["log"]),
            "warning": AlertingLevelConfig(color="yellow", channels=["log", "console"]),
            "alert": AlertingLevelConfig(color="orange", channels=["log", "console", "email"]),
            "critical": AlertingLevelConfig(
                color="red", channels=["log", "console", "email", "sms", "webhook"]
            ),
        }
    )
    triggers: dict[str, AlertingTriggerConfig] = Field(
        default_factory=lambda: {
            "daily_loss_warning": AlertingTriggerConfig(level="warning", threshold_pct=0.015),
            "max_drawdown_warning": AlertingTriggerConfig(level="warning", threshold_pct=0.12),
            "liquidity_warning": AlertingTriggerConfig(level="warning"),
            "execution_anomaly": AlertingTriggerConfig(level="alert"),
            "kill_switch_triggered": AlertingTriggerConfig(level="critical"),
        }
    )
    channels: dict[str, Any] = Field(default_factory=dict)
    rate_limit: AlertingRateLimitConfig = Field(default_factory=AlertingRateLimitConfig)


# ----------------------------------------------------------------------
# Top-level composite risk config
# ----------------------------------------------------------------------


class RiskManagerFullConfig(BaseModel):
    """Complete production-grade risk configuration.

    Aggregates all six risk dimensions:
    1. Pre-trade risk (position sizing, limits, liquidity, filters)
    2. Stop-loss / take-profit (fixed, ATR, trailing, time-based)
    3. Circuit breaker (daily / weekly / monthly loss + drawdown + kill switch)
    4. Portfolio-level risk (exposure, concentration, correlation, factor, VaR)
    5. Anomaly detection (trade, PnL, execution)
    6. Alerting (multi-level, multi-channel, rate-limited)
    """

    enabled: bool = True
    fail_safe: str = Field(default="deny")
    audit_log: str = ""
    log_blocked_signals: bool = True
    log_passed_orders: bool = False

    pre_trade: PreTradeConfig = Field(default_factory=PreTradeConfig)
    stop_profit: StopProfitConfig = Field(default_factory=StopProfitConfig)
    circuit_breaker: CircuitBreakerConfig = Field(default_factory=CircuitBreakerConfig)
    portfolio: PortfolioConfig = Field(default_factory=PortfolioConfig)
    anomaly: AnomalyConfig = Field(default_factory=AnomalyConfig)
    alerting: AlertingConfig = Field(default_factory=AlertingConfig)

    # Convenience aliases — mirror stop_profit sub-configs for cleaner access
    @property
    def stop_loss(self) -> StopLossConfig:
        return self.stop_profit.stop_loss

    @property
    def take_profit(self) -> TakeProfitConfig:
        return self.stop_profit.take_profit

    @property
    def trailing_stop(self) -> TrailingStopConfig:
        return self.stop_profit.trailing_stop

    @property
    def time_stop(self) -> TimeStopConfig:
        return self.stop_profit.time_stop


class ExecutorConfig(BaseModel):
    """Executor configuration.

    Attributes:
        name: Executor type name
        params: Executor-specific parameters
    """

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class AnalyzerConfig(BaseModel):
    """Analyzer configuration.

    Attributes:
        name: Analyzer type name
        params: Analyzer-specific parameters
    """

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class OutputConfig(BaseModel):
    """Output configuration.

    Attributes:
        console: Whether to print results to console
        json_path: Path for JSON output file (optional)
        html_report: Path for HTML report file (optional)
        risk_report: Path for risk-specific HTML report (optional)
    """

    console: bool = True
    json_path: str | None = None
    html_report: str | None = None
    risk_report: str | None = None
    multi_stock_report: str | None = None


@dataclass
class BacktestConfig:
    """Complete backtest configuration.

    Container for all configuration sections of a backtest run.
    Loaded from YAML files or constructed programmatically.

    Attributes:
        global_settings: Global configuration
        data_source: Data source configuration
        risk_manager: Risk manager configuration
        executor: Executor configuration
        strategies: List of strategy configurations
        analyzers: List of analyzer configurations
        output: Output configuration
    """

    global_settings: GlobalConfig
    data_source: DataSourceConfig
    risk_manager: RiskManagerConfig
    executor: ExecutorConfig
    strategies: list[StrategyConfig] = field(default_factory=list)
    analyzers: list[AnalyzerConfig] = field(default_factory=list)
    output: OutputConfig = field(default_factory=OutputConfig)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BacktestConfig:
        """Create configuration from dictionary.

        Args:
            data: Configuration dictionary

        Returns:
            BacktestConfig instance
        """
        risk_data = data.get("risk_manager", {})
        risk_params = risk_data.get("params", {})

        # Support structured full_params in risk_manager block
        if "full_params" in risk_data:
            risk_full = RiskManagerFullConfig(**risk_data["full_params"])
        else:
            risk_full = None

        return cls(
            global_settings=GlobalConfig(**data.get("global", {})),
            data_source=DataSourceConfig(**data.get("data_source", {})),
            strategies=[StrategyConfig(**s) for s in data.get("strategies", [])],
            risk_manager=RiskManagerConfig(
                name=risk_data.get("name", "simple"),
                params=risk_params,
                full_params=risk_full,
            ),
            executor=ExecutorConfig(**data.get("executor", {})),
            analyzers=[AnalyzerConfig(**a) for a in data.get("analyzers", [])],
            output=OutputConfig(**data.get("output", {})),
        )


def load_config_from_yaml(file_path: str | Path) -> BacktestConfig:
    """Load configuration from a YAML file.

    Args:
        file_path: Path to YAML configuration file

    Returns:
        BacktestConfig instance

    Raises:
        FileNotFoundError: If file doesn't exist
        yaml.YAMLError: If YAML is invalid
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    return BacktestConfig.from_dict(data)


__all__ = [
    "GlobalConfig",
    "DataSourceConfig",
    "StrategyConfig",
    "RiskManagerConfig",
    "ExecutorConfig",
    "AnalyzerConfig",
    "OutputConfig",
    "BacktestConfig",
    "load_config_from_yaml",
    # Full risk config schemas
    "RiskManagerFullConfig",
    "PreTradeConfig",
    "StopProfitConfig",
    "CircuitBreakerConfig",
    "PortfolioConfig",
    "AnomalyConfig",
    "AlertingConfig",
]
