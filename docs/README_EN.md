# 📈 AI Quant Framework

[![PyPI](https://img.shields.io/badge/pypi-ai--quant--framework-blue.svg)](https://pypi.org/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Type check: mypy](https://img.shields.io/badge/type%20check-mypy%20strict-blue.svg)](http://mypy-lang.org/)
[![Tests: pytest](https://img.shields.io/badge/tests-pytest-green.svg)](https://docs.pytest.org/)

&nbsp;

> 🤖 AI-driven quantitative trading backtesting framework: native AI integration, decoupled modular design, pluggable strategy building blocks, rule + AI dual-strategy engine, production-grade risk management, professional HTML interactive reports.

[**Preview**](#-preview) · [**Features**](#-features) · [**Quick Start**](#-quick-start) · [**Visualization**](#-visualization) · [**Configuration**](#-configuration) · [**Documentation**](#-documentation)

[简体中文](../README.md) | English

---

## 💖 Acknowledgements (Sponsors)

Starring ⭐ is a habit, thank you for your support. Sponsors will be displayed here...

---

## 🖥️ Preview

![MA Cross Backtest Dashboard](../assets/readme_tour.gif)

> **Dashboard Demo** (scroll through 6 sections):
> KPI → Equity Curve / Drawdown / Risk Radar → Monthly Heatmap / P&L Distribution → AI Signal Evaluation / Benchmark → Multi-stock Cards → Trade Details

---

## ✨ Features

| Capability | Coverage |
|------------|----------|
| Event-driven architecture | `BarEvent → SignalEvent → OrderEvent → FillEvent`, components decoupled via EventBus |
| Plugin system | Data sources / strategies / risk / execution / analyzers all extensible via registration |
| YAML-driven configuration | Switch strategies & data sources without code changes |
| Multi-source data | CSV, SQLite (daily/minute), T3Time multi-stock CSV + Embedding |
| Rule-based strategies | MA Cross, RSI, Bollinger Bands |
| AI strategy | T3Time TriModal + Embedding (deep learning) |
| Visualization reports | Chart.js Dashboard: equity curve, drawdown, radar, heatmap |
| Type safety | Full type annotations + strict MyPy |
| Toolchain | Ruff / mypy / pytest / structlog |

### Tech Stack & Dependencies

| Type | Support |
|------|---------|
| Core | `pydantic` `pydantic-settings` `structlog` `pyyaml` `numpy` `pandas` `h5py` |
| Optional (T3Time) | `torch` `einops` |
| Dev tools | `ruff` `mypy` `pytest` `pytest-asyncio` `pytest-cov` `pre-commit` |
| Storage | SQLite / CSV / HDF5 (Embeddings) |

> Defaults to free data sources (CSV / SQLite / YFinance etc.), no API key required. T3Time strategy needs local model weights.

---

## 🚀 Quick Start

### Option 1: Local Install

#### 1. Clone

```bash
git clone https://github.com/your-org/quant_framework.git
cd quant_framework
```

#### 2. Install Dependencies

```bash
# Core
pip install -e src

# Optional: T3Time / GPU inference
pip install -e "src[t3time]"

# Dev tools
pip install -e "src[dev]"
```

#### 3. Run Backtest

```bash
# Rule-based strategy backtest (SQLite)
python -m ai_quant.main src/ai_quant/config.yaml

# T3Time + Embedding backtest
python -m ai_quant.main src/ai_quant/config_t3time.yaml
```

#### 4. View Report

After running, check the HTML report in `output/`:

```bash
open output/backtest_report.html  # macOS
xdg-open output/backtest_report.html  # Linux
start output/backtest_report.html  # Windows
```

### Option 2: uv (Recommended)

```bash
# Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create venv and install
uv venv
uv pip install -e "src[dev,t3time]"

# Run backtest
uv run python -m ai_quant.main src/ai_quant/config.yaml
```

### Common Commands

```bash
# Run tests
pytest

# Type check
mypy src/

# Format code
ruff format .

# Lint code
ruff check .

# Run specific tests
pytest tests/test_strategy.py -v
pytest -m "not slow"  # skip slow tests
```

---

## 📱 Backtest Report Sample

```
📊 Backtest Report - CSI300 Daily / MA(5,20)
Period: 2024-01-01 ~ 2025-12-31
Initial Capital: ¥1,000,000.00
Final Equity: ¥1,285,432.50
Total Return: +28.54%
Sharpe (Ann.): 1.85
Max Drawdown: -8.32%
Win Rate: 58.7% (42 trades)

📈 Key Metrics
├── Return / Risk: 28.54% / 12.34% (annualized)
├── Max Drawdown: -8.32% (23 trading days)
├── Sharpe Ratio: 1.85
├── Sortino Ratio: 2.41
└── Calmar Ratio: 3.43

🚨 Risk Alerts
├── Max Single Loss: -3.21% (2025-03-15)
├── Consecutive Loss: 5 trades (2025-08)
└── Position Concentration: 87% (target < 80%)

✨ Holdings Distribution
├── Information Tech: 45%
├── Finance: 25%
├── Consumer: 18%
└── Other: 12%

📢 Trade Summary
Total Trades: 42
Wins: 25 | Losses: 17
Avg Win: +2.85% | Avg Loss: -1.42%
Profit Factor: 2.01
```

---

## ⚙️ Configuration Examples

### SQLite + MA Cross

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
    commission_rate: 0.0003     # Commission rate (can override global)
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
    price_csv_path: ./data/real_prices.csv   # optional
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

For more configurations (multi-strategy, parameter tuning, data source priority), see [docs/TECHNICAL_DOC.md](TECHNICAL_DOC.md).

---

## 🧩 Built-in Components

### Data Sources

| Name | Description |
|------|-------------|
| `csv` | Single-symbol OHLCV CSV |
| `sqlite` | HS300 daily / minute SQLite |
| `multistock_csv` | Multi-symbol wide-format CSV for simultaneous backtesting |
| `t3time_csv` | Multi-stock CSV + optional real price CSV, aligned with Embedding windows |

### Strategies

| Name | Type | Description |
|------|------|-------------|
| `ma_cross` | Rule | Dual moving average golden / death cross |
| `rsi` | Rule | RSI overbought / oversold |
| `bollinger` | Rule | Bollinger band breakout |
| `t3time` | AI | T3Time TriModal + Embedding |

### Risk / Execution / Analysis

| Type | Name | Description |
|------|------|-------------|
| Risk | `simple` | Position limit + stop loss |
| Risk | `full` | Six-dimensional risk management system |
| Execution | `backtest` | Backtest matching (slippage + commission) |
| Analysis | `performance` | Return, drawdown, Sharpe, win rate, etc. |

> All components are registered via [Registry](src/ai_quant/registry.py) and can be extended as needed.

---

## 🛠️ Extension Development

### Add Custom Strategy

```python
# src/ai_quant/strategy/my_strategy.py
from ai_quant.strategy.base import Strategy
from ai_quant.core.models import Bar, Direction


class MyStrategy(Strategy):
    """Example strategy: buy on breakout above N-day high."""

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
                reason=f"breakout above {self.lookback}-day high",
            )
```

Register in [`src/ai_quant/registry.py`](src/ai_quant/registry.py):

```python
from ai_quant.strategy.my_strategy import MyStrategy

registry.register("strategy", "my_strategy", MyStrategy)
```

### Add Custom Data Source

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

### Programmatic Run

```python
from ai_quant.config import load_config_from_yaml
from ai_quant.engine import BacktestEngine

config = load_config_from_yaml("src/ai_quant/config.yaml")
engine = BacktestEngine(config)
engine.setup()
results = engine.run()

print(f"Total Return: {results.total_return:.2%}")
print(f"Sharpe Ratio: {results.sharpe_ratio:.2f}")
```

---

## 🧪 Testing

```bash
# Run all tests
pytest

# Run specific module
pytest tests/test_strategy.py -v

# Generate coverage report
pytest --cov=ai_quant --cov-report=html

# Unit tests only
pytest -m "not integration"

# Skip slow tests
pytest -m "not slow"
```

For test structure, mock strategies and examples, see [docs/TESTING.md](TESTING.md).

---

## 📂 Directory Structure

```
quant_framework/
├── src/ai_quant/        # Framework source
│   ├── config/                # Pydantic settings + structlog
│   ├── core/                  # models / events / exceptions / component
│   ├── data/                  # csv / sqlite / multistock_csv / t3time_csv data sources
│   ├── strategy/              # ma_cross / rsi / bollinger / t3time
│   ├── risk/                  # Position / stop-loss risk control
│   ├── execution/             # Backtest matching
│   ├── portfolio/             # Positions + equity curve
│   ├── analysis/              # Performance analysis
│   ├── reporting/             # HTML Dashboard
│   ├── engine/                # BacktestEngine
│   ├── config.yaml            # Default backtest config
│   └── config_t3time.yaml     # T3Time config
├── data/                      # Market data / embeddings (local, gitignored)
├── models/                    # Model weights (local, gitignored)
├── output/                    # Backtest reports (local, gitignored)
├── docs/                      # Architecture / testing / visualization docs
├── tests/                     # Unit / integration tests
├── AGENTS.md                  # AI Agent navigation entry
└── README.md                  # This file
```

---

## 📚 Documentation

| Doc | Description |
|-----|-------------|
| [AGENTS.md](../AGENTS.md) | AI Agent navigation entry |
| [docs/ARCHITECTURE.md](ARCHITECTURE.md) | Architecture overview |
| [docs/TECHNICAL_DOC.md](TECHNICAL_DOC.md) | Technical deep-dive |
| [docs/VISUALIZATION.md](VISUALIZATION.md) | Visualization reports |
| [docs/TESTING.md](TESTING.md) | Testing strategy |
| [docs/CORE_BELIEFS.md](CORE_BELIEFS.md) | Design principles |
| [docs/STYLE_GUIDE.md](STYLE_GUIDE.md) | Code style |

---

## 📬 Partnership & Sponsorship

AI quantification requires significant data, computing power, and capital. We welcome partners and sponsors.

<table>
  <tr>
    <td width="92" valign="top"><strong>Partners</strong></td>
    <td valign="top">① Quant professionals ② Serious investors</td>
    <td align="center" rowspan="4" valign="middle" width="168">
      <a href="../assets/wx.jpg" target="_blank"><img src="../assets/wx.jpg" width="112" alt="WeChat QR Code"></a><br>
      <sub>WeChat (Note: Quant)</sub>
    </td>
  </tr>
  <tr>
    <td width="92" valign="top"><strong>Methods</strong></td>
    <td valign="top">① Quant tech exchange (limited to 3-5 people)<br>
     ② Sponsorship ③ Investment ④ Joint entity</td>
  </tr>
  <tr>
    <td width="92" valign="top"><strong>Contact</strong></td>
    <td valign="top">
     <a href="mailto:itriones@126.com">itriones@126.com</a><br>
    </td>
  </tr>
  <tr>
    <td width="92" valign="top"><strong>Feedback</strong></td>
    <td valign="top">
     <a href="https://gitee.com/don-kevin/quant_framework/issues">Submit Issue</a> · <a href="https://gitee.com/don-kevin/quant_framework/discussions">Discussion</a>
    </td>
  </tr>
</table>

---

## 📄 License

[MIT License](../LICENSE) © 2026 AI Quant Dr. (DengGang)

Please credit this repo in any forks or references. Thanks for supporting the project's ongoing maintenance.

## ⚠️ Disclaimer

This project is for learning and research only and does not constitute investment advice. Financial markets carry risk; past backtest results do not represent future performance. The author is not responsible for any losses arising from using this project.

---

*Last updated: 2026-08-30*


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
