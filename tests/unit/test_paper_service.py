"""Paper trading service tests: replay, drills, live fake fetcher (Phase 11)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantedge.core.config import default_config_dir
from quantedge.services.paper_trading_service import PaperTradingService, run_incident_drills

ROOT = Path(__file__).resolve().parents[2]
CFG = default_config_dir()


def _canonical_bars(n=140):
    rows = []
    for i in range(n):
        close = 100.0 * np.exp(0.004 * i + 0.03 * np.sin(i / 5.0))
        rows.append(
            {
                "timestamp": datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=i),
                "exchange": "NSE",
                "symbol": "TEST",
                "instrument_token": None,
                "open": close * 0.999,
                "high": close * 1.01,
                "low": close * 0.99,
                "close": float(close),
                "adj_close": float(close),
                "volume": 100_000 + i * 100,
                "turnover": None,
                "vwap": None,
                "data_source": "fixture",
                "data_frequency": "1d",
                "ingestion_timestamp": datetime(2026, 6, 1, tzinfo=UTC),
            }
        )
    return pd.DataFrame(rows)


def _service(tmp_path, symbols=("TEST",)):
    return PaperTradingService(
        project_root=ROOT,
        data_dir=tmp_path,
        config_dir=CFG,
        symbols=list(symbols),
        strategy_id="swing",
        capital_inr=500_000.0,
        mode="delivery",
        signal_source="rule",
    )


def test_replay_session_reports_and_reconciles(tmp_path):
    service = _service(tmp_path)
    report = service.run_replay({"TEST": _canonical_bars()})
    assert report["reconciliation"]["status"] == "ok"
    assert report["closed_trades"] >= 0
    assert np.isfinite(report["equity_inr"])
    outputs = service.write_outputs(tmp_path / "out", "testrun")
    assert Path(outputs["report_json"]).is_file()
    assert Path(outputs["journal"]).is_file()
    assert Path(outputs["report_md"]).is_file()


def test_incident_drills_all_pass(tmp_path):
    results = run_incident_drills(ROOT, tmp_path, CFG, ["RELIANCE"])
    assert results["duplicate_prevention"]["pass"]
    assert results["broker_disconnect"]["pass"]
    assert results["kill_switch"]["pass"]
    assert results["feed_interruption"]["pass"]


def test_live_cycles_fake_fetcher_and_feed_outage(tmp_path):
    service = _service(tmp_path)
    bars = _canonical_bars()

    def fetcher(_symbols):
        return {"TEST": bars}

    cycles = service.run_live_cycles(fetcher, cycles=2)
    assert cycles[0]["status"] == "ok"
    assert cycles[1]["bars_processed"] == 0  # no new bars on second poll

    def broken(_symbols):
        raise RuntimeError("feed down")

    cycles2 = service.run_live_cycles(broken, cycles=1)
    # NOTE: run_live_cycles restarts priming per call; broken fetcher fails before priming anyway
    assert cycles2[0]["status"] == "feed_interruption"
    assert service.health()["data_feed_ok"] is False


def test_ensemble_provider_smoke_if_artifacts_exist():
    ensembles = (
        sorted((ROOT / "models").glob("ensemble_*.joblib")) if (ROOT / "models").is_dir() else []
    )
    features = ROOT / "data" / "features" / "RELIANCE_1d_v1.parquet"
    if not ensembles or not features.is_file():
        pytest.skip("ensemble artifacts/data not present in this checkout")
    from quantedge.services.model_inference import EnsembleSignalProvider

    provider = EnsembleSignalProvider(ROOT, ROOT / "data", ["RELIANCE"])
    frame = pd.read_parquet(features, engine="pyarrow")
    proba = provider._probabilities_for_row("RELIANCE", frame.iloc[-1])
    if proba is not None:
        assert proba.shape == (3,)
        assert proba.sum() == pytest.approx(1.0, abs=1e-6)
