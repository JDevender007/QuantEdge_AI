"""Probability calibration: temperature scaling + calibration metrics.

Temperature is fitted on VALIDATION probabilities only (1 parameter,
grid-searched to minimize multiclass log-loss). Temperature >0 scaling
preserves argmax predictions while fixing over/under-confidence.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import log_loss

CLASSES = [-1, 0, 1]


def apply_temperature(proba: np.ndarray, temperature: float) -> np.ndarray:
    if temperature <= 0:
        raise ValueError("temperature must be > 0")
    logits = np.log(np.clip(proba, 1e-15, 1.0)) / temperature
    logits = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    return exp / exp.sum(axis=1, keepdims=True)


def fit_temperature(proba: np.ndarray, y_true: np.ndarray, grid) -> dict:
    best_t, best_ll = 1.0, float("inf")
    losses = {}
    for t in grid:
        ll = float(log_loss(y_true, apply_temperature(proba, float(t)), labels=CLASSES))
        losses[float(t)] = ll
        if ll < best_ll:
            best_ll, best_t = ll, float(t)
    return {"temperature": best_t, "val_log_loss": best_ll, "grid_log_loss": losses}


def expected_calibration_error(proba: np.ndarray, y_true: np.ndarray, n_bins: int = 10) -> float:
    """Top-label ECE: bin by max predicted probability."""
    conf = proba.max(axis=1)
    pred = np.array(CLASSES)[np.argmax(proba, axis=1)]
    correct = (pred == y_true).astype(float)
    ece = 0.0
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    for b in range(n_bins):
        mask = (
            (conf > edges[b]) & (conf <= edges[b + 1])
            if b
            else (conf >= edges[b]) & (conf <= edges[b + 1])
        )
        if mask.sum() == 0:
            continue
        ece += (mask.sum() / len(conf)) * abs(
            float(correct[mask].mean()) - float(conf[mask].mean())
        )
    return float(ece)


def brier_multiclass(proba: np.ndarray, y_true: np.ndarray) -> float:
    onehot = np.zeros_like(proba)
    for j, cls in enumerate(CLASSES):
        onehot[y_true == cls, j] = 1.0
    return float(np.mean(np.sum((proba - onehot) ** 2, axis=1)))
