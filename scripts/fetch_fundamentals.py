"""Fetch Screener fundamentals + build PIT features. Wrapper over `fundamentals`.

py -3.12 scripts/fetch_fundamentals.py fetch
py -3.12 scripts/fetch_fundamentals.py build-features
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["fundamentals", *sys.argv[1:]]))
