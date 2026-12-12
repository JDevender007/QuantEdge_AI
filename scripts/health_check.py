"""Run Phase 13 health checks. Wrapper over `monitoring health`.

    py -3.12 scripts/health_check.py [--database-url URL]
Exit 0 = ok/warn, 2 = a critical check failed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["monitoring", "health", *sys.argv[1:]]))
