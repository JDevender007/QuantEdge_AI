"""System health checks (Phase 13). Read-only; never mutates state."""

from __future__ import annotations

import platform
import shutil
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa

from quantedge.core.config import load_settings
from quantedge.data.storage import ParquetStore
from quantedge.db.session import get_engine, resolve_database_url


@dataclass(frozen=True)
class HealthCheck:
    name: str
    status: str  # ok | warn | fail
    detail: str

    def to_dict(self) -> dict:
        return {"name": self.name, "status": self.status, "detail": self.detail}


def _check_python() -> HealthCheck:
    ok = sys.version_info[:2] == (3, 12)
    return HealthCheck(
        "python_version", "ok" if ok else "fail", f"{platform.python_version()} ({sys.executable})"
    )


def _check_config(config_dir) -> HealthCheck:
    try:
        settings = load_settings(config_dir)
        return HealthCheck("config", "ok", f"environment={settings.app.environment} live=False")
    except Exception as exc:
        return HealthCheck("config", "fail", str(exc))


def _check_database(database_url: str | None, config_dir) -> HealthCheck:
    try:
        url = resolve_database_url(database_url, config_dir)
        engine = get_engine(url)
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT 1"))
        engine.dispose()
        from sqlalchemy.engine import make_url

        safe = make_url(url).render_as_string(hide_password=True)
        return HealthCheck("database", "ok", safe)
    except Exception as exc:
        return HealthCheck("database", "fail", str(exc)[:200])


def _check_data_freshness(data_dir: Path, max_age_days: int = 7) -> HealthCheck:
    try:
        store = ParquetStore(data_dir)
        files = store.processed_files()
        if not files:
            return HealthCheck("data_freshness", "warn", "no processed parquet files")
        latest = max(f.stat().st_mtime for f in files)
        age_days = (datetime.now(UTC).timestamp() - latest) / 86400.0
        status = "ok" if age_days <= max_age_days else "warn"
        return HealthCheck(
            "data_freshness",
            status,
            f"newest processed bars {age_days:.1f} days old (threshold {max_age_days}d)",
        )
    except Exception as exc:
        return HealthCheck("data_freshness", "fail", str(exc)[:200])


def _check_disk(path: Path) -> HealthCheck:
    try:
        probe = path if path.exists() else Path.cwd()
        free_gb = shutil.disk_usage(probe).free / 1e9
        status = "ok" if free_gb > 1.0 else "fail"
        return HealthCheck("disk_space", status, f"{free_gb:.1f} GB free at {probe}")
    except Exception as exc:
        return HealthCheck("disk_space", "fail", str(exc)[:200])


def run_health_checks(config_dir=None, data_dir=None, database_url: str | None = None) -> dict:
    cfg = Path(config_dir) if config_dir else None
    if data_dir:
        ddir = Path(data_dir)
    else:
        ddir = Path(__file__).resolve().parents[3] / "data"
        if not ddir.is_dir():
            for cand in (Path.cwd() / "data", Path("/app/data")):
                if cand.is_dir():
                    ddir = cand
                    break
    checks = [
        _check_python(),
        _check_config(cfg),
        _check_database(database_url, cfg),
        _check_data_freshness(ddir),
        _check_disk(ddir),
    ]
    statuses = [c.status for c in checks]
    overall = "fail" if "fail" in statuses else ("warn" if "warn" in statuses else "ok")
    return {
        "status": overall,
        "checked_at": datetime.now(UTC).isoformat(),
        "live_trading_enabled": False,
        "checks": [c.to_dict() for c in checks],
    }
