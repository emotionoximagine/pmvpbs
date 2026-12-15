# STYLE_GUIDE.md - Code Style Guide

> This document defines coding standards for the project.

---

## Python Style

### PEP 8 Compliance

Follow PEP 8 with these project-specific rules:

- Line length: 100 characters
- Indentation: 4 spaces (no tabs)
- Docstrings: Google Style

### Type Annotations

All public functions must have type annotations:

```python
def process_bar(bar: Bar) -> Signal | None: ...


def calculate_metrics(returns: list[float]) -> dict[str, float]: ...
```

### Naming Conventions

| Type | Convention | Example |
|------|------------|---------|
| Classes | PascalCase | `MACrossStrategy` |
| Functions | snake_case | `calculate_sharpe_ratio` |
| Constants | UPPER_SNAKE | `MAX_POSITIONS` |
| Variables | snake_case | `initial_capital` |
| Private | _prefix | `_internal_state` |
| Type Vars | PascalCase | `T`, `ResultT` |

### File Organization

```
# Standard order
1. Module docstring
2. __future__ imports
3. Standard library
4. Third party
5. Local application
6. __all__
```

## Docstrings

### Module Docstrings

```python
"""Short description.

Longer description if needed, explaining the module's purpose
and key components.
"""
```

### Class Docstrings

```python
class MyStrategy(Strategy):
    """Short description.

    Extended description of the strategy's approach and behavior.

    Attributes:
        fast_period: Period for fast moving average.
        slow_period: Period for slow moving average.
    """
```

### Method Docstrings

```python
def on_bar(self, bar: Bar) -> None:
    """Process a bar and generate signals.

    Called for each bar received from the data source.

    Args:
        bar: Current bar data.

    Raises:
        StrategyError: If computation fails.
    """
```

## Code Patterns

### Avoid

```python
# Don't use global state
global _cache


# Don't mutate inputs
def process(data: list) -> list:
    data.clear()  # Bad!
    return data


# Don't use type-agnostic containers
data = {"key": "value"}  # Use dataclasses instead
```

### Prefer

```python
# Use dataclasses for structured data
@dataclass
class Signal:
    timestamp: datetime
    direction: Direction
    strength: float


# Use immutable where possible
@dataclass(frozen=True)
class Bar: ...


# Use context managers for resources
with open("data.csv") as f:
    ...
```

## Import Guidelines

```python
# Standard library
from collections import defaultdict
from datetime import datetime

# Third party
import numpy as np
from pydantic import BaseModel

# Local application
from ai_quant.core.models import Bar, Signal
from ai_quant.strategy.base import Strategy
```

## Testing Style

### Test Naming

```python
class TestMACrossStrategy:
    def test_golden_cross_generates_long_signal(self): ...

    def test_death_cross_generates_close_signal(self): ...
```

### Test Structure

```python
def test_strategy_signal():
    # Arrange
    strategy = MACrossStrategy("test", {"fast_period": 5, "slow_period": 20})
    
    # Act
    strategy.on_bar(bar)
    
    # Assert
    assert len(strategy.signals) == 1
```

## Linting and Formatting

```bash
# Format code
ruff format .

# Check style
ruff check .

# Type check
mypy src/
```

---

*Keep code consistent with these patterns. When in doubt, look at existing code.*

*Last updated: 2026-08-30*


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
