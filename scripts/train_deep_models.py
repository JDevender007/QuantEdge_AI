"""Train Phase 6 deep sequence models. Thin wrapper over `models deep-train`.

py -3.12 scripts/train_deep_models.py [--model lstm] [--seq-len 20] [--device cuda]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["models", "deep-train", *sys.argv[1:]]))
