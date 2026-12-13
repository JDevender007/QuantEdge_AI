"""HIGH_VOLATILITY barrier shadow signals (Cycle 27).

Forward-validation only: when the causal market regime is
HIGH_VOLATILITY and the barrier model predicts take-profit (+1), a
shadow record is appended to a JSONL log. Shadow signals are NEVER
turned into orders — they exist to accumulate genuine forward
evidence for the one positive breakdown cell found in Cycle 25
(HIGH_VOLATILITY pooled PF 1.35), which cannot be selected on the
already-observed test set.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

SHADOW_REGIME = "HIGH_VOLATILITY"


def load_latest_barrier_model(models_dir: Path | str):
    """Latest logistic_regression barrier artifact, or (None, None)."""
    candidates = sorted(
        Path(models_dir).glob("logistic_regression_barrier_label_*.joblib"),
        key=lambda p: p.stat().st_mtime,
    )
    if not candidates:
        return None, None
    import joblib

    return joblib.load(candidates[-1]), str(candidates[-1])


def evaluate_shadow(
    model, features_row: pd.DataFrame, regime: str | None, symbol: str
) -> dict | None:
    """Return a shadow record iff regime is HIGH_VOLATILITY and the
    barrier model predicts take-profit (+1 decoded). Pure: no I/O,
    no orders."""
    if model is None or regime != SHADOW_REGIME:
        return None
    proba = np.asarray(model.predict_proba(features_row), dtype=float)
    if proba.ndim == 1:
        proba = proba.reshape(1, -1)
    classes = [int(c) for c in model.classes_]
    pred_enc = classes[int(np.argmax(proba[0]))]
    if pred_enc - 1 != 1:
        return None
    p_tp = float(proba[0][classes.index(2)]) if 2 in classes else 0.0
    return {
        "symbol": symbol,
        "regime": regime,
        "pred_decoded": 1,
        "p_tp": round(p_tp, 4),
    }


class ShadowRecorder:
    """Append-only JSONL recorder for shadow signals."""

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"timestamp": datetime.now(UTC).isoformat(), **record}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, default=str) + "\n")
