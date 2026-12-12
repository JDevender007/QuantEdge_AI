"""Ensemble evaluation helpers: decoded predictions + simulation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.models.metrics import classification_metrics, simulate_signal

CLASSES = np.array([-1, 0, 1])


def predictions_to_simulation(
    meta: pd.DataFrame, y_pred_decoded: np.ndarray, cost_per_side: float
) -> dict:
    frame = meta.copy()
    frame["y_pred"] = np.asarray(y_pred_decoded)
    sim, _panel = simulate_signal(frame, cost_per_side=cost_per_side)
    return sim


def evaluate_probabilities(meta: pd.DataFrame, proba: np.ndarray, cost_per_side: float) -> dict:
    y_true = meta["y_true"].astype(int).to_numpy()
    pred = CLASSES[np.argmax(proba, axis=1)]
    metrics = classification_metrics(y_true, pred, proba, [-1, 0, 1])
    sim = predictions_to_simulation(meta, pred, cost_per_side)
    return {"classification": metrics, "simulation": sim}
