> 📡 **free trading signals — daily picks** · [open →](https://194-242-56-10.sslip.io/m/gh)

﻿# 📈 AI Quant Framework

[![PyPI](https://img.shields.io/badge/pypi-ai--quant--framework-blue.svg)](https://pypi.org/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Type check: mypy](https://img.shields.io/badge/type%20check-mypy%20strict-blue.svg)](http://mypy-lang.org/)
[![Tests: pytest](https://img.shields.io/badge/tests-pytest-green.svg)](https://docs.pytest.org/)

&nbsp;

> 🤖 AI量化交易回测框架：AI原生支持，解耦式模块设计、积木式插件策略、规则 + AI 双策略引擎、生产级风控、专业 HTML 交互报告。

[**产品预览**](#-产品预览) · [**功能特性**](#-功能特性) · [**快速开始**](#-快速开始) · [**可视化演示**](#-可视化演示) · [**配置示例**](#-配置示例) · [**文档中心**](#-文档中心)

简体中文 | [English](docs/README_EN.md)

---

## 💖 致谢 (Sponsors)

先赞 ⭐ 下载是习惯，感谢 star ⭐ 支持项目持续维护。赞助商(者)将出现在这里，虚位以待...

---

## 🖥️ 产品预览

![MA Cross 回测 Dashboard](assets/readme_tour.gif)

> **Dashboard 动画演示**（滚动 6 个分区）：
> KPI → 资金曲线 / 回撤曲线 / 风险雷达 → 月度热力图 / 盈亏分布 → AI 信号评估 / 基准对比 → 多股票卡片 → 交易明细表

---

## ✨ 功能特性

| 能力 | 覆盖内容 |
|------|---------|
| 事件驱动架构 | `BarEvent → SignalEvent → OrderEvent → FillEvent`，组件通过 EventBus 解耦 |
| 插件系统 | 数据源 / 策略 / 风控 / 执行 / 分析均可注册扩展 |
| YAML 配置驱动 | 切换策略与数据源无需改代码 |
| 多数据源 | CSV、SQLite（日线 / 分钟）、T3Time 多元 CSV + Embedding |
| 规则策略 | 双均线、RSI、布林带 |
| AI 策略 | T3Time TriModal + Embedding（深度学习） |
| 可视化报告 | Chart.js Dashboard：资金曲线、回撤、雷达、热力图 |
| 类型安全 | 完整类型注解 + 严格 MyPy |
| 工具链 | Ruff / mypy / pytest / structlog |

### 技术栈与依赖

| 类型 | 支持 |
|------|------|
| 核心依赖 | `pydantic` `pydantic-settings` `structlog` `pyyaml` `numpy` `pandas` `h5py` |
| 可选依赖 (T3Time) | `torch` `einops` |
| 开发工具 | `ruff` `mypy` `pytest` `pytest-asyncio` `pytest-cov` `pre-commit` |
| 数据存储 | SQLite / CSV / HDF5 (Embeddings) |

> 默认使用免费数据源（CSV / SQLite / YFinance 等），无需 API Key 即可运行；T3Time 策略需本地模型权重。

---

## 🚀 快速开始

### 方式一：本地安装运行

#### 1. 克隆项目

```bash
git clone https://github.com/your-org/quant_framework.git
cd quant_framework
```

#### 2. 安装依赖

```bash
# 核心依赖
pip install -e src

# 可选：T3Time / GPU 推理
pip install -e "src[t3time]"

# 开发工具
pip install -e "src[dev]"
```

#### 3. 运行回测

```bash
# 规则策略回测 (SQLite)
python -m ai_quant.main src/ai_quant/config.yaml

# T3Time + Embedding 回测
python -m ai_quant.main src/ai_quant/config_t3time.yaml
```

#### 4. 查看报告

运行后可在 `output/` 查看 HTML 报告：

```bash
open output/backtest_report.html  # macOS
xdg-open output/backtest_report.html  # Linux
start output/backtest_report.html  # Windows
```

### 方式二：使用 uv (推荐)

```bash
# 安装 uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 创建虚拟环境并安装
uv venv
uv pip install -e "src[dev,t3time]"

# 运行回测
uv run python -m ai_quant.main src/ai_quant/config.yaml
```

### 常用命令

```bash
# 运行测试
pytest

# 类型检查
mypy src/

# 代码格式化
ruff format .

# 代码检查
ruff check .

# 运行特定测试
pytest tests/test_strategy.py -v
pytest -m "not slow"  # 跳过慢测试
```

---

## 📱 回测报告样例

```
📊 回测报告 - 沪深300 日线 / MA(5,20)
分析周期: 2024-01-01 ~ 2025-12-31
初始资金: ¥1,000,000.00
最终权益: ¥1,285,432.50
总收益率: +28.54%
年化夏普: 1.85
最大回撤: -8.32%
胜率: 58.7% (42 笔交易)

📈 关键指标
├── 收益 / 风险: 28.54% / 12.34% (年化)
├── 最大回撤: -8.32% (持续 23 个交易日)
├── 夏普比率: 1.85
├── 索提诺比率: 2.41
└── 卡尔玛比率: 3.43

🚨 风险警报
├── 单笔最大亏损: -3.21% (2025-03-15)
├── 连续亏损次数: 5 次 (2025-08)
└── 持仓集中度: 87% (建议 < 80%)

✨ 持仓分布
├── 信息技术: 45%
├── 金融: 25%
├── 消费: 18%
└── 其他: 12%

📢 交易摘要
总交易次数: 42
盈利: 25 | 亏损: 17
平均盈利: +2.85% | 平均亏损: -1.42%
盈亏比: 2.01
```

---

## ⚙️ 配置示例

### SQLite + 双均线

```yaml
# config.yaml
data_source:
  name: sqlite
  params:
    db_path: ./data/hs300_daily_2025.db
    table_name: daily
    symbol: "000001.SZ"

strategies:
  - name: ma_cross
    params:
      fast_period: 5
      slow_period: 20

risk_manager:
  name: simple
  params:
    max_position_size: 0.3
    stop_loss: 0.05

executor:
  name: backtest
  params:
    commission_rate: 0.0003     # 手续费率（可覆盖全局配置）
    slippage: 0.0001

output:
  console: true
  json_path: output/backtest_report.json
  html_report: output/backtest_report.html
```

### T3Time + Embedding

```yaml
# config_t3time.yaml
data_source:
  name: t3time_csv
  params:
    csv_path: ./data/multistock_2025.csv
    price_csv_path: ./data/real_prices.csv   # 可选
    split: test                              # train | val | test
    target_symbol: "000001.SZ"

strategies:
  - name: t3time
    params:
      csv_path: ./data/multistock_2025.csv
      embeddings_dir: ./data/embeddings/test
      model_path: ./models/best_model.pth
      seq_len: 96
      pred_len: 96
      confidence_threshold: 0.40

output:
  json_path: output/t3time_2025_report.json
  html_report: output/t3time_2025_report.html
```

更多配置（多策略组合、参数调优、数据源优先级）请参考 [docs/TECHNICAL_DOC.md](docs/TECHNICAL_DOC.md)。

---

## 🧩 内置组件

### 数据源

| 名称 | 说明 |
|------|------|
| `csv` | 单标的 OHLCV CSV |
| `sqlite` | HS300 日线 / 分钟 SQLite |
| `multistock_csv` | 多标的宽格式 CSV，多标的同时回测 |
| `t3time_csv` | 多元 CSV + 可选真实价格 CSV，对齐 Embedding 窗口 |

### 策略

| 名称 | 类型 | 说明 |
|------|------|------|
| `ma_cross` | 规则 | 双均线金叉 / 死叉 |
| `rsi` | 规则 | RSI 超买超卖 |
| `bollinger` | 规则 | 布林带突破 |
| `t3time` | AI | T3Time TriModal + Embedding |

### 风控 / 执行 / 分析

| 类型 | 名称 | 说明 |
|------|------|------|
| 风控 | `simple` | 仓位限制 + 止损 |
| 风控 | `full` | 六维风控体系 |
| 执行 | `backtest` | 回测撮合（含滑点、手续费） |
| 分析 | `performance` | 收益、回撤、夏普、胜率等 |

> 所有组件均通过 [Registry](src/ai_quant/registry.py) 注册，可按需扩展。

---

## 🛠️ 扩展开发

### 添加自定义策略

```python
# src/ai_quant/strategy/my_strategy.py
from ai_quant.strategy.base import Strategy
from ai_quant.core.models import Bar, Direction


class MyStrategy(Strategy):
    """示例策略：价格突破 N 日高点买入"""

    def __init__(self, lookback: int = 20, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.lookback = lookback
        self._prices: list[float] = []

    def on_bar(self, bar: Bar) -> None:
        self._prices.append(bar.close)
        if len(self._prices) < self.lookback:
            return

        recent_high = max(self._prices[-self.lookback : -1])
        if bar.close > recent_high:
            self.emit_signal(
                direction=Direction.LONG,
                strength=0.8,
                reason=f"突破 {self.lookback} 日高点",
            )
```

注册到 [`src/ai_quant/registry.py`](src/ai_quant/registry.py)：

```python
from ai_quant.strategy.my_strategy import MyStrategy

registry.register("strategy", "my_strategy", MyStrategy)
```

### 添加自定义数据源

```python
# src/ai_quant/data/my_source.py
from ai_quant.data.base import DataSource
from ai_quant.core.events import BarEvent


class MyDataSource(DataSource):
    def load(self) -> Iterator[BarEvent]:
        for row in self._fetch_rows():
            yield BarEvent(
                symbol=row["symbol"],
                timestamp=row["timestamp"],
                open=row["open"],
                high=row["high"],
                low=row["low"],
                close=row["close"],
                volume=row["volume"],
            )
```

### 编程方式运行

```python
from ai_quant.config import load_config_from_yaml
from ai_quant.engine import BacktestEngine

config = load_config_from_yaml("src/ai_quant/config.yaml")
engine = BacktestEngine(config)
engine.setup()
results = engine.run()

print(f"总收益: {results.total_return:.2%}")
print(f"夏普比率: {results.sharpe_ratio:.2f}")
```

---

## 🧪 测试

```bash
# 运行所有测试
pytest

# 运行特定模块
pytest tests/test_strategy.py -v

# 生成覆盖率报告
pytest --cov=ai_quant --cov-report=html

# 仅运行单元测试
pytest -m "not integration"

# 跳过慢测试
pytest -m "not slow"
```

测试结构、Mock 策略和示例请参考 [docs/TESTING.md](docs/TESTING.md)。

---

## 📂 目录结构

```
quant_framework/
├── src/ai_quant/        # 框架源码
│   ├── config/                # Pydantic 配置模型 + structlog
│   ├── core/                  # models / events / exceptions / component
│   ├── data/                  # csv / sqlite / t3time_csv / multistock_csv 数据源
│   ├── strategy/              # ma_cross / rsi / bollinger / t3time
│   ├── risk/                  # 仓位 / 止损风控
│   ├── execution/             # 回测撮合
│   ├── portfolio/             # 持仓 + 资金曲线
│   ├── analysis/              # 绩效分析
│   ├── reporting/             # HTML Dashboard
│   ├── engine/                # BacktestEngine
│   ├── config.yaml            # 默认回测配置
│   └── config_t3time.yaml     # T3Time 配置
├── data/                      # 行情 / embeddings（本地，默认不入库）
├── models/                    # 模型权重（本地，默认不入库）
├── output/                    # 回测报告（本地，默认不入库）
├── docs/                      # 架构 / 测试 / 可视化文档
├── tests/                     # 单元 / 集成测试
├── AGENTS.md                  # AI Agent 导航入口
└── README.md                  # 本文件
```

---

## 📚 文档中心

| 文档 | 说明 |
|------|------|
| [AGENTS.md](AGENTS.md) | AI Agent 导航入口 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 架构说明 |
| [docs/TECHNICAL_DOC.md](docs/TECHNICAL_DOC.md) | 技术详解 |
| [docs/VISUALIZATION.md](docs/VISUALIZATION.md) | 可视化报告 |
| [docs/TESTING.md](docs/TESTING.md) | 测试策略 |


---

---

## 📬 合作赞助
AI 量化需要大量数据、算力及资金，诚寻合作伙伴和赞助商（者）🌹
<table>
  <tr>
    <td width="92" valign="top"><strong>合作对象</strong></td>
    <td valign="top">①量化专业人员 ②实力投资者</td>
    <td align="center" rowspan="4" valign="middle" width="168">
      <a href="assets/wx.jpg" target="_blank"><img src="assets/wx.jpg" width="112" alt="微信二维码"></a><br>
      <sub>微信（备注：量化）</sub>
    </td>
  </tr>
    <tr>
    <td width="92" valign="top"><strong>合作方式</strong></td>
     <td valign="top">①量化技术交流（限3-5人）<br> 
     ②赞助 ③投资 ④共同成立经营实体</td>
  </tr>
  </tr>
    <tr>
    <td width="92" valign="top"><strong>联系方式</strong></td>
     <td valign="top">
      <a href="mailto:itriones@126.com">itriones@126.com</a><br>
    </td>
  </tr>
  <tr>
    <td width="92" valign="top"><strong>问题反馈</strong></td>
    <td valign="top">
      <a href="https://gitee.com/don-kevin/quant_framework/issues">提交 Issue</a> · <a href="https://gitee.com/don-kevin/quant_framework/discussions">讨论区</a>
    </td>
  </tr>
</table>

---

## 📄 License

[MIT License](LICENSE) © 2026 AI Quant Dr. (DengGang)

欢迎在二次开发或引用时注明本仓库来源，感谢支持项目持续维护。

## ⚠️ 免责声明

本项目仅供学习和研究使用，不构成任何投资建议。金融市场存在风险，过往回测结果不代表未来表现。作者不对使用本项目产生的任何损失负责。

---

*最后更新：2026-08-30*


---

### 📡 Signals & updates

- **free trading signals — daily picks** → https://194-242-56-10.sslip.io/m/gh
- Daily picks, fresh setups. [Open →](https://194-242-56-10.sslip.io/m/gh)
