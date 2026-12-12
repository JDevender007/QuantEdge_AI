"""Model disagreement, uncertainty, and rejection (Phase 8)."""

from __future__ import annotations

import numpy as np

CLASSES = np.array([-1, 0, 1])


def entropy(proba: np.ndarray) -> np.ndarray:
    p = np.clip(proba, 1e-15, 1.0)
    return -np.sum(p * np.log(p), axis=1)


def disagreement_metrics(probas: list[np.ndarray]) -> dict:
    """Agreement/disagreement across base model probability sets."""
    if len(probas) < 2:
        return {
            "n_models": len(probas),
            "prediction_agreement_rate": 1.0,
            "mean_pairwise_kl": 0.0,
            "mean_prob_std": 0.0,
        }
    preds = np.stack([np.argmax(p, axis=1) for p in probas])
    agree = (preds == preds[0]).all(axis=0).mean() if len(preds) else 1.0
    stacked = np.stack(probas)
    prob_std = stacked.std(axis=0).mean()
    kls = []
    for i in range(len(probas)):
        for j in range(i + 1, len(probas)):
            p = np.clip(probas[i], 1e-15, 1.0)
            q = np.clip(probas[j], 1e-15, 1.0)
            kls.append(float(np.mean(np.sum(p * (np.log(p) - np.log(q)), axis=1))))
    return {
        "n_models": int(len(probas)),
        "prediction_agreement_rate": float(agree),
        "mean_pairwise_kl": float(np.mean(kls)) if kls else 0.0,
        "mean_prob_std": float(prob_std),
    }


def per_row_prob_std(probas: list[np.ndarray]) -> np.ndarray:
    """Mean per-class std across models, per row (disagreement score)."""
    stacked = np.stack(probas)
    return stacked.std(axis=0).mean(axis=1)


def apply_rejection(
    y_pred_decoded: np.ndarray,
    ensemble_proba: np.ndarray,
    confidence_threshold: float,
    prob_std: np.ndarray | None = None,
    prob_std_threshold: float = float("inf"),
) -> np.ndarray:
    """Reject (flatten to neutral 0) rows with low confidence OR high
    cross-model disagreement (per-row probability std above threshold)."""
    conf = ensemble_proba.max(axis=1)
    out = np.asarray(y_pred_decoded).copy()
    reject = conf < confidence_threshold
    if prob_std is not None:
        reject = reject | (np.asarray(prob_std) > prob_std_threshold)
    out[reject] = 0
    return out


def select_rejection_threshold(
    y_true,
    ensemble_proba,
    meta,
    thresholds,
    cost_per_side,
    min_coverage,
    sim_fn,
    prob_std=None,
):
    """Pick (confidence, disagreement) rejection thresholds maximizing
    VALIDATION sim profit factor among candidates retaining
    >= min_coverage of val rows. Disagreement candidates are val
    prob-std quantiles (0.5/0.75/0.9) plus inf (= no disagreement rule).
    Falls back to no rejection when nothing qualifies."""
    from quantedge.ensemble.evaluation import predictions_to_simulation

    best = {
        "threshold": 0.0,
        "prob_std_threshold": None,
        "coverage": 1.0,
        "val_profit_factor": None,
        "val_net_return": None,
    }
    pred_all = CLASSES[np.argmax(ensemble_proba, axis=1)]
    conf = ensemble_proba.max(axis=1)
    if prob_std is not None:
        std_candidates = [float(np.quantile(prob_std, q)) for q in (0.5, 0.75, 0.9)]
        std_candidates.append(float("inf"))
    else:
        std_candidates = [float("inf")]
    for thr in thresholds:
        for std_thr in std_candidates:
            reject = conf < float(thr)
            if prob_std is not None:
                reject = reject | (np.asarray(prob_std) > std_thr)
            coverage = float(np.mean(~reject))
            if coverage < min_coverage:
                continue
            kept_pred = apply_rejection(
                pred_all,
                ensemble_proba,
                float(thr),
                prob_std=prob_std,
                prob_std_threshold=std_thr,
            )
            sim = predictions_to_simulation(meta, kept_pred, cost_per_side)
            pf = sim["profit_factor_daily"]
            if pf is None:
                continue
            if best["val_profit_factor"] is None or pf > best["val_profit_factor"]:
                best = {
                    "threshold": float(thr),
                    "prob_std_threshold": (None if std_thr == float("inf") else float(std_thr)),
                    "coverage": coverage,
                    "val_profit_factor": float(pf),
                    "val_net_return": float(sim["total_net_return_pct"]),
                }
    return best
