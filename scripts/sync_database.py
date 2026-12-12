"""Initialize DB schema and sync processed Parquet bars (Phase 3).

    py -3.12 scripts/sync_database.py [--database-url URL]

URL resolution: --database-url > QUANTEDGE_DATABASE_URL > config/database.yaml
(default local SQLite at data/quantedge.db). Thin wrapper over `quantedge db`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from quantedge.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["db", "sync", *sys.argv[1:]]))
