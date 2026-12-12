"""Train Phase 5 models (default: all). Thin wrapper over `quantedge models train`.

py -3.12 scripts/train_models.py [--model lightgbm] [--database-url URL]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["models", "train", *sys.argv[1:]]))
