# TESTING.md - Testing Strategy

> This document defines the testing approach for the framework.

---

## Testing Philosophy

1. **Test behavior, not implementation**
2. **Test boundaries** and error conditions
3. **Test reproducibility** with fixed seeds / fixtures
4. **Test isolation**: each test is independent
5. **Mark-to-market metrics**: assert drawdown from equity curve, not fill cashflows

## Test Structure

```
tests/
├── unit/
│   ├── test_models.py
│   ├── test_events.py
│   ├── test_strategies.py
│   ├── test_portfolio.py
│   ├── test_reporting.py
│   └── test_sqlite_source.py
└── integration/
    └── test_backtest.py      # CSV fixtures (no mock data source)
```

## Unit Tests

### Models / Events / Strategies / Portfolio

Cover validation, event history limits, MA/RSI/Bollinger signals, fill accounting, and equity history (one point per distinct bar timestamp).

### Reporting

```python
def test_generate_html_report(tmp_path):
    """HTML generator writes report files."""
    generate_html_report(config, portfolio, results, tmp_path / "report.html")
    assert (tmp_path / "report.html").exists()
    assert (tmp_path / "report.json").exists()
```

### SQLite

Skipped automatically if `./data/hs300_daily_2025.db` is missing:

```python
@pytest.mark.skipif(not DAILY_DB.exists(), reason="daily database not available")
def test_sqlite_daily_load(...):
    ...
```

## Integration Tests

Integration backtests create temporary OHLCV CSVs (numpy/pandas) and run `BacktestEngine` end-to-end with `data_source.name = csv`.

## Manual / E2E Checks

```bash
# Full unit + integration
pytest tests/ -q

# T3Time (requires torch, embeddings, model, T3Time repo)
python -m ai_quant.main src/ai_quant/config_t3time.yaml

# Validate report MDD matches equity curve
# (see reporting.build_report_data / risk.max_drawdown)
```

## Running Tests

```bash
pytest
pytest --cov=src --cov-report=html
pytest tests/unit/test_strategies.py
pytest -m integration
pytest -m "not slow"
```

## Coverage Goals

| Component | Coverage Goal |
|-----------|---------------|
| Core Models | 100% |
| Event System | 95% |
| Strategies | 90% |
| Portfolio | 95% |
| Reporting | 80% |
| Data sources | 80% |
| Engine | 80% |

---

*Write tests before or alongside code. Every bug fix should include a regression test.*
*Last updated: 2026-08-30*
