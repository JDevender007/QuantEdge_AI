"""Run paper trading (replay/live/drill). Wrapper over `quantedge paper`.

py -3.12 scripts/run_paper_trading.py start --strategy swing --capital 100000
py -3.12 scripts/run_paper_trading.py drill
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["paper", *sys.argv[1:]]))
