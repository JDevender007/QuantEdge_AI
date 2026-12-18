"""Walk-forward ML evaluation with validation-only hyperparameter selection.

Protocol (no test leakage):
 1. Small pre-registered grids are scored on an INNER validation slice
    (the last part of the pre-fold history) only. Winners are frozen
    before any fold runs.
 2. Expanding-window folds over the last 40% of the GLOBAL calendar:
    fold k trains on rows whose label windows end (with a 35-day purge
    buffer > the 20-bar max label horizon) before the fold starts,
    then predicts that calendar segment exactly once for all symbols.
 3. Pooled out-of-fold predictions form ONE genuine calendar portfolio
    simulation (all symbols share the same clock), plus per-fold metrics.

Earlier per-symbol-quantile folds mixed calendar eras into the pooled
simulation, which is not a tradable portfolio - that design was
replaced by the global-calendar folds here.
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss

from quantedge.ensemble.probabilities import _align_proba
from quantedge.features.feature_pipeline import FEATURE_REGISTRY
from quantedge.labels.config import SplitConfig
from quantedge.models.classifiers import get_classifier, model_classes
from quantedge.models.dataset import load_panel
from quantedge.models.metrics import classification_metrics, simulate_signal

CLASSES = [-1, 0, 1]
PURGE_DAYS = 35  # > 20 trading bars of max label horizon, in calendar days

# Small pre-registered grids (scored on inner-validation log-loss only).
GRIDS: dict[str, list[dict]] = {
    "logistic_regression": [{"C": c} for c in (0.01, 0.1, 1.0, 10.0)],
    "lightgbm": [
        {"learning_rate": lr, "num_leaves": leaves}
        for lr, leaves in itertools.product((0.03, 0.05), (15, 31))
    ],
}


def _load_feature_panel(
    data_dir, symbols, target, frequency, market_features=None, extra_feature_columns=None,
    pit_index="auto",
):
    panel, _ = load_panel(
        data_dir, symbols, frequency=frequency, split_config=SplitConfig(),
        pit_index=pit_index, market_features=market_features,
    )
    panel = panel[panel[target].notna()].copy()
    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS

    feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
    feature_columns += [c for c in (extra_feature_columns or []) if c in panel.columns]
    return panel, feature_columns


def _date_quantile(panel: pd.DataFrame, frac: float):
    dates = np.sort(pd.to_datetime(panel["timestamp"], utc=True).unique())
    idx = min(int(frac * len(dates)), len(dates) - 1)
    return pd.Timestamp(dates[idx])


def select_hyperparams(data_dir, symbols, target="direction_5", frequency="1d",
                       random_state=42, inner_until_frac: float = 0.6) -> dict:
    """Inner-split hyperparameter selection on pre-fold data only.

    Inner train = rows up to the inner_until_frac date quantile minus
    purge buffer; inner val = the following slice up to the quantile.
    No fold-test row (all after the 0.6 quantile) is ever scored here.
    """
    panel, feature_columns = _load_feature_panel(data_dir, symbols, target, frequency)
    cutoff = _date_quantile(panel, inner_until_frac)
    inner_start = _date_quantile(panel, inner_until_frac - 0.12)
    train_df = panel[panel["timestamp"] <= cutoff - pd.Timedelta(days=PURGE_DAYS)]
    val_df = panel[(panel["timestamp"] > inner_start) & (panel["timestamp"] <= cutoff)]
    if train_df.empty or val_df.empty:
        raise ValueError("inner split for hyperparameter selection is empty")
    chosen: dict[str, dict] = {}
    for name, grid in GRIDS.items():
        best_params, best_ll = {}, float("inf")
        for params in grid:
            model = get_classifier(name, random_state=random_state, params=params)
            model.fit(train_df[feature_columns], train_df[target].astype(int).to_numpy() + 1)
            proba = _align_proba(model.predict_proba(val_df[feature_columns]), model_classes(model))
            ll = float(log_loss(val_df[target].astype(int).to_numpy(), proba, labels=CLASSES))
            if ll < best_ll:
                best_ll, best_params = ll, dict(params)
        chosen[name] = {"params": best_params, "inner_val_log_loss": best_ll,
                        "inner_train_rows": int(len(train_df)), "inner_val_rows": int(len(val_df))}
    return chosen


def run_walk_forward(
    data_dir,
    symbols: list[str],
    model_names: tuple[str, ...] = ("logistic_regression", "lightgbm"),
    target: str = "direction_5",
    frequency: str = "1d",
    n_folds: int = 4,
    random_state: int = 42,
    cost_per_side: float = 0.001,
    chosen_params: dict | None = None,
    market_features=None,
    extra_feature_columns: list[str] | None = None,
    pit_index="auto",
) -> dict:
    panel, feature_columns = _load_feature_panel(
        data_dir, symbols, target, frequency, market_features=market_features,
        extra_feature_columns=extra_feature_columns, pit_index=pit_index,
    )
    chosen_params = chosen_params or {}
    unique_dates = np.sort(pd.to_datetime(panel["timestamp"], utc=True).unique())
    edges = [pd.Timestamp(unique_dates[min(int(q * len(unique_dates)), len(unique_dates) - 1)])
             for q in np.linspace(0.6, 1.0, n_folds + 1)]
    edges[-1] = pd.Timestamp(unique_dates[-1]) + pd.Timedelta(days=1)

    results: dict[str, dict] = {}
    for name in model_names:
        params = (chosen_params.get(name) or {}).get("params", {})
        oof_rows: list[pd.DataFrame] = []
        fold_summaries = []
        for f in range(n_folds):
            fold_start, fold_end = edges[f], edges[f + 1]
            train_df = panel[panel["timestamp"] <= fold_start - pd.Timedelta(days=PURGE_DAYS)]
            test_df = panel[(panel["timestamp"] >= fold_start) & (panel["timestamp"] < fold_end)]
            if train_df.empty or test_df.empty:
                continue
            model = get_classifier(name, random_state=random_state, params=params)
            model.fit(train_df[feature_columns], train_df[target].astype(int).to_numpy() + 1)
            proba = _align_proba(
                model.predict_proba(test_df[feature_columns]), model_classes(model)
            )
            pred = np.array(CLASSES)[np.argmax(proba, axis=1)]
            metrics = classification_metrics(
                test_df[target].astype(int).to_numpy(), pred, proba, CLASSES
            )
            meta = test_df[["timestamp", "symbol", target, "next_log_ret"]].copy()
            meta["y_pred"] = pred
            sim, _ = simulate_signal(meta, cost_per_side=cost_per_side)
            fold_summaries.append({
                "fold": f, "start": str(fold_start), "end": str(fold_end),
                "n_train": int(len(train_df)), "n_test": int(len(test_df)),
                "balanced_accuracy": metrics["balanced_accuracy"],
                "macro_f1": metrics["macro_f1"],
                "sim_net_return_pct": sim["total_net_return_pct"],
                "sim_profit_factor": sim["profit_factor_daily"],
                "benchmark_total_return_pct": sim.get("benchmark_total_return_pct"),
            })
            oof = meta.copy()
            for j, cls in enumerate(CLASSES):
                oof[f"p_{cls}"] = proba[:, j]
            oof_rows.append(oof)
        if oof_rows:
            pooled = pd.concat(oof_rows, ignore_index=True)
            proba_all = pooled[[f"p_{c}" for c in CLASSES]].to_numpy(dtype=float)
            pooled_metrics = classification_metrics(
                pooled[target].astype(int).to_numpy(),
                pooled["y_pred"].to_numpy(),
                proba_all,
                CLASSES,
            )
            sim_all, _ = simulate_signal(
                pooled[["timestamp", "symbol", "next_log_ret", "y_pred"]],
                cost_per_side=cost_per_side,
            )
            results[name] = {
                "params": params,
                "folds": fold_summaries,
                "pooled_oof": {
                    "classification": pooled_metrics,
                    "simulation": sim_all,
                    "n": int(len(pooled)),
                },
            }
    return {"status": "ok", "target": target, "n_folds": n_folds, "results": results,
            "protocol": "global calendar folds, 35d purge buffer, inner-split hyperparams"}
