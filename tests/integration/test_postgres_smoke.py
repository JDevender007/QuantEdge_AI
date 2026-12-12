"""Real-PostgreSQL smoke test, gated by env var (never runs in CI default).

Set QUANTEDGE_TEST_PG_URL to a disposable PostgreSQL database, e.g.
  postgresql+psycopg://quantedge:***@127.0.0.1:5432/quantedge_test
It creates the QuantEdge schema, inserts a synthetic fixture bar set,
verifies counts, then deletes its fixture rows.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa

pytestmark = pytest.mark.skipif(
    not os.environ.get("QUANTEDGE_TEST_PG_URL"),
    reason="set QUANTEDGE_TEST_PG_URL to a disposable PostgreSQL DB to run",
)


def test_postgres_roundtrip():
    from quantedge.db.models import HistoricalBarRow, InstrumentRow
    from quantedge.db.session import get_engine, init_db, session_factory

    url = os.environ["QUANTEDGE_TEST_PG_URL"]
    engine = get_engine(url)
    init_db(engine)
    version = engine.connect().execute(sa.text("SELECT version()")).scalar()
    assert "PostgreSQL" in str(version)

    session = session_factory(engine)()
    try:
        session.execute(
            sa.delete(HistoricalBarRow).where(
                HistoricalBarRow.instrument_id.in_(
                    sa.select(InstrumentRow.id).where(InstrumentRow.symbol == "PGTEST")
                )
            )
        )
        session.execute(sa.delete(InstrumentRow).where(InstrumentRow.symbol == "PGTEST"))
        session.commit()
        inst = InstrumentRow(symbol="PGTEST", exchange="NSE", instrument_type="equity")
        session.add(inst)
        session.flush()
        for i in range(3):
            session.add(
                HistoricalBarRow(
                    instrument_id=inst.id,
                    timestamp=datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=i),
                    open=100.0,
                    high=102.0,
                    low=99.0,
                    close=101.0,
                    data_source="integration-test",
                    data_frequency="1d",
                    ingestion_timestamp=datetime(2026, 1, 12, tzinfo=UTC),
                )
            )
        session.commit()
        count = session.scalar(
            sa.select(sa.func.count())
            .select_from(HistoricalBarRow)
            .where(HistoricalBarRow.instrument_id == inst.id)
        )
        assert count == 3
    finally:
        session.execute(
            sa.delete(HistoricalBarRow).where(
                HistoricalBarRow.instrument_id.in_(
                    sa.select(InstrumentRow.id).where(InstrumentRow.symbol == "PGTEST")
                )
            )
        )
        session.execute(sa.delete(InstrumentRow).where(InstrumentRow.symbol == "PGTEST"))
        session.commit()
        session.close()
        engine.dispose()
