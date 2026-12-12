"""Evaluate market regime detectors (Phase 7). Thin wrapper over `quantedge regimes evaluate`.

py -3.12 scripts/evaluate_regimes.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["regimes", "evaluate", *sys.argv[1:]]))
