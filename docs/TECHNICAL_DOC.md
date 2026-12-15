# AI Quant Framework 技术文档

> 本文档详细解释量化交易回测框架的架构原理、核心设计、运行流程及扩展方法，供技术人员核验和改进。

---

## 目录

1. [项目概述](#1-项目概述)
2. [架构设计](#2-架构设计)
3. [核心模块详解](#3-核心模块详解)
4. [事件系统](#4-事件系统)
5. [数据流程](#5-数据流程)
6. [运行流程](#6-运行流程)
7. [配置系统](#7-配置系统)
8. [插件机制](#8-插件机制)
9. [扩展指南](#9-扩展指南)
10. [测试验证](#10-测试验证)

---

## 1. 项目概述

### 1.1 项目定位

`AI Quant Framework` 是一个**事件驱动的量化交易回测框架**，采用插件化架构，支持灵活配置。

### 1.2 核心特性

| 特性 | 说明 |
|------|------|
| 事件驱动 | 组件间通过 EventBus 解耦通信 |
| 插件架构 | 通过 Registry 实现组件动态注册 |
| 配置驱动 | 所有参数通过 YAML 配置 |
| 多数据源 | CSV / SQLite / T3Time CSV+Embedding |
| AI 策略 | T3Time TriModal（可选 torch） |
| 可视化 | HTML Dashboard（Chart.js） |
| 盯市净值 | 回撤等指标基于 Portfolio 权益曲线 |
| 类型安全 | 完整类型注解，支持 mypy 检查 |
| 不可变数据 | 核心模型使用 frozen dataclass |

### 1.3 依赖环境

- Python 3.11+
- pydantic >= 2.0（配置验证）
- structlog >= 24.0（结构化日志）
- pyyaml >= 6.0（配置解析）
- numpy >= 1.26、pandas >= 2.0、h5py >= 3.10
- 可选 `[t3time]`：torch、einops（T3Time 推理）

---

## 2. 架构设计

### 2.1 分层架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        BacktestEngine                            │
│                      (引擎/编排器)                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐
│  │  Data   │  │Strategy │→→→│  Risk   │→→→│Execution│→→→│Portfolio│
│  │  Layer  │  │  Layer  │  │  Layer  │  │  Layer  │  │  Layer  │
│  └────┬────┘  └────┬────┘  └────┬────┘  └────┬────┘  └────┬────┘
│       │            │            │            │            │
│       ↓            ↓            ↓            ↓            ↓
│  ┌─────────────────────────────────────────────────────────────┐
│  │                      EventBus (事件总线)                      │
│  │     BarEvent | SignalEvent | OrderEvent | FillEvent         │
│  └─────────────────────────────────────────────────────────────┘
│                              │
│                              ↓
│                      ┌─────────────┐
│                      │  Analysis   │
│                      │   Layer     │
│                      └─────────────┘
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 组件职责

| 层级 | 组件 | 职责 |
|------|------|------|
| Data | DataSource | 加载市场数据，发布 BarEvent（csv / sqlite / t3time_csv） |
| Strategy | Strategy | 分析数据，生成 SignalEvent（规则 + T3Time） |
| Risk | RiskManager | 风控检查，生成 OrderEvent |
| Execution | Executor | 订单执行，生成 FillEvent |
| Portfolio | Portfolio | 持仓管理、资金结算、净值历史 |
| Analysis | Analyzer | 性能计算（盯市净值） |
| Reporting | reporting | HTML/JSON Dashboard |

### 2.3 关键设计原则

1. **事件驱动通信**：所有组件通过 EventBus 发布/订阅事件
2. **依赖注入**：组件通过 Engine 注入 event_bus、portfolio 等依赖
3. **单一职责**：每个组件只负责特定功能
4. **接口抽象**：所有层级定义 Abstract Base Class

---

## 3. 核心模块详解

### 3.1 数据模型 (core/models.py)

```python
@dataclass(frozen=True, slots=True)
class Bar:
    """K线数据"""

    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True, slots=True)
class Signal:
    """交易信号"""

    timestamp: datetime
    symbol: str
    direction: Direction  # LONG / SHORT / CLOSE
    strength: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Order:
    """订单"""

    timestamp: datetime
    symbol: str
    direction: Direction
    quantity: float
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None


@dataclass(frozen=True, slots=True)
class Fill:
    """成交记录"""

    timestamp: datetime
    symbol: str
    direction: Direction
    quantity: float
    price: float
    commission: float = 0.0
```

**设计理由**：
- `frozen=True` 保证数据不可变，防止意外修改
- 使用 dataclass 减少样板代码
- 所有字段带类型注解，支持 IDE 和 mypy 检查

### 3.2 事件系统 (core/events.py)

```python
class EventBus:
    """事件总线 - 实现发布/订阅模式"""

    def __init__(self, history_size: int = 1000):
        self._handlers: dict[EventType, list[Callable]] = defaultdict(list)
        self._history: deque[Event] = deque(maxlen=history_size)

    def subscribe(self, event_type: EventType, callback: Callable) -> None:
        """订阅事件"""

    def publish(self, event: Event) -> None:
        """发布事件，同步调用所有处理器"""

    def clear(self) -> None:
        """清除所有订阅"""
```

**事件类型**：

| 事件类型 | 数据结构 | 产生位置 |
|----------|----------|----------|
| BAR | BarEventData | DataSource |
| SIGNAL | SignalEventData | Strategy |
| ORDER | OrderEventData | RiskManager |
| FILL | FillEventData | Executor |
| BACKTEST_END | BacktestEndEventData | Engine |
| MARKET_CLOSE | MarketCloseEventData | DataSource |
| RISK | RiskEventData | RiskManager |

### 3.3 策略层 (strategy/)

```python
class Strategy(BaseComponent, ABC):
    """策略基类"""

    def on_bar(self, bar: Bar) -> None:
        """处理K线数据，子类实现核心逻辑"""

    def emit_signal(self, direction: Direction, strength: float, metadata: dict = None) -> None:
        """发射交易信号"""
        # 创建 Signal 对象
        # 通过 EventBus 发布 SignalEvent
```

**内置策略**：

| 策略 | 文件 | 原理 |
|------|------|------|
| MACrossStrategy | ma_cross.py | 均线金叉/死叉 |
| RSIStrategy | rsi.py | RSI 超买超卖 |
| BollingerStrategy | bollinger.py | 布林带突破 |
| T3TimeStrategy | t3time_strategy.py | T3Time TriModal + Embedding 预测 |

**内置数据源**：

| 数据源 | 文件 | 说明 |
|--------|------|------|
| CSVDataSource | csv_source.py | 单标的 OHLCV CSV |
| SQLiteDataSource | sqlite_source.py | HS300 日线/分钟 SQLite |
| MultiStockCSVDataSource | multistock_csv.py | 多标的宽格式 CSV，多标的同时回测 |
| T3TimeCSVDataSource | t3time_source.py | 多元 CSV + 可选价格 CSV，对齐 Embedding |

### 3.4 风控层 (risk/)

```python
class RiskManager(BaseComponent, ABC):
    """风控管理器基类"""

    def on_signal(self, signal: Signal) -> None:
        """接收信号，检查风控规则，生成订单"""

    def emit_order(self, direction: Direction, quantity: float, ...) -> Order:
        """发射订单"""
```

**SimpleRiskManager 功能**：
- 固定比例仓位计算
- 止损/止盈设置
- 最大持仓数限制
- 最大回撤限制

**FullRiskManager 功能** — 六维风控体系：
- 事前风控：仓位方法、最大持仓、单仓上限、现金储备
- 止损止盈：固定/ATR 止损、固定/风险回报止盈、跟踪止损、时间止损
- 熔断机制：日/周/月亏损熔断、回撤熔断、一键熔断
- 组合风控：敞口、集中度(HHI/Top1)、相关性、VaR(历史法)
- 异常检测：PnL Z-score、胜率连亏、成交率/滑点
- 告警体系：四级告警(info/warning/alert/critical) + 多通道(log/console/email/sms/webhook)

### 3.5 执行层 (execution/)

```python
class Executor(BaseComponent, ABC):
    """执行器基类"""

    def execute_order(self, order: Order, bar: Bar) -> Fill | None:
        """执行订单"""

    def emit_fill(self, fill: Fill) -> None:
        """发射成交事件"""
```

**BacktestExecutor 规则**：
- 市价单：下一根K线开盘价成交，加滑点
- 限价单：K线价格触及限价时成交

### 3.6 组合层 (portfolio/)

```python
class Portfolio(PortfolioInterface):
    """组合管理器"""

    def on_bar(self, bar: Bar) -> None:
        """更新K线数据"""

    def on_fill(self, fill: Fill) -> None:
        """处理成交，更新持仓和资金"""
```

**核心功能**：
- 资金余额管理
- 持仓管理 (quantity, avg_price)
- 权益计算 (cash + positions)
- 交易记录追踪

### 3.7 分析层 (analysis/)

```python
class Analyzer(BaseComponent, ABC):
    """分析器基类"""

    def on_bar(self, bar: Bar) -> None:
        """每个K线更新权益曲线"""

    def on_fill(self, fill: Fill) -> None:
        """记录交易，统计盈亏"""

    def get_results(self) -> dict:
        """返回分析结果"""
```

**PerformanceAnalyzer 指标**：

| 指标 | 说明 |
|------|------|
| total_return_pct | 总收益率 |
| max_drawdown_pct | 最大回撤 |
| sharpe_ratio | 夏普比率 |
| sortino_ratio | 索提诺比率 |
| calmar_ratio | 卡玛比率 |
| win_rate | 胜率 |
| profit_factor | 盈亏比 |

---

## 4. 事件系统

### 4.1 事件流图

```
DataSource                    Strategy                   RiskManager                  Executor                    Portfolio
    │                           │                           │                           │                           │
    │ publish(BAR)              │                           │                           │                           │
    ├──────────────────────────►│                           │                           │                           │
    │                           │ on_bar()                  │                           │                           │
    │                           │ emit_signal()             │                           │                           │
    │                           ├──────────────────────────►│                           │                           │
    │                           │                           │ on_signal()               │                           │
    │                           │                           │ emit_order()              │                           │
    │                           │                           ├──────────────────────────►│                           │
    │                           │                           │                           │ on_bar()                  │
    │                           │                           │                           │ execute_pending_order()    │
    │                           │                           │                           │ emit_fill()               │
    │                           │                           │                           ├──────────────────────────►│
    │                           │                           │                           │                           │ on_fill()
```

### 4.2 事件订阅机制

Engine 内部订阅所有事件类型：

```python
self.event_bus.subscribe(EventType.BAR, self._on_bar)
self.event_bus.subscribe(EventType.SIGNAL, self._on_signal)
self.event_bus.subscribe(EventType.ORDER, self._on_order)
self.event_bus.subscribe(EventType.FILL, self._on_fill)
self.event_bus.subscribe(EventType.BACKTEST_END, self._on_backtest_end)
self.event_bus.subscribe(EventType.RISK, self._on_risk)
```

---

## 5. 数据流程

### 5.1 单根K线处理流程

```
1. DataSource.load()
   └─► 生成 Bar 对象
       └─► EventBus.publish(create_bar_event(bar))
           └─► _on_bar(event)
               ├─► Portfolio.on_bar(bar)         # 更新当前价格
               ├─► Strategy.on_bar(bar)         # 计算指标，检查信号
               │   └─► Strategy.emit_signal()    # 发布 SignalEvent
               │       └─► _on_signal(event)
               │           └─► RiskManager.on_signal(signal)
               │               └─► RiskManager.emit_order()
               │                   └─► 发布 OrderEvent
               │                       └─► _on_order(event)
               │                           └─► executor._pending_orders[symbol] = order
               ├─► Executor.on_bar(bar)           # 检查待执行订单
               │   └─► _execute_pending_order()
               │       └─► emit_fill(fill)
               │           └─► 发布 FillEvent
               │               └─► _on_fill(event)
               │                   ├─► Portfolio.on_fill(fill)
               │                   └─► Analyzer.on_fill(fill)
               └─► Analyzer.on_bar(bar)          # 更新权益曲线
```

### 5.2 关键数据结构

```python
# Portfolio 状态
@dataclass
class Position:
    symbol: str
    quantity: float  # 正=多头, 负=空头, 0=空仓
    avg_price: float  # 平均持仓成本


# Portfolio 权益
equity = cash + Σ(position.quantity * current_price)

# Equity Curve
_equity_curve: list[float]  # 每个bar的权益值
```

---

## 6. 运行流程

### 6.1 启动流程

```
main.py
  └─► load_config_from_yaml("config.yaml")
      └─► BacktestConfig.from_dict(data)
  └─► BacktestEngine(config)
  └─► engine.setup()
      ├─► Registry.create() 创建所有组件
      ├─► Component.set_event_bus(event_bus)
      ├─► Component.set_logger(logger)
      ├─► RiskManager.set_portfolio(portfolio)
      └─► 订阅引擎内部事件处理器
  └─► engine.run()
      ├─► DataSource.load()
      │   └─► 循环发布 BarEvent
      ├─► Component.on_stop()
      ├─► _collect_results()
      └─► _output_results()
  └─► 返回 results dict
```

### 6.2 组件生命周期

```
1. __init__()     - 对象创建
2. set_event_bus() - 注入事件总线
3. set_logger()    - 注入日志器
4. set_portfolio() - 风控组件注入组合接口
5. on_init()       - 初始化（读取配置、分配资源）
6. on_start()      - 启动前准备
7. [事件循环]      - on_bar(), on_signal(), on_fill() 等
8. on_stop()       - 清理资源
```

---

## 7. 配置系统

### 7.1 配置结构

```yaml
global:
  initial_capital: 1000000   # 初始资金
  commission_rate: 0.0003    # 手续费率
  slippage: 0.0001           # 滑点
  risk_free_rate: 0.03       # 无风险利率

data_source:
  name: csv                 # 数据源类型
  params:                   # 数据源参数
    file_path: path/to/data.csv

strategies:                 # 策略列表
  - name: ma_cross
    params:
      fast_period: 5
      slow_period: 20

risk_manager:
  name: simple
  params:
    stop_loss_pct: 0.05

executor:
  name: backtest
  params: {}

analyzers:
  - name: performance
    params: {}

output:
  console: true
  json_path: null
```

### 7.2 Pydantic 配置验证

```python
class GlobalConfig(BaseModel):
    initial_capital: float = 1_000_000
    commission_rate: float = 0.0003
    ...


@dataclass
class BacktestConfig:
    global_settings: GlobalConfig
    data_source: DataSourceConfig
    strategies: list[StrategyConfig]
    risk_manager: RiskManagerConfig
    executor: ExecutorConfig
    analyzers: list[AnalyzerConfig]
    output: OutputConfig
```

---

## 8. 插件机制

### 8.1 Registry 架构

```python
class Registry:
    """组件注册表（实例方法）"""

    def __init__(self) -> None:
        self._components: dict[str, dict[str, type[BaseComponent]]] = {}

    def register(
        self,
        component_type: str,
        name: str,
        component_class: type[BaseComponent],
    ) -> None:
        """注册组件类"""

    def create(
        self,
        component_type: str,
        name: str,
        config: dict | None = None,
        **kwargs: Any,
    ) -> BaseComponent:
        """工厂方法：根据 name 创建组件实例"""
        ...

    def list(self, component_type: str) -> list[str]:
        """列出已注册的实现"""

    def has(self, component_type: str, name: str) -> bool:
        """判断组件是否已注册"""


# 全局注册表（模块导入时即创建并填充内置组件）
_registry = Registry()


def get_registry() -> Registry:
    """获取全局注册表实例"""


def register(component_type: str, name: str):
    """装饰器工厂：返回装饰器把 cls 注册到全局注册表"""
    def decorator(cls):
        _registry.register(component_type, name, cls)
        return cls

    return decorator
```

### 8.2 内置组件自动注册

```python
def _register_builtins() -> None:
    """注册所有内置组件到全局 _registry"""
    from ai_quant.data.csv_source import CSVDataSource
    from ai_quant.data.sqlite_source import SQLiteDataSource
    from ai_quant.data.multistock_csv import MultiStockCSVDataSource
    from ai_quant.data.t3time_source import T3TimeCSVDataSource
    from ai_quant.strategy.ma_cross import MACrossStrategy
    from ai_quant.strategy.rsi import RSIStrategy
    from ai_quant.strategy.bollinger import BollingerStrategy

    try:
        from ai_quant.strategy.t3time_strategy import T3TimeStrategy

        _registry.register("strategy", "t3time", T3TimeStrategy)
    except ImportError:
        pass

    from ai_quant.risk.simple import SimpleRiskManager
    from ai_quant.risk.full import FullRiskManager
    from ai_quant.execution.backtest import BacktestExecutor
    from ai_quant.analysis.performance import PerformanceAnalyzer

    _registry.register("data_source", "csv", CSVDataSource)
    _registry.register("data_source", "sqlite", SQLiteDataSource)
    _registry.register("data_source", "multistock_csv", MultiStockCSVDataSource)
    _registry.register("data_source", "t3time_csv", T3TimeCSVDataSource)
    _registry.register("strategy", "ma_cross", MACrossStrategy)
    _registry.register("strategy", "rsi", RSIStrategy)
    _registry.register("strategy", "bollinger", BollingerStrategy)
    _registry.register("risk_manager", "simple", SimpleRiskManager)
    _registry.register("risk_manager", "full", FullRiskManager)
    _registry.register("executor", "backtest", BacktestExecutor)
    _registry.register("analyzer", "performance", PerformanceAnalyzer)


# 模块导入时即填充内置组件
_register_builtins()
```

### 8.3 自定义组件注册

```python
# 方式1: 装饰器（推荐）
from ai_quant.registry import register


@register("strategy", "my_strategy")
class MyStrategy(Strategy):
    def on_bar(self, bar: Bar) -> None:
        # 实现交易逻辑
        pass


# 方式2: 手动注册到全局实例
from ai_quant.registry import get_registry

registry = get_registry()
registry.register("strategy", "custom", MyStrategy)
```

---

## 9. 扩展指南

### 9.1 添加自定义数据源

```python
from ai_quant.data.base import DataSource
from ai_quant.core.events import create_bar_event
from ai_quant.core.models import Bar
from ai_quant.registry import register


@register("data_source", "my_csv")
class MyCSVDataSource(DataSource):
    def load(self) -> None:
        """从CSV文件加载数据"""
        for row in self._read_csv():
            bar = Bar(
                timestamp=parse_timestamp(row["timestamp"]),
                symbol=row["symbol"],
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row["volume"]),
            )
            self.event_bus.publish(create_bar_event(bar))
```

### 9.2 添加自定义策略

```python
from ai_quant.strategy.base import Strategy
from ai_quant.core.models import Bar, Direction
from ai_quant.registry import register


@register("strategy", "momentum")
class MomentumStrategy(Strategy):
    def on_init(self) -> None:
        self.period = self.config.get("period", 10)
        self.prices = deque(maxlen=self.period)

    def on_bar(self, bar: Bar) -> None:
        self.prices.append(bar.close)

        if len(self.prices) < self.period:
            return

        # 计算动量
        momentum = (bar.close - self.prices[0]) / self.prices[0]

        if momentum > 0.05:  # 5% 涨幅
            self.emit_signal(Direction.LONG, abs(momentum))
        elif momentum < -0.05:
            # 平仓逻辑
            self.emit_signal(Direction.CLOSE, 1.0)
```

### 9.3 添加自定义风控

```python
from ai_quant.risk.base import RiskManager
from ai_quant.core.models import Signal
from ai_quant.registry import register


@register("risk_manager", "my_risk")
class MyRiskManager(RiskManager):
    def on_signal(self, signal: Signal) -> None:
        # 自定义风控逻辑
        if self._check_position_limit(signal):
            return

        if self._check_volatility_filter(signal):
            quantity = self._calculate_position_size(signal)
            self.emit_order(signal.direction, quantity)
```

### 9.4 添加自定义分析器

```python
from ai_quant.analysis.base import Analyzer
from ai_quant.core.models import Fill
from ai_quant.registry import register


@register("analyzer", "my_analyzer")
class MyAnalyzer(Analyzer):
    def on_init(self) -> None:
        self._trade_log = []

    def on_fill(self, fill: Fill) -> None:
        self._trade_log.append(fill)

    def get_results(self) -> dict:
        return {
            "total_trades": len(self._trade_log),
            # 添加自定义指标
        }
```

---

## 10. 测试验证

### 10.1 单元测试

```bash
# 运行所有单元测试
pytest tests/unit/ -v

# 运行特定测试
pytest tests/unit/test_models.py -v
pytest tests/unit/test_strategies.py -v
pytest tests/unit/test_portfolio.py -v
```

### 10.2 集成测试

```bash
# 运行完整回测测试
pytest tests/integration/test_backtest.py -v
```

### 10.3 类型检查

```bash
# 运行 mypy 检查
mypy src/
```

### 10.4 代码格式化

```bash
# 格式化代码
ruff format .

# 检查代码
ruff check .
```

---

## 附录 A: 文件结构

```
src/ai_quant/
├── __init__.py           # 包导出
├── main.py               # 入口点
├── registry.py           # 组件注册表
├── config.yaml           # 示例配置
│
├── core/
│   ├── __init__.py
│   ├── models.py         # 核心数据模型
│   ├── events.py         # 事件系统
│   ├── exceptions.py     # 异常定义
│   └── component.py      # 组件基类
│
├── config/
│   ├── __init__.py
│   ├── settings.py       # 配置模型
│   └── logging.py        # 日志配置
│
├── data/
│   ├── __init__.py
│   ├── base.py           # 数据源基类
│   ├── csv_source.py     # CSV数据源
│   ├── sqlite_source.py  # SQLite数据源
│   ├── multistock_csv.py # 多标的CSV数据源
│   └── t3time_source.py  # T3Time数据源
│
├── strategy/
│   ├── __init__.py
│   ├── base.py           # 策略基类
│   ├── ma_cross.py      # 均线交叉策略
│   ├── rsi.py           # RSI策略
│   ├── bollinger.py      # 布林带策略
│   └── t3time_strategy.py # T3Time策略
│
├── risk/
│   ├── __init__.py
│   ├── base.py          # 风控基类
│   ├── simple.py        # 简单风控
│   └── full.py          # 六维风控
│
├── execution/
│   ├── __init__.py
│   ├── base.py          # 执行器基类
│   └── backtest.py      # 回测执行器
│
├── portfolio/
│   ├── __init__.py
│   └── manager.py       # 组合管理器
│
├── analysis/
│   ├── __init__.py
│   ├── base.py          # 分析器基类
│   └── performance.py   # 性能分析
│
└── engine/
    ├── __init__.py
    └── backtest_engine.py # 回测引擎
```

---

## 附录 B: 运行命令

```bash
# 安装
pip install -e src/

# 运行回测
python -m ai_quant.main src/ai_quant/config.yaml

# 运行测试
pytest tests/ -v

# 类型检查
mypy src/
```

---

*文档版本: 1.1.1*
*更新日期: 2026-08-30*
*更新日期: 2026-08-29*


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
