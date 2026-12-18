"""Classification metrics and cost-aware signal simulation (Phase 5).

Simulation convention (documented proxy, Phase 10 engine will replace it):
position decided at bar t (from predicted direction) earns the next-bar
log return; position changes are charged `cost_per_side` per unit change
(entry 0->1 costs one side, exit back to 0 costs one side: full round
trip = 2 x per-side). Panel return each date = mean across symbols.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_fscore_support,
)

CLASSES = [-1, 0, 1]


def classification_metrics(
    y_true: np.ndarray, y_pred: np.ndarray, y_proba: np.ndarray | None = None,
    proba_classes: list[int] | None = None,
) -> dict:
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    out: dict = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=CLASSES).tolist(),
        "n": int(len(y_true)),
    }
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=CLASSES, zero_division=0
    )
    out["per_class"] = {
        str(c): {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(s)}
        for c, p, r, f, s in zip(CLASSES, precision, recall, f1, support, strict=True)
    }
    if y_proba is not None and proba_classes is not None:
        aligned = np.zeros((len(y_true), len(CLASSES)))
        for j, c in enumerate(proba_classes):
            if c in CLASSES:
                aligned[:, CLASSES.index(c)] = y_proba[:, j]
        aligned = np.clip(aligned, 1e-15, 1.0)
        aligned = aligned / aligned.sum(axis=1, keepdims=True)
        try:
            out["log_loss"] = float(log_loss(y_true, aligned, labels=CLASSES))
        except ValueError:
            out["log_loss"] = None
    else:
        out["log_loss"] = None
    return out


def simulate_signal(
    meta: pd.DataFrame, cost_per_side: float = 0.001
) -> tuple[dict, pd.DataFrame]:
    """meta columns: timestamp, symbol, y_pred (-1/0/1), next_log_ret.

    Returns (metrics, panel_daily_df). Rows with NaN next_log_ret (last
    bar of each symbol) are excluded from return accounting.
    """
    work = meta.copy()
    work = work[work["next_log_ret"].notna()].sort_values(["symbol", "timestamp"], kind="stable")
    work["position"] = work["y_pred"].astype(float).clip(-1, 1)
    work["prev_position"] = work.groupby("symbol")["position"].shift(1).fillna(0.0)
    work["turnover"] = (work["position"] - work["prev_position"]).abs()
    work["cost"] = work["turnover"] * cost_per_side
    work["gross_ret"] = work["position"] * work["next_log_ret"]
    work["net_ret"] = work["gross_ret"] - work["cost"]

    panel = (
        work.groupby("timestamp")
        .agg(net_ret=("net_ret", "mean"), gross_ret=("gross_ret", "mean"),
             cost=("cost", "mean"), bench_ret=("next_log_ret", "mean"))
        .reset_index()
        .sort_values("timestamp")
    )
    panel["cum_net"] = (1.0 + panel["net_ret"]).cumprod()
    panel["cum_bench"] = (1.0 + panel["bench_ret"]).cumprod()
    running_max = panel["cum_net"].cummax()
    drawdown = panel["cum_net"] / running_max - 1.0

    pos_days = panel["net_ret"][panel["net_ret"] != 0]
    gains = panel.loc[panel["net_ret"] > 0, "net_ret"].sum()
    losses = panel.loc[panel["net_ret"] < 0, "net_ret"].sum()
    metrics = {
        "days": int(len(panel)),
        "total_net_return_pct": float(panel["cum_net"].iloc[-1] - 1.0) if len(panel) else 0.0,
        "total_gross_return_pct": (
            float((1.0 + panel["gross_ret"]).prod() - 1.0) if len(panel) else 0.0
        ),
        "benchmark_total_return_pct": (
            float(panel["cum_bench"].iloc[-1] - 1.0) if len(panel) else 0.0
        ),
        "total_cost_pct": float(panel["cost"].sum()),
        "profit_factor_daily": float(gains / abs(losses)) if losses < 0 else None,
        "win_rate_active_days": float((pos_days > 0).mean()) if len(pos_days) else 0.0,
        "max_drawdown_pct": float(drawdown.min()) if len(panel) else 0.0,
        "position_changes": int(work["turnover"].gt(0).sum()),
        "cost_per_side_pct": float(cost_per_side),
    }
    return metrics, panel
