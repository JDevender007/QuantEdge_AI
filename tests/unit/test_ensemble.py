"""Phase 8 ensemble component tests (synthetic probabilities)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from quantedge.ensemble.calibration import apply_temperature, fit_temperature
from quantedge.ensemble.disagreement import (
    apply_rejection,
    disagreement_metrics,
    per_row_prob_std,
    select_rejection_threshold,
)
from quantedge.ensemble.evaluation import predictions_to_simulation
from quantedge.ensemble.weighting import optimize_weights, weighted_average
from quantedge.models.training import approval_gate


def _proba(correct_class_scores):
    p = np.array(correct_class_scores, dtype=float)
    return p / p.sum(axis=1, keepdims=True)


def test_temperature_preserves_argmax_and_fits():
    rng = np.random.default_rng(0)
    # overconfident and wrong: 0.9 on a wrong class, 0.05 on the true class
    y = rng.integers(0, 3, size=200)
    proba = np.full((200, 3), 0.05)
    proba[np.arange(200), (y + 1) % 3] = 0.9
    proba[np.arange(200), y] = 0.05
    proba = proba / proba.sum(axis=1, keepdims=True)
    fit = fit_temperature(proba, y - 1, grid=[0.5, 1.0, 2.0, 4.0])
    assert fit["temperature"] >= 1.0  # softening helps an overconfident correct-ish model
    before = np.argmax(proba, axis=1)
    after = np.argmax(apply_temperature(proba, 3.0), axis=1)
    assert np.array_equal(before, after)  # argmax invariant under T>0


def test_weight_optimizer_finds_best_model():
    y_decoded = np.array([-1, 0, 1] * 20)
    y_enc = y_decoded + 1
    perfect = np.full((60, 3), 0.02)
    perfect[np.arange(60), y_enc] = 0.96
    perfect = perfect / perfect.sum(axis=1, keepdims=True)
    noise = np.full((60, 3), 1 / 3)
    opt = optimize_weights([noise, perfect], y_decoded, n_iter=200, seed=1)
    weights = np.array(opt["weights"])
    assert weights.sum() == pytest.approx(1.0)
    assert weights[1] > 0.8
    ens = weighted_average([noise, perfect], weights)
    assert np.allclose(ens.sum(axis=1), 1.0)


def test_disagreement_identical_models():
    p = np.array([[0.7, 0.2, 0.1], [0.1, 0.8, 0.1]])
    m = disagreement_metrics([p, p.copy()])
    assert m["prediction_agreement_rate"] == 1.0
    assert m["mean_pairwise_kl"] == pytest.approx(0.0)
    std = per_row_prob_std([p, np.array([[0.1, 0.2, 0.7], [0.8, 0.1, 0.1]])])
    assert std[0] > 0.19


def test_rejection_flattens_low_confidence_and_high_disagreement():
    pred = np.array([1, -1, 0])
    proba = np.array([[0.9, 0.05, 0.05], [0.4, 0.35, 0.25], [0.34, 0.33, 0.33]])
    out = apply_rejection(pred, proba, 0.5)
    assert out.tolist() == [1, 0, 0]  # only the confident row0 survives
    out2 = apply_rejection(
        np.array([-1, -1]), proba[:2], 0.34, prob_std=np.array([0.01, 0.5]), prob_std_threshold=0.2
    )
    assert out2.tolist() == [-1, 0]


def test_rejection_selection_on_validation():
    n = 24
    meta = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-05", periods=n, freq="D", tz="UTC"),
            "symbol": "TEST",
            "next_log_ret": [0.01 if i % 2 == 0 else -0.001 for i in range(n)],
        }
    )
    # confident correct on even rows, uncertain on odd rows
    proba = np.array([[0.15, 0.05, 0.8] if i % 2 == 0 else [0.4, 0.35, 0.25] for i in range(n)])
    y_true = np.array([1 if i % 2 == 0 else -1 for i in range(n)])
    chosen = select_rejection_threshold(
        y_true,
        proba,
        meta,
        [0.34, 0.6],
        0.001,
        0.4,
        sim_fn=predictions_to_simulation,
        prob_std=np.zeros(n),
    )
    assert chosen["val_profit_factor"] is not None
    assert chosen["threshold"] >= 0.34


def test_stacking_meta_learns_probability_features():
    rng = np.random.default_rng(3)
    y_enc = rng.integers(0, 3, size=90)
    p_good = np.full((90, 3), 0.1)
    p_good[np.arange(90), y_enc] = 0.8
    p_good /= p_good.sum(axis=1, keepdims=True)
    p_noise = np.full((90, 3), 1 / 3) + rng.normal(0, 0.01, (90, 3))
    p_noise = np.clip(p_noise, 0.01, None)
    p_noise /= p_noise.sum(axis=1, keepdims=True)
    x = np.concatenate([p_noise, p_good], axis=1)
    meta_model = LogisticRegression(max_iter=1000).fit(x, y_enc)
    pred = meta_model.predict(x)
    assert (pred == y_enc).mean() > 0.8


def test_gate_reuses_phase5_rules():
    majority = {"balanced_accuracy": 0.333}
    approved, reasons = approval_gate(
        "ensemble_weighted",
        {"balanced_accuracy": 0.4},
        {"profit_factor_daily": 1.5, "total_net_return_pct": 0.02},
        majority,
    )
    assert approved and reasons == []
