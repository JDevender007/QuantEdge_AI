"""Walk-forward ML evaluation. Wrapper over `models walkforward`.

py -3.12 scripts/run_walkforward.py [--models logistic_regression,lightgbm]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["models", "walkforward", *sys.argv[1:]]))
