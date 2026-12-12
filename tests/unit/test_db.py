"""Database layer tests on SQLite (portable models; PostgreSQL is the
same SQLAlchemy schema, verified separately via the gated integration test)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from quantedge.core.exceptions import ConfigError
from quantedge.data.cleaning import bars_to_frame
from quantedge.data.schemas import Bar
from quantedge.data.storage import ParquetStore
from quantedge.db.models import HistoricalBarRow
from quantedge.db.repository import (
    get_or_create_instrument,
    register_dataset,
    register_feature_metadata,
    sync_processed_parquet,
    upsert_bars,
)
from quantedge.db.session import get_engine, init_db, resolve_database_url, session_factory
from quantedge.features.feature_pipeline import FEATURE_REGISTRY
from quantedge.main import main

IST = ZoneInfo("Asia/Kolkata")


def _bars(n=5):
    out = []
    for i in range(n):
        ts = (datetime(2026, 1, 5, 9, 15, tzinfo=IST) + timedelta(days=i)).astimezone(UTC)
        out.append(
            Bar(
                timestamp=ts,
                exchange="NSE",
                symbol="TEST",
                open=100.0 + i,
                high=102.0 + i,
                low=99.0 + i,
                close=101.0 + i,
                adj_close=101.0 + i,
                volume=1000 + i,
                data_source="stub",
                data_frequency="1d",
                ingestion_timestamp=datetime(2026, 1, 12, tzinfo=UTC),
            )
        )
    return bars_to_frame(out)


def _session(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(engine)
    return engine, session_factory(engine)()


def test_init_db_creates_tables(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 't.db'}")
    tables = init_db(engine)
    assert {
        "instruments",
        "historical_bars",
        "market_calendar",
        "datasets",
        "features_metadata",
        "experiments",
        "models",
    } <= set(tables)


def test_upsert_bars_idempotent(tmp_path):
    _, session = _session(tmp_path)
    instrument = get_or_create_instrument(session, "TEST", "NSE")
    session.commit()
    assert upsert_bars(session, instrument, _bars()) == 5
    session.commit()
    assert upsert_bars(session, instrument, _bars()) == 0  # rerun inserts nothing
    session.commit()
    assert session.scalar(sa.select(sa.func.count()).select_from(HistoricalBarRow)) == 5
    session.close()


def test_bar_unique_constraint(tmp_path):
    engine, session = _session(tmp_path)
    instrument = get_or_create_instrument(session, "TEST", "NSE")
    session.commit()
    upsert_bars(session, instrument, _bars(1))
    session.commit()
    ts = _bars(1)["timestamp"].iloc[0]
    session.add(
        HistoricalBarRow(
            instrument_id=instrument.id,
            timestamp=ts,
            open=1,
            high=1,
            low=1,
            close=1,
            data_source="x",
            data_frequency="1d",
            ingestion_timestamp=ts,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    session.close()


def test_register_dataset_and_features(tmp_path):
    _, session = _session(tmp_path)
    frame = _bars()
    row = register_dataset(
        session,
        name="TEST_1d",
        version="20260112",
        symbol="TEST",
        data_frequency="1d",
        provider="stub",
        parquet_path=tmp_path / "x.parquet",
        frame=frame,
        quality_status="validated_phase2",
    )
    session.commit()
    assert row.rows_count == 5
    # idempotent re-register updates same row
    register_dataset(
        session,
        name="TEST_1d",
        version="20260112",
        symbol="TEST",
        data_frequency="1d",
        provider="stub",
        parquet_path=tmp_path / "x.parquet",
        frame=frame,
        quality_status="validated_phase2",
    )
    session.commit()
    assert register_feature_metadata(session, FEATURE_REGISTRY) == len(FEATURE_REGISTRY)
    session.commit()
    session.close()


def test_sync_processed_parquet(tmp_path):
    store = ParquetStore(tmp_path / "data")
    store.save_processed(_bars(), "TEST", "1d", "stub", datetime(2026, 1, 12, tzinfo=UTC))
    _, session = _session(tmp_path)
    summary = sync_processed_parquet(session, store)
    assert summary["total_bars_inserted"] == 5
    summary2 = sync_processed_parquet(session, store)
    assert summary2["total_bars_inserted"] == 0
    assert summary2["total_bars_existing"] == 5
    session.close()


def test_resolve_database_url_env_and_scheme(monkeypatch, tmp_path):
    monkeypatch.setenv("QUANTEDGE_DATABASE_URL", "postgresql://u:p@127.0.0.1:5432/db")
    url = resolve_database_url(None, tmp_path)
    assert url.startswith("postgresql+psycopg://")
    monkeypatch.setenv("QUANTEDGE_DATABASE_URL", "mysql://u:p@host/db")
    with pytest.raises(ConfigError):
        resolve_database_url(None, tmp_path)


def test_cli_db_init(tmp_path, capsys):
    db = tmp_path / "cli.db"
    rc = main(["db", "init", "--database-url", f"sqlite:///{db}"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert "instruments" in out["tables"]
    assert db.is_file()
