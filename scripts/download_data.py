"""Repeatable ingestion entry point (Phase 2).

    py -3.12 scripts/download_data.py [--symbols RELIANCE,TCS] [--period 1y]

Thin wrapper over `quantedge data download` (same pipeline, same reports).
Exit 0 = all selected symbols ingested and validated; 2 = any failure.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["data", "download", *sys.argv[1:]]))
