"""Restore a QuantEdge database backup (Phase 13).

Usage:
    py -3.12 scripts/restore_database.py backups/quantedge_backup_<stamp>.json.gz
        [--database-url URL]
Creates schema if needed, clears tables in reverse dependency order,
reinserts rows, and verifies row counts against the backup manifest.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import sqlalchemy as sa  # noqa: E402

from quantedge.db.models import Base  # noqa: E402
from quantedge.db.session import get_engine, resolve_database_url  # noqa: E402


def parse_value(column, value):
    """Convert JSON values back to column types (datetimes especially:
    SQLite's DateTime binder rejects ISO strings)."""
    from datetime import datetime

    if isinstance(value, str) and isinstance(column.type, sa.DateTime):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return value
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("backup_file", type=Path)
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()
    with gzip.open(args.backup_file, "rt", encoding="utf-8") as fh:
        payload = json.load(fh)
    tables_data: dict = payload.get("tables", {})
    url = resolve_database_url(args.database_url)
    engine = get_engine(url)
    Base.metadata.create_all(engine)
    counts: dict[str, int] = {}
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        for table in Base.metadata.sorted_tables:
            rows = tables_data.get(table.name, [])
            clean = [
                {k: parse_value(table.columns[k], v) for k, v in row.items() if k in table.columns}
                for row in rows
            ]
            if clean:
                conn.execute(table.insert(), clean)
            counts[table.name] = len(rows)
            if engine.dialect.name == "postgresql" and clean:
                pk = next(iter(table.primary_key.columns))
                conn.execute(
                    sa.text(
                        "SELECT setval(pg_get_serial_sequence(:tbl, :pk), "
                        "(SELECT MAX(id) FROM " + table.name + "))"
                    ),
                    {"tbl": table.name, "pk": pk.name},
                )
        # verify
        for table in Base.metadata.sorted_tables:
            actual = conn.execute(sa.select(sa.func.count()).select_from(table)).scalar()
            expected = len(tables_data.get(table.name, []))
            if int(actual) != expected:
                print(f"VERIFY FAILED {table.name}: expected {expected}, got {actual}")
                return 2
    print(json.dumps({"restored_from": str(args.backup_file), "row_counts": counts}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
