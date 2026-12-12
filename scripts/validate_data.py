"""Validate processed Parquet datasets (Phase 2).

    py -3.12 scripts/validate_data.py

Thin wrapper over `quantedge data validate`. Exit 0 = all files pass
(critical checks); 2 = critical failure or no processed files found.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["data", "validate", *sys.argv[1:]]))
