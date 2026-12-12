"""Phase 13 monitoring + backup/restore tests (SQLite round-trip)."""

from __future__ import annotations

import gzip
import json
import subprocess
import sys
from pathlib import Path

import sqlalchemy as sa

from quantedge.core.config import default_config_dir
from quantedge.db.repository import get_or_create_instrument
from quantedge.db.session import get_engine, init_db, session_factory
from quantedge.monitoring.alerts import evaluate_alerts
from quantedge.monitoring.health import run_health_checks

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def test_health_checks_ok_on_sqlite(tmp_path):
    url = f"sqlite:///{tmp_path / 'h.db'}"
    engine = get_engine(url)
    init_db(engine)
    engine.dispose()
    report = run_health_checks(config_dir=default_config_dir(), data_dir=tmp_path, database_url=url)
    by_name = {c["name"]: c for c in report["checks"]}
    assert by_name["config"]["status"] == "ok"
    assert by_name["database"]["status"] == "ok"
    assert by_name["python_version"]["status"] == "ok"
    alerts = evaluate_alerts(report)
    assert all(a["severity"] != "critical" for a in alerts)


def test_health_checks_fail_on_bad_db_scheme(tmp_path):
    report = run_health_checks(
        config_dir=default_config_dir(), data_dir=tmp_path, database_url="mysql://u:p@host/db"
    )
    assert report["status"] == "fail"
    assert any(a["severity"] == "critical" for a in evaluate_alerts(report))


def test_backup_restore_roundtrip(tmp_path):
    src_url = f"sqlite:///{tmp_path / 'src.db'}"
    engine = get_engine(src_url)
    init_db(engine)
    session = session_factory(engine)()
    get_or_create_instrument(session, "TEST", "NSE", instrument_type="equity", name="Test Co")
    session.commit()
    session.close()
    engine.dispose()

    backup_dir = tmp_path / "backups"
    r1 = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "backup_database.py"),
            "--database-url",
            src_url,
            "--output-dir",
            str(backup_dir),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r1.returncode == 0, r1.stderr
    backups = sorted(backup_dir.glob("*.json.gz"))
    assert len(backups) == 1
    with gzip.open(backups[0], "rt", encoding="utf-8") as fh:
        payload = json.loads(fh.read())
    assert payload["row_counts"]["instruments"] == 1

    dst_url = f"sqlite:///{tmp_path / 'dst.db'}"
    r2 = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "restore_database.py"),
            str(backups[0]),
            "--database-url",
            dst_url,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r2.returncode == 0, r2.stderr
    engine2 = get_engine(dst_url)
    with engine2.connect() as conn:
        count = conn.execute(sa.text("SELECT COUNT(*) FROM instruments")).scalar()
        symbol = conn.execute(sa.text("SELECT symbol FROM instruments")).scalar()
    assert count == 1 and symbol == "TEST"
    engine2.dispose()
