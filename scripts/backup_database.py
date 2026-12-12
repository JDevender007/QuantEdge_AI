"""Back up the QuantEdge database to a gzipped JSON snapshot.

Works for SQLite and PostgreSQL via SQLAlchemy reflection (data-level
backup). For production PostgreSQL prefer also pg_dump (see
docs/deployment.md). Usage:
    py -3.12 scripts/backup_database.py [--database-url URL] [--output-dir backups]
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import sqlalchemy as sa  # noqa: E402

from quantedge.db.session import get_engine, resolve_database_url  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--output-dir", type=Path, default=Path("backups"))
    args = parser.parse_args()
    url = resolve_database_url(args.database_url)
    engine = get_engine(url)
    tables: dict[str, list[dict]] = {}
    with engine.connect() as conn:
        for table in sa.inspect(engine).get_table_names():
            rows = conn.execute(sa.text(f"SELECT * FROM {table}")).mappings().all()
            tables[table] = [
                {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in row.items()}
                for row in rows
            ]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = args.output_dir / f"quantedge_backup_{stamp}.json.gz"
    payload = {
        "created_at": datetime.now(UTC).isoformat(),
        "tables": tables,
        "row_counts": {k: len(v) for k, v in tables.items()},
    }
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, default=str)
    print(json.dumps({"backup_path": str(path), "row_counts": payload["row_counts"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
