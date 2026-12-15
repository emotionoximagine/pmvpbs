# ARCHITECTURE.md — AI Quant Framework 系统架构

> 本文档是项目的权威架构指南，供 AI Agent 和开发者参考。

---

## 1. 架构总览

AI Quant Framework 是**事件驱动**的量化交易回测框架，采用 6 层流水线架构（加报告层共 7 个组件）：

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  DataSource  ──▶  Strategy  ──▶  RiskManager  ──▶  Executor  ──▶  Portfolio │
│       │                                                        │             │
│       │                     EventBus (发布 / 订阅)              │             │
│       ▼                                                        ▼             │
│   BarEvent           ◀── SignalEvent / OrderEvent / FillEvent ───▶   Equity │
│                                                                         │
│                      Analyzer  ──▶  Reporting                                │
└─────────────────────────────────────────────────────────────────────────────┘
```

各层**不直接调用**，通过 `EventBus` 消息总线通信，实现完全的解耦。

---

## 2. 事件总线

### 事件类型

| 事件 | 发布者 | 订阅者 | 数据载荷 |
|------|--------|--------|----------|
| `BAR` | DataSource | Portfolio、RiskManager、Strategy、Executor、Analyzer | `Bar` |
| `SIGNAL` | Strategy | RiskManager | `Signal` |
| `ORDER` | RiskManager | Executor | `Order` |
| `FILL` | Executor | Portfolio、Analyzer、RiskManager | `Fill` |
| `BACKTEST_END` | DataSource | Engine | — |
| `MARKET_CLOSE` | DataSource | Portfolio | `datetime` |
| `RISK` | RiskManager | Engine | `{"timestamp","level","rule","message","details"}` |

### EventBus API

```python
bus.subscribe(EventType.BAR, on_bar_handler)
bus.publish(BarEvent(data=BarEventData(bar=bar)))
bus.get_history()  # 可选：保留事件历史用于回放/调试
```

---

## 3. 各层职责

### 3.1 DataSource（数据层）

负责加载历史行情数据，按时间顺序发布 `BarEvent`。

| 实现 | 名称 | 说明 |
|------|------|------|
| `CSVDataSource` | `csv` | 解析任意列名的 CSV（自动检测 OHLCV 列） |
| `SQLiteDataSource` | `sqlite` | 从 SQLite 读取，支持 daily/minute 两种粒度 |
| `MultiStockCSVDataSource` | `multistock_csv` | 宽格式 CSV（每行含多标的），同一天全部标的先发完再推进 |
| `T3TimeCSVDataSource` | `t3time_csv` | 加载 T3Time h5 嵌入向量 + 价格 CSV，支持 train/val/test 分割 |

### 3.2 Strategy（策略层）

接收 `BarEvent`，计算指标，发出 `SignalEvent`（LONG / SHORT / FLAT）。

| 实现 | 名称 | 逻辑 |
|------|------|------|
| `MACrossStrategy` | `ma_cross` | 快线金叉买入，死叉平仓 |
| `RSIStrategy` | `rsi` | RSI 超卖买入，超买平仓 |
| `BollingerStrategy` | `bollinger` | 价格触及下轨买入，上轨平仓 |
| `T3TimeStrategy` | `t3time` | PyTorch 三模态预测模型，置信度过滤信号（需 PyTorch） |

策略按标的维护独立状态（`_SymbolState`），支持多标的同时回测。

### 3.3 RiskManager（风控层）

接收 `SignalEvent`，验证信号、计算仓位，发出 `OrderEvent`。

**SimpleRiskManager（`simple`）**：
- 固定比例仓位 + 止损止盈 + 最大持仓数 + 回撤熔断

**FullRiskManager（`full`）** — 六维风控体系：

| 维度 | 子模块 | 说明 |
|------|--------|------|
| ① 事前风控 | `PreTrade*Config` | 仓位方法、最大持仓、单仓上限、现金储备 |
| ② 止损止盈 | `StopProfit*Config` | 固定/ATR 止损、固定/风险回报止盈、跟踪止损、时间止损 |
| ③ 熔断机制 | `CircuitBreaker*Config` | 日/周/月亏损、回撤熔断、一键熔断 |
| ④ 组合风控 | `Portfolio*Config` | 敞口、集中度（HHI/Top1）、相关性、VaR（历史法） |
| ⑤ 异常检测 | `Anomaly*Config` | PnL Z-score、胜率连亏、成交率/滑点 |
| ⑥ 告警 | `AlertingConfig` | 四级告警（info/warning/alert/critical）+ 多通道（log/console/email/sms/webhook） |

### 3.4 Executor（执行层）

接收 `OrderEvent`，以**下一根 K 线开盘价 + 滑点**模拟成交，发出 `FillEvent`。

- 市价单：下一根 K 线开盘价执行，加入可配置滑点
- 限价单：若次根 K 线触价则成交

### 3.5 Portfolio（组合层）

接收 `FillEvent` 和 `BarEvent`：

- 维护多头 / 空头 / 空仓状态
- 逐笔记录交易生命周期（开仓 → 平仓 + PnL）
- **盯市权益曲线**（每根 K 线更新一次 = 现金 + 持仓市值）

> 关键原则：所有风险指标（最大回撤、夏普比率等）均基于 Portfolio 盯市权益计算，而非成交现金流。

### 3.6 Analyzer（分析层）

接收权益更新，输出性能指标：

| 指标 | 说明 |
|------|------|
| 总收益率 / 年化收益率 | 区间总收益及年化 |
| 波动率 / 夏普比率 / 索提诺比率 | 风险调整后收益 |
| 最大回撤 / 卡玛比率 | 下行风险 |
| 胜率 / 盈亏比 / 平均持仓周期 | 交易统计 |
| 信号指标 | 精确率、召回率、F1、SNR、混淆矩阵 |
| 基准对比 | Alpha、Beta、信息比率、跟踪误差、R² |

### 3.7 Reporting（报告层）

回测结束后，根据配置输出：

| 输出 | 入口函数 |
|------|----------|
| 控制台打印 | `_print_results()` |
| JSON 文件 | `report_builder.build_report_data()` |
| HTML 仪表盘 | `html_generator.generate_html_report()` |
| 风控报告 HTML | `risk_html_generator.generate_risk_report()` |
| 多股票报告 | `multi_stock_report.generate_multi_stock_report()` |

HTML 生成流程：

```
报告数据 dict
  └─▶ build_report_data()      构建结构化 JSON
            └─▶ _render_dashboard()  读取 static/dashboard.html
                        ├─ 注入 CSS（static/dashboard.css）
                        ├─ 注入 JS（static/dashboard.js）
                        └─ 嵌入 JSON 数据 → 单文件 HTML
```

---

## 4. 核心模型（core/models.py）

```python
@dataclass(frozen=True, slots=True)
class Bar:
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True, slots=True)
class Signal:
    timestamp: datetime
    symbol: str
    direction: Direction
    strength: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Order:
    timestamp: datetime
    symbol: str
    direction: Direction
    quantity: float
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None


@dataclass(frozen=True, slots=True)
class Fill:
    timestamp: datetime
    symbol: str
    direction: Direction
    quantity: float
    price: float
    commission: float = 0.0


@dataclass
class Position:
    symbol: str
    quantity: float = 0.0
    avg_price: float = 0.0


@dataclass
class Trade:
    symbol: str
    entry_time: datetime
    entry_price: float
    quantity: float
    exit_time: datetime | None = None
    exit_price: float | None = None
    pnl: float = 0.0
    pnl_pct: float = 0.0
    bars_held: int = 0
    commission: float = 0.0
    direction: Direction = Direction.LONG


class Direction(str, Enum):
    LONG = "long"
    SHORT = "short"
    CLOSE = "close"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
```

---

## 5. 配置系统

所有参数通过 YAML 驱动，Pydantic 校验：

```yaml
global:
  initial_capital: 1000000
  commission_rate: 0.0003
  slippage: 0.0001
  risk_free_rate: 0.03

data_source:
  name: sqlite
  params:
    db_path: ./data/hs300.db
    symbol: "000001.SZ"

strategies:
  - name: ma_cross
    params:
      fast_period: 5
      slow_period: 20

risk_manager:
  name: full                    # 或 simple
  params:
    stop_loss_pct: 0.05
    take_profit_pct: 0.15
  # full_params:               # FullRiskManager 六维配置
  #   pre_trade: {...}
  #   circuit_breaker: {...}
  #   portfolio: {...}
  #   anomaly: {...}
  #   alerting: {...}

executor:
  name: backtest
  params:
    commission_rate: 0.0003
    slippage: 0.0001

output:
  console: true
  json_path: output/report.json
  html_report: output/report.html
  risk_report: output/risk_report.html        # FullRiskManager 时生效
  multi_stock_report: output/multi_stock.html # 多标的时生效
```

加载方式：
```python
from ai_quant.config import load_config_from_yaml

config = load_config_from_yaml("src/ai_quant/config.yaml")
```

---

## 6. 引擎生命周期

```
BacktestEngine(config)
    │
    ▼
setup()
    ├─ Registry.create() 创建所有组件
    ├─ 注入 event_bus / logger / portfolio 引用
    └─ 订阅所有事件到 Engine 处理函数
    │
    ▼
run()
    └─ data_source.load()
          └─ EventBus 触发链：
              BAR ─▶ Portfolio.on_bar()
                    ─▶ RiskManager.on_bar()
                    ─▶ Strategy.on_bar()  ×N
                    ─▶ Executor.on_bar()
                    ─▶ Analyzer.update_equity()
    │
    ▼
component.on_stop()  （反向顺序）
    │
    ▼
_collect_results()
    ├─ portfolio.get_summary()
    ├─ analyzer.get_results()
    └─ risk_events（来自 FullRiskManager）
    │
    ▼
_output_results()  （console / JSON / HTML）
```

---

## 7. 目录结构

```
src/ai_quant/
├── main.py                          # CLI 入口
├── registry.py                      # 插件注册表
├── config.yaml                      # 默认配置
│
├── core/
│   ├── models.py                    # Bar, Signal, Order, Fill, Trade, Direction, OrderType
│   ├── events.py                    # EventType, Event, EventBus, 事件工厂函数
│   ├── component.py                 # BaseComponent, 生命周期钩子
│   └── exceptions.py                # DataError
│
├── config/
│   ├── settings.py                  # Pydantic 配置模型（Global / Strategy / Risk / Output …）
│   └── logging.py                   # structlog 初始化
│
├── data/
│   ├── base.py                     # DataSource 抽象基类
│   ├── csv_source.py               # CSVDataSource
│   ├── sqlite_source.py            # SQLiteDataSource
│   ├── t3time_source.py            # T3TimeCSVDataSource
│   └── multistock_csv.py           # MultiStockCSVDataSource
│
├── strategy/
│   ├── base.py                     # Strategy, MultiSignalStrategy 抽象基类
│   ├── ma_cross.py                 # MACrossStrategy
│   ├── rsi.py                      # RSIStrategy
│   ├── bollinger.py                # BollingerStrategy
│   └── t3time_strategy.py          # T3TimeStrategy
│
├── risk/
│   ├── base.py                     # RiskManager 抽象基类
│   ├── simple.py                   # SimpleRiskManager
│   └── full.py                     # FullRiskManager（六维风控）
│
├── execution/
│   ├── base.py                     # Executor 抽象基类
│   └── backtest.py                 # BacktestExecutor
│
├── portfolio/
│   └── manager.py                  # Portfolio（盯市权益、持仓、交易）
│
├── analysis/
│   ├── base.py                     # Analyzer 抽象基类
│   └── performance.py              # PerformanceAnalyzer
│
├── reporting/
│   ├── report_builder.py           # 构建标准报告 JSON
│   ├── html_generator.py            # 生成 HTML 仪表盘
│   ├── risk_report_builder.py      # 构建风控报告 JSON
│   ├── risk_html_generator.py      # 生成风控 HTML
│   ├── multi_stock_report.py       # 多股票报告
│   └── static/
│       ├── dashboard.html          # 模板（含 __CSS__ / __JS__ / __REPORT_DATA__ 占位符）
│       ├── dashboard.css           # 样式源码
│       ├── dashboard.js            # 渲染逻辑源码
│       ├── risk_report.html        # 风控模板
│       ├── risk_report.css         # 风控样式
│       └── risk_report.js          # 风控渲染逻辑
│
└── engine/
    └── backtest_engine.py          # BacktestEngine（中央协调器）
```

---

## 8. 设计原则

1. **事件驱动解耦** — 组件间无直接调用，切换数据源或策略无需修改其他层
2. **插件注册机制** — YAML `name` 字段映射到注册类，支持零代码扩展
3. **配置驱动** — 所有参数通过 YAML，无需改代码即可切换策略或风控模式
4. **盯市权益** — 回撤 / 夏普均基于 Portfolio 权益曲线，避免成交现金流失真
5. **不可变模型** — 所有事件对象使用 `frozen=True` dataclass，保证线程安全
6. **完整测试覆盖** — 策略 / 风控 / 执行均有单元测试

---

## 9. 扩展指南

### 新增数据源
1. 继承 `DataSource`（`data/base.py`）
2. 实现 `load()`，按时间顺序发布 `BarEvent`
3. 用 `@register("data_source", "your_name")` 注册

### 新增策略
1. 继承 `Strategy`（`strategy/base.py`）
2. 实现 `on_bar(bar)`，调用 `emit_signal(direction, strength)`
3. 用 `@register("strategy", "your_name")` 注册

### 新增风控规则
1. 继承 `RiskManager`（`risk/base.py`）
2. 实现 `on_bar`、`on_signal`、`on_fill` 中的风控逻辑
3. 用 `@register("risk_manager", "your_name")` 注册

---

*本文档由 AI Agent 维护，与代码同步。*
*Last updated: 2026-08-30*
