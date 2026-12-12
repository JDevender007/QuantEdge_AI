"""Collect + score news (Phase 7). Thin wrapper over `quantedge news collect`.

py -3.12 scripts/collect_news.py [--scorer finbert]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["news", "collect", *sys.argv[1:]]))
