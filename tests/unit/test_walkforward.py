"""Walk-forward ML tests on a small synthetic panel (deterministic)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from quantedge.data.cleaning import bars_to_frame
from quantedge.data.schemas import Bar
from quantedge.data.storage import ParquetStore
from quantedge.features.feature_pipeline import build_features, save_feature_dataset
from quantedge.labels.config import LabelConfig
from quantedge.labels.pipeline import generate_and_save
from quantedge.models.classifiers import get_classifier
from quantedge.models.walkforward import GRIDS, run_walk_forward


def _bars(n=360):
    rows = []
    for i in range(n):
        close = 100.0 * np.exp(0.002 * i + 0.03 * np.sin(i / 9.0))
        rows.append(
            Bar(
                timestamp=(datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=i)),
                exchange="NSE",
                symbol="TEST",
                open=float(close),
                high=float(close * 1.01),
                low=float(close * 0.99),
                close=float(close),
                adj_close=float(close),
                volume=50_000 + i,
                data_source="fixture",
                data_frequency="1d",
                ingestion_timestamp=datetime(2025, 1, 1, tzinfo=UTC),
            )
        )
    return rows


def test_classifier_params_override():
    model = get_classifier("logistic_regression", params={"C": 0.01})
    assert model.named_steps["model"].C == 0.01
    lgbm = get_classifier("lightgbm", params={"learning_rate": 0.03, "num_leaves": 15})
    assert lgbm.named_steps["model"].learning_rate == 0.03
    assert lgbm.named_steps["model"].num_leaves == 15


def test_grids_are_small_and_preregistered():
    assert set(GRIDS) == {"logistic_regression", "lightgbm"}
    assert len(GRIDS["logistic_regression"]) == 4
    assert len(GRIDS["lightgbm"]) == 4


def test_walk_forward_runs_on_synthetic_panel(tmp_path):
    bars = _bars()
    frame = bars_to_frame(bars)
    store = ParquetStore(tmp_path)
    store.save_processed(frame, "TEST", "1d", "fixture", datetime(2025, 1, 1, tzinfo=UTC))
    features = build_features(frame, benchmark=None, frequency="1d")
    save_feature_dataset(features, "TEST", "1d", tmp_path, version="v3")
    cfg = LabelConfig()
    generate_and_save(frame, tmp_path, cfg)

    result = run_walk_forward(
        tmp_path,
        ["TEST"],
        model_names=("logistic_regression",),
        n_folds=2,
        chosen_params={"logistic_regression": {"params": {"C": 0.1}}},
    )
    assert result["status"] == "ok"
    entry = result["results"]["logistic_regression"]
    assert len(entry["folds"]) == 2
    pooled = entry["pooled_oof"]
    assert pooled["n"] > 0
    assert 0.0 <= pooled["classification"]["balanced_accuracy"] <= 1.0
    # no fold's test rows overlap its train rows (purge by construction):
    # pooled OOF count equals sum of fold test counts
    assert pooled["n"] == sum(f["n_test"] for f in entry["folds"])
