"""Cycle 27 HIGH_VOLATILITY barrier shadow tests.

Shadow signals must be logged only — never turned into orders.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from quantedge.core.config import default_config_dir
from quantedge.research.shadow import evaluate_shadow
from quantedge.services.paper_clock import PaperClockRunner
from quantedge.services.paper_trading_service import PaperTradingService

ROOT = Path(__file__).resolve().parents[2]
CFG = default_config_dir()


class FakeBarrierModel:
    """Duck-typed barrier model: always predicts take-profit (+1 decoded)."""

    classes_ = np.array([0, 1, 2])
    # Multi-element array: regression for the `array or []` ambiguity crash
    # seen live with the real 77-feature artifact (cycle 27 deployment).
    feature_names_in_ = np.array(["close", "open", "high"])

    def predict_proba(self, X):
        return np.tile(np.array([[0.1, 0.2, 0.7]]), (len(X), 1))


def test_evaluate_shadow_gating():
    row = pd.DataFrame({"close": [100.0]})
    model = FakeBarrierModel()
    rec = evaluate_shadow(model, row, "HIGH_VOLATILITY", "TEST")
    assert rec is not None and rec["pred_decoded"] == 1 and rec["p_tp"] == pytest.approx(0.7)
    assert evaluate_shadow(model, row, "SIDEWAYS", "TEST") is None
    assert evaluate_shadow(model, row, None, "TEST") is None
    assert evaluate_shadow(None, row, "HIGH_VOLATILITY", "TEST") is None


def _bars(n=160):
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


def test_runner_shadow_records_without_orders(tmp_path):
    data_dir = tmp_path / "data"
    (data_dir / "regimes").mkdir(parents=True)
    frame = _bars()
    regimes = pd.DataFrame(
        {"timestamp": frame["timestamp"], "regime_rule": ["HIGH_VOLATILITY"] * len(frame)}
    )
    regimes.to_parquet(
        data_dir / "regimes" / "benchmark_regimes_v1.parquet", engine="pyarrow", index=False
    )
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    joblib.dump(FakeBarrierModel(), models_dir / "logistic_regression_barrier_label_test.joblib")

    service = PaperTradingService(
        project_root=ROOT,
        data_dir=data_dir,
        config_dir=CFG,
        symbols=["TEST"],
        strategy_id="swing",
        capital_inr=500_000.0,
        mode="delivery",
        signal_source="rule",
    )
    shadow_path = tmp_path / "shadow_barrier_hv.jsonl"
    runner = PaperClockRunner(
        service,
        lambda _s: {"TEST": frame},
        interval_seconds=0,
        max_cycles=1,
        sleep_fn=lambda _s: None,
        output_dir=tmp_path / "reports",
        shadow_models_dir=models_dir,
        shadow_path=shadow_path,
    )
    summary = runner.run()
    assert summary["status"] == "completed"
    assert summary["cycle_reports"][0]["shadow_signals"] == 1
    assert summary["cycle_reports"][0]["shadow_status"] == "active"
    assert shadow_path.is_file()
    records = [json.loads(line) for line in shadow_path.read_text().splitlines() if line.strip()]
    assert len(records) == 1
    assert records[0]["symbol"] == "TEST" and records[0]["regime"] == "HIGH_VOLATILITY"
    # Shadow must never create orders: every broker order is a swing order.
    for order in service.broker.get_orders():
        assert str(order.client_order_id).startswith("swing:")
