# AI Quant Framework 源码说明

> 包路径：`src/ai_quant`

事件驱动量化回测框架的实现包。从仓库根目录运行：

```bash
pip install -e src
# 或设置 PYTHONPATH=src
python -m ai_quant.main src/ai_quant/config.yaml
```

## 包结构

```
ai_quant/
├── main.py                 # CLI 入口
├── registry.py             # 插件注册表
├── config.yaml             # 默认配置（SQLite + MA）
├── config_t3time.yaml      # T3Time + Embedding 配置
├── core/                   # 模型、事件、基类、异常
├── config/                 # Pydantic 配置与日志
├── data/                   # csv / sqlite / multistock_csv / t3time_csv
├── strategy/               # ma_cross / rsi / bollinger / t3time
├── risk/                   # SimpleRiskManager / FullRiskManager
├── execution/              # BacktestExecutor
├── portfolio/              # 组合与净值历史
├── analysis/               # PerformanceAnalyzer（盯市净值）
├── reporting/              # HTML Dashboard 生成
└── engine/                 # BacktestEngine
```

## 快速配置

### 规则策略（SQLite）

```yaml
data_source:
  name: sqlite
  params:
    db_path: ./data/hs300_daily_2025.db
    symbol: "000001.SZ"

strategies:
  - name: ma_cross
    params: { fast_period: 5, slow_period: 20 }

output:
  html_report: output/backtest_report.html
```

### T3Time

```bash
python -m ai_quant.main src/ai_quant/config_t3time.yaml
```

依赖：`torch`、`einops`、`h5py`、`pandas`，以及：

- `./models/best_model.pth`
- `./data/embeddings/{train,val,test}/`
- T3Time 仓库路径（`t3time_model_dir`）与多元 CSV

## 内置插件一览

| 类别 | 注册名 |
|------|--------|
| data_source | `csv`, `sqlite`, `multistock_csv`, `t3time_csv` |
| strategy | `ma_cross`, `rsi`, `bollinger`, `t3time` |
| risk_manager | `simple`, `full` |
| executor | `backtest` |
| analyzer | `performance` |

## 输出

`BacktestEngine` 根据 `output` 配置写出：

- 控制台指标
- JSON 结果（`json_path`）
- HTML Dashboard（`html_report`）— 详见 [docs/VISUALIZATION.md](../docs/VISUALIZATION.md)
- 风控 HTML 报告（`risk_report`，需 `full` 风控）
- 多股票 HTML 报告（`multi_stock_report`，多标的同时回测时）

## 扩展

继承对应基类并在 `registry.py` 的 `_register_builtins()` 中注册，或使用 `@register` 装饰器。详见 [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)。
