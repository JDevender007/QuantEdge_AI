"""Phase 5 model tests on synthetic frames (predictive logic only)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from quantedge.models.classifiers import MODEL_NAMES, get_classifier
from quantedge.models.dataset import ExperimentData
from quantedge.models.metrics import classification_metrics, simulate_signal
from quantedge.models.training import approval_gate, train_one


def _frame(n=30, start_day=0, pattern_offset=0):
    rows = []
    for i in range(n):
        rows.append(
            {
                "timestamp": datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=start_day + i),
                "symbol": "TEST",
                "f1": float(i % 7),
                "f2": float((i * 3) % 11),
                "direction_5": [-1, 0, 1][(i + pattern_offset) % 3],
                "next_log_ret": 0.001,
            }
        )
    return pd.DataFrame(rows)


def _data():
    return ExperimentData(
        feature_columns=["f1", "f2"],
        splits={"train": _frame(60, 0), "val": _frame(30, 100, 1), "test": _frame(30, 200, 2)},
        feature_availability_train={"f1": 1.0, "f2": 1.0},
        panel_rows=120,
        target="direction_5",
    )


def test_classification_metrics_perfect():
    y = np.array([-1, 0, 1, 1, -1])
    m = classification_metrics(y, y.copy())
    assert m["accuracy"] == 1.0 and m["balanced_accuracy"] == 1.0 and m["macro_f1"] == 1.0
    assert m["confusion_matrix"] == [[2, 0, 0], [0, 1, 0], [0, 0, 2]]


def test_simulate_signal_hand_case():
    meta = pd.DataFrame(
        {
            "timestamp": [datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=i) for i in range(4)],
            "symbol": "TEST",
            "y_pred": [1, 1, -1, 0],
            "next_log_ret": [0.01, 0.02, -0.01, 0.05],
        }
    )
    metrics, panel = simulate_signal(meta, cost_per_side=0.001)
    # gross: .01, .02, (-1*-.01)=.01, 0 ; costs on changes [1,0,2,1]*.001
    expected_net = [0.009, 0.02, 0.008, -0.001]
    assert panel["net_ret"].tolist() == pytest.approx(expected_net)
    assert metrics["position_changes"] == 3
    assert metrics["total_cost_pct"] == pytest.approx(0.004)


def test_all_model_factories_fit_and_predict():
    data = _data()
    x_train = data.splits["train"][data.feature_columns]
    y_train = data.splits["train"]["direction_5"].to_numpy() + 1
    x_test = data.splits["test"][data.feature_columns]
    for name in MODEL_NAMES:
        model = get_classifier(name, random_state=42)
        model.fit(x_train, y_train)
        pred = model.predict(x_test)
        assert set(np.unique(pred)) <= {0, 1, 2}, name
        proba = model.predict_proba(x_test)
        assert proba.shape == (len(x_test), 3), name
        assert np.allclose(proba.sum(axis=1), 1.0, atol=1e-6), name


def test_unknown_model_rejected():
    with pytest.raises(ValueError, match="Unknown model"):
        get_classifier("nope")


def test_imputer_uses_train_only_statistics():
    x_train = pd.DataFrame({"f": [1.0, 3.0, np.nan, 5.0]})  # train median = 3
    y_train = np.array([0, 1, 2, 1])
    model = get_classifier("logistic_regression")
    model.fit(x_train, y_train)
    imputer = model.named_steps["imputer"]
    assert imputer.statistics_[0] == pytest.approx(3.0)


def test_train_one_majority_and_gate():
    data = _data()
    model, result = train_one("majority", data, "direction_5", cost_per_side=0.001)
    assert result["is_baseline"] is True
    assert result["gate"]["approved_for_paper"] is False  # baselines never approved
    assert result["splits"]["test"]["classification"]["n"] == 30
    assert model is not None


def test_approval_gate_rules():
    majority = {"balanced_accuracy": 0.34}
    good_metrics = {"balanced_accuracy": 0.45}
    good_sim = {"profit_factor_daily": 1.5, "total_net_return_pct": 0.02}
    approved, reasons = approval_gate("random_forest", good_metrics, good_sim, majority)
    assert approved and reasons == []
    weak_sim = {"profit_factor_daily": 0.9, "total_net_return_pct": -0.01}
    approved, reasons = approval_gate("random_forest", good_metrics, weak_sim, majority)
    assert not approved and len(reasons) >= 2
    approved, _ = approval_gate("neutral", good_metrics, good_sim, majority)
    assert not approved
