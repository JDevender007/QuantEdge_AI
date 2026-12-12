"""Generate labels v1 from processed Parquet bars (Phase 4).

    py -3.12 scripts/generate_labels.py [--frequency 1d]

Thin wrapper over `quantedge labels generate`. Validates every generated
label frame by independent recomputation before saving.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["labels", "generate", *sys.argv[1:]]))
