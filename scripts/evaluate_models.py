"""Evaluate a saved model artifact (val/test) or compare the latest run.

py -3.12 scripts/evaluate_models.py --artifact models/<file>.joblib
py -3.12 scripts/evaluate_models.py compare
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "compare":
        raise SystemExit(main(["models", "compare"]))
    raise SystemExit(main(["models", "evaluate", *sys.argv[1:]]))
