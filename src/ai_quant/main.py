# free signals: https://194-242-56-10.sslip.io/m/gh
"""Main entry point for the quant backtesting framework.

Run a backtest from command line with a YAML configuration file.

Usage:
    python -m ai_quant.main config.yaml

Or run directly:
    from ai_quant.main import main
    main(["config.yaml"])
"""

from __future__ import annotations

import sys
from pathlib import Path

from ai_quant.config import load_config_from_yaml, setup_logging
from ai_quant.engine import BacktestEngine


def main(argv: list[str] | None = None) -> int:
    """Run a backtest.

    Args:
        argv: Command line arguments (defaults to sys.argv)

    Returns:
        Exit code (0 for success, 1 for error)
    """
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        print("Usage: python -m ai_quant.main <config.yaml>")
        print("\nExample:")
        print("  python -m ai_quant.main configs/ma_cross.yaml")
        return 1

    config_path = Path(argv[0])
    if not config_path.exists():
        print(f"Error: Config file not found: {config_path}")
        return 1

    try:
        config = load_config_from_yaml(config_path)
        setup_logging(config.global_settings.log_level)

        engine = BacktestEngine(config)
        engine.setup()
        results = engine.run()

        return 0

    except Exception as e:
        print(f"Error: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
