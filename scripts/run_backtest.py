"""Run the Phase 10 event-driven backtest. Wrapper over `backtest run`.

py -3.12 scripts/run_backtest.py --strategy swing --capital 100000
py -3.12 scripts/run_backtest.py --strategy swing --walk-forward-folds 4
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["backtest", "run", *sys.argv[1:]]))
