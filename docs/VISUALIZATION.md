# VISUALIZATION.md - 可视化报告

> Analyzer / Portfolio 结构化输出 → HTML Dashboard

---

## 概述

回测结束后，若配置 `output.html_report`，引擎会调用 `ai_quant.reporting` 生成：

- `*.html`：自包含 Dashboard（内嵌 JSON + Chart.js CDN）
- `*.json`：结构化报告数据（前后端解耦）

## 启用方式

```yaml
output:
  console: true
  json_path: output/backtest_report.json
  html_report: output/backtest_report.html
  risk_report: output/risk_report.html          # FullRiskManager 时生效
  multi_stock_report: output/multi_stock.html  # 多标的回测时生效
```

T3Time 示例见 `src/ai_quant/config_t3time.yaml`；多标的示例见 `config_*_multistock_10.yaml`。

## Dashboard 布局

| 区域 | 内容 |
|------|------|
| Header | 策略、标的、区间、初始资金；A股/国际色彩切换 |
| KPI ×5 | 累计收益、夏普、最大回撤、胜率、信号准确率 |
| 资金曲线 | 策略净值 vs 买入持有基准 |
| 回撤曲线 | 相对历史峰值的回撤（恒 ≤ 0） |
| 风险雷达 | Sharpe / Sortino / Calmar / 胜率 / 盈亏比 / Alpha |
| 月度热力图 | 按年月的收益率色块（红涨绿跌可切换） |
| 盈亏分布 | 交易收益率分桶柱状图 |
| 信号评估 | Precision / Recall / F1 + 混淆矩阵 |
| 基准对比 | Alpha / Beta / IR / R² |
| 交易明细 | 开平仓、方向、盈亏表 |

## 数据流

```
BacktestEngine.run()
  → Portfolio.get_equity_history() / get_trades()
  → PerformanceAnalyzer.get_results()
  → reporting.build_report_data()
  → reporting.generate_html_report()
  → （可选）reporting.generate_risk_report()        # FullRiskManager
  → （可选）reporting.generate_multi_stock_report() # 多标的
```

## 回撤曲线说明

回撤衡量「相对历史最高净值」的跌幅，**不是月度盈亏**：

\[
\text{drawdown}_t = \frac{equity_t}{\max_{i \le t} equity_i} - 1 \le 0
\]

某月盈利但未创新高时，回撤曲线仍为负值；请用月度热力图或资金曲线查看盈亏。

## 技术栈

| 组件 | 选型 |
|------|------|
| 前端 | 原生 HTML + Vanilla JS |
| 图表 | Chart.js 4.x（CDN） |
| 热力图 / 混淆矩阵 | CSS Grid / HTML 表格 |
| 主题 | CSS Variables（`--color-profit` / `--color-loss`） |

## 模块文件

```
src/ai_quant/reporting/
├── report_builder.py      # JSON schema
├── html_generator.py      # 写出 HTML/JSON
├── risk_report_builder.py # 风控报告 JSON
├── risk_html_generator.py # 风控 HTML
├── multi_stock_report.py  # 多股票报告
└── static/
    ├── dashboard.html
    ├── dashboard.css
    ├── dashboard.js
    ├── risk_report.html
    ├── risk_report.css
    └── risk_report.js
```

---

*Synced with visualization design and reporting module.*
*Last updated: 2026-08-30*
