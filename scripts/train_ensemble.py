"""Train/evaluate the Phase 8 ensemble. Thin wrapper over `models ensemble-train`.

py -3.12 scripts/train_ensemble.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["models", "ensemble-train", *sys.argv[1:]]))
