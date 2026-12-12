"""Engine/session factory and database configuration (Phase 3)."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from quantedge.core.exceptions import ConfigError
from quantedge.db.models import Base

SUPPORTED_SCHEMES = ("sqlite", "postgresql")


def _project_root() -> Path:
    for cand in (Path(__file__).resolve().parents[3], Path.cwd(), Path("/app")):
        if (cand / "config" / "database.yaml").is_file():
            return cand
    return Path(__file__).resolve().parents[3]


def resolve_database_url(
    explicit_url: str | None = None, config_dir: Path | str | None = None
) -> str:
    """Resolve URL: explicit arg > env > config/database.yaml > sqlite default."""
    if explicit_url:
        return _normalize(explicit_url)
    env_url = os.environ.get("QUANTEDGE_DATABASE_URL", "").strip()
    if env_url:
        return _normalize(env_url)

    cfg_dir = Path(config_dir) if config_dir is not None else (_project_root() / "config")
    cfg_path = cfg_dir / "database.yaml"
    if cfg_path.is_file():
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        url = str(data.get("url", "")).strip()
        if url:
            return _normalize(url, cfg_dir.parent)
    return _normalize("sqlite:///data/quantedge.db")


def _normalize(url: str, root: Path | None = None) -> str:
    scheme = url.split("://", 1)[0].split("+")[0]
    if scheme not in SUPPORTED_SCHEMES:
        raise ConfigError(
            f"Unsupported database scheme {scheme!r}; expected one of {SUPPORTED_SCHEMES}"
        )
    if scheme == "sqlite" and url.startswith("sqlite:///"):
        rel = url[len("sqlite:///") :]
        if rel and rel != ":memory:" and not Path(rel).is_absolute():
            base = root or _project_root()
            return f"sqlite:///{(base / rel).as_posix()}"
    if scheme == "postgresql" and url.startswith("postgresql://"):
        # Accept plain postgresql:// by upgrading to the psycopg driver explicitly.
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def get_engine(database_url: str | None = None, echo: bool = False) -> Engine:
    resolved = (
        resolve_database_url(database_url)
        if database_url is None or "://" in database_url
        else database_url
    )
    engine = create_engine(resolved, echo=echo, future=True)
    if resolved.startswith("sqlite:///") and ":memory:" not in resolved:
        path = Path(resolved[len("sqlite:///") :])
        path.parent.mkdir(parents=True, exist_ok=True)
    return engine


def init_db(engine: Engine) -> list[str]:
    """Create all tables if absent. Returns sorted table names."""
    Base.metadata.create_all(engine)
    return sorted(Base.metadata.tables.keys())


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
