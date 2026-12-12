"""Backtest Phase 9 strategies (research only). Wrapper over `strategies backtest`.

py -3.12 scripts/backtest_strategies.py --strategy swing
py -3.12 scripts/backtest_strategies.py --strategy positional --research-override
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["strategies", "backtest", *sys.argv[1:]]))
