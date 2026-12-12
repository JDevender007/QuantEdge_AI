"""Build feature datasets from processed Parquet (Phase 3).

    py -3.12 scripts/build_features.py [--frequency 1d] [--database-url URL]

Thin wrapper over `quantedge features build`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["features", "build", *sys.argv[1:]]))
