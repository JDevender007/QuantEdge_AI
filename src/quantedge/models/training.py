"""Experiment training/evaluation orchestration (Phase 5).

Discipline: fit on train only -> gate on VALIDATION -> report on untouched
test. Test metrics never influence approval, selection, or thresholds.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from quantedge.core.logging import get_logger
from quantedge.models.classifiers import BASELINE_NAMES, get_classifier, predict_proba_aligned
from quantedge.models.dataset import ExperimentData, decode, xy
from quantedge.models.metrics import classification_metrics, simulate_signal

log = get_logger(__name__)


def _meta(frame: pd.DataFrame, target: str) -> pd.DataFrame:
    return frame[["timestamp", "symbol", target, "next_log_ret"]].copy()


def _evaluate_split(model, frame: pd.DataFrame, data: ExperimentData, target: str,
                    cost_per_side: float) -> tuple[dict, dict, pd.DataFrame]:
    x, y_enc = xy(frame, data, target)
    y_pred_enc = model.predict(x)
    proba, proba_classes_enc = predict_proba_aligned(model, x)
    proba_classes_decoded = [int(c) - 1 for c in proba_classes_enc]
    y_true = decode(y_enc)
    y_pred = decode(np.asarray(y_pred_enc))
    metrics = classification_metrics(y_true, y_pred, proba, proba_classes_decoded)
    meta = _meta(frame, target)
    meta["y_pred"] = y_pred
    sim_metrics, _ = simulate_signal(meta, cost_per_side=cost_per_side)
    return metrics, sim_metrics, meta


def approval_gate(
    model_name: str, val_metrics: dict, val_sim: dict, majority_val_metrics: dict | None,
    min_profit_factor: float = 1.2,
) -> tuple[bool, list[str]]:
    """Validation-only approval gate. Baselines can never be approved."""
    reasons: list[str] = []
    if model_name in BASELINE_NAMES:
        return False, ["baseline models are never approved for paper trading"]
    if majority_val_metrics is not None and not (
        val_metrics["balanced_accuracy"] > majority_val_metrics["balanced_accuracy"]
    ):
        reasons.append("validation balanced accuracy does not beat majority baseline")
    pf = val_sim.get("profit_factor_daily")
    if pf is None or pf <= min_profit_factor:
        reasons.append(f"validation profit factor {pf} does not exceed {min_profit_factor}")
    if not (val_sim.get("total_net_return_pct", 0.0) > 0):
        reasons.append("validation cost-aware net return is not positive")
    return (len(reasons) == 0), reasons


def train_one(
    name: str,
    data: ExperimentData,
    target: str,
    random_state: int = 42,
    cost_per_side: float = 0.001,
    majority_val_metrics: dict | None = None,
    min_profit_factor: float = 1.2,
) -> tuple[object, dict]:
    """Train one model; return (fitted_model, serializable_result_dict)."""
    x_train, y_train = xy(data.splits["train"], data, target)
    model = get_classifier(name, random_state=random_state)
    model.fit(x_train, y_train)

    splits_out: dict = {}
    metas: dict[str, pd.DataFrame] = {}
    for split_name in ("train", "val", "test"):
        metrics, sim, meta = _evaluate_split(
            model, data.splits[split_name], data, target, cost_per_side
        )
        splits_out[split_name] = {"classification": metrics, "simulation": sim}
        metas[split_name] = meta
        log.info("%s %s: acc=%.3f balacc=%.3f macroF1=%.3f sim_net=%.4f",
                 name, split_name, metrics["accuracy"], metrics["balanced_accuracy"],
                 metrics["macro_f1"], sim["total_net_return_pct"])

    approved, gate_reasons = approval_gate(
        name, splits_out["val"]["classification"], splits_out["val"]["simulation"],
        majority_val_metrics, min_profit_factor=min_profit_factor,
    )
    result = {
        "model": name,
        "target": target,
        "is_baseline": name in BASELINE_NAMES,
        "gate": {"approved_for_paper": approved, "reasons": gate_reasons,
                 "based_on": "validation only"},
        "splits": splits_out,
        "n_train": int(len(data.splits["train"])),
        "n_val": int(len(data.splits["val"])),
        "n_test": int(len(data.splits["test"])),
    }
    return model, result


def save_artifact(model, model_name: str, target: str, models_dir: Path | str, run_id: str) -> dict:
    out_dir = Path(models_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{model_name}_{target}_{run_id}.joblib"
    joblib.dump(model, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"artifact_path": str(path), "artifact_sha256": digest}


def predictions_frame(meta: pd.DataFrame, target: str) -> pd.DataFrame:
    cols = ["timestamp", "symbol", target, "y_pred", "next_log_ret"]
    return meta[cols].copy()
