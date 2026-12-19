"""Cycle 26 Phase 1 - P5 meta-labeling (pre-registered).

Primary: LR direction_5 classifier; candidates = non-flat predictions.
Secondary: LR / LightGBM / CatBoost predicting whether the primary trade is
profitable after costs, trained on PURGED cross-fitted primary scores.
Thresholds are selected on validation only; test is reported.

Usage:  py -3.12 scripts/cycle26_meta_labeling.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.ensemble.probabilities import _align_proba  # noqa: E402
from quantedge.models.classifiers import get_classifier, model_classes  # noqa: E402
from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import build_experiment_data  # noqa: E402
from quantedge.research.meta_labeling import (  # noqa: E402
    cluster_bootstrap_ci,
    max_drawdown_pct,
    meta_labels,
    net_returns,
    per_date_sharpe,
    purged_date_folds,
    select_threshold,
    threshold_scan,
)
from quantedge.research.validation_stats import profit_factor  # noqa: E402

CONFIG = ROOT / "experiments" / "cycle_26" / "configs" / "p5_meta_labeling.yaml"
RESULTS = ROOT / "experiments" / "cycle_26" / "results"
PREDICTIONS = ROOT / "experiments" / "cycle_26" / "predictions"
MODELS = ROOT / "experiments" / "cycle_26" / "models"
CLASSES = [-1, 0, 1]


def _predict(model, x: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Positionally decode classes (same convention as walkforward.py)."""
    proba = _align_proba(model.predict_proba(x), model_classes(model))
    pred = np.array(CLASSES)[np.argmax(proba, axis=1)]
    ordered = np.sort(proba, axis=1)
    pmax = ordered[:, -1]
    margin = ordered[:, -1] - ordered[:, -2]
    return pred, pmax, margin


def _metrics(frame: pd.DataFrame) -> dict:
    net = frame["net_ret"]
    if frame.empty:
        return {"n_trades": 0}
    return {
        "n_trades": int(len(net)),
        "win_rate": round(float((net > 0).mean()), 4),
        "profit_factor": _round(profit_factor(net)),
        "mean_net_bps": round(float(net.mean()) * 1e4, 3),
        "total_net_pct": round(float(net.sum()) * 100, 3),
        "max_drawdown_pct": round(max_drawdown_pct(net), 3),
        "sharpe_per_date": _round(per_date_sharpe(net, frame["timestamp"])),
    }


def _round(value: float, digits: int = 4):
    return None if value is None or not np.isfinite(value) else round(float(value), digits)


def _with_ci(frame: pd.DataFrame) -> dict:
    if frame.empty:
        return {}
    return cluster_bootstrap_ci(
        frame["net_ret"], pd.to_datetime(frame["timestamp"], utc=True).dt.date
    )


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    cost = float(spec["evaluation"]["cost_per_round_trip"])
    target = spec["primary"]["target"]
    seed = int(spec["secondary"]["random_state"])
    print(f"loading panel: {len(cfg.symbols)} symbols")
    data = build_experiment_data(ROOT / "data", list(cfg.symbols), target=target, pit_index={})
    feature_cols = data.feature_columns
    train, val, test = data.splits["train"], data.splits["val"], data.splits["test"]

    # ---- 1. cross-fitted primary scores inside train (never in-sample) ----
    folds = purged_date_folds(
        train["timestamp"],
        n_splits=int(spec["primary"]["cross_fit_splits"]),
        embargo_days=int(spec["primary"]["embargo_days"]),
    )
    oof = pd.DataFrame(
        index=train.index, columns=["side", "primary_proba", "primary_margin"], dtype=float
    )
    for k, (fit_idx, apply_idx) in enumerate(folds):
        model = get_classifier(spec["primary"]["model"], random_state=seed)
        model.fit(
            train.iloc[fit_idx][feature_cols],
            train.iloc[fit_idx][target].astype(int).to_numpy() + 1,
        )
        pred, pmax, margin = _predict(model, train.iloc[apply_idx][feature_cols])
        oof.loc[train.index[apply_idx], "side"] = pred
        oof.loc[train.index[apply_idx], "primary_proba"] = pmax
        oof.loc[train.index[apply_idx], "primary_margin"] = margin
        print(f"  fold {k}: train {len(fit_idx)} -> apply {len(apply_idx)}")

    # ---- 2. primary fit on full train; candidates on every split ----
    primary = get_classifier(spec["primary"]["model"], random_state=seed)
    primary.fit(train[feature_cols], train[target].astype(int).to_numpy() + 1)
    MODELS.mkdir(parents=True, exist_ok=True)
    joblib.dump(primary, MODELS / "p5_primary_logistic_regression.joblib")

    def candidates(
        frame: pd.DataFrame,
        pred: np.ndarray | None = None,
        pmax: np.ndarray | None = None,
        margin: np.ndarray | None = None,
    ) -> pd.DataFrame:
        if pred is None:
            pred, pmax, margin = _predict(primary, frame[feature_cols])
        out = frame.copy()
        out["side"] = pred
        out["primary_proba"] = pmax
        out["primary_margin"] = margin
        out = out[(out["side"] != 0) & out["future_return_5"].notna()].copy()
        out["net_ret"] = net_returns(out["side"], out["future_return_5"], cost)
        out["meta_label"] = meta_labels(out["side"], out["future_return_5"], cost)
        return out

    # train candidates carry ONLY out-of-fold primary scores
    train_c = candidates(
        train,
        oof["side"].to_numpy(),
        oof["primary_proba"].to_numpy(),
        oof["primary_margin"].to_numpy(),
    ).dropna(subset=["side", "primary_proba"])
    train_c["side"] = train_c["side"].astype(int)
    val_c = candidates(val)
    test_c = candidates(test)
    print(f"candidates: train {len(train_c)} val {len(val_c)} test {len(test_c)}")

    meta_features = [*feature_cols, "primary_proba", "primary_margin", "side"]
    x_meta = train_c[meta_features]
    y_meta = train_c["meta_label"].astype(int)

    results: dict = {
        "pre_registration": str(CONFIG.relative_to(ROOT)),
        "cost_per_round_trip": cost,
        "primary_only": {"val": _metrics(val_c), "test": _metrics(test_c),
                         "val_ci": _with_ci(val_c), "test_ci": _with_ci(test_c)},
        "secondary": {},
    }
    thresholds = [float(t) for t in spec["thresholds"]["grid"]]
    min_retained = int(spec["thresholds"]["min_retained"])

    for name in spec["secondary"]["models"]:
        print(f"fitting secondary {name}")
        base = get_classifier(name, random_state=seed)
        calibrated = CalibratedClassifierCV(base, method="sigmoid", cv=3)
        calibrated.fit(x_meta, y_meta)
        joblib.dump(calibrated, MODELS / f"p5_secondary_{name}.joblib")
        entry: dict = {}
        for split_name, frame in (("val", val_c), ("test", test_c)):
            scored = frame.copy()
            scored["meta_proba"] = calibrated.predict_proba(scored[meta_features])[:, 1]
            keep = [
                "timestamp", "symbol", "side", "primary_proba", "primary_margin",
                "meta_proba", "future_return_5", "net_ret", "meta_label",
            ]
            scored[keep].to_parquet(
                PREDICTIONS / f"p5_{name}_{split_name}.parquet",
                engine="pyarrow",
                index=False,
            )
            entry[f"{split_name}_auc"] = _round(
                roc_auc_score(scored["meta_label"], scored["meta_proba"])
                if scored["meta_label"].nunique() == 2
                else float("nan")
            )
            entry[split_name] = {"scored": scored}
        scan = threshold_scan(
            entry["val"]["scored"]["meta_proba"],
            entry["val"]["scored"]["net_ret"],
            thresholds,
            min_trades=min_retained,
        )
        chosen = select_threshold(scan)
        entry["threshold"] = chosen
        entry["scan"] = scan.to_dict("records")
        for split_name in ("val", "test"):
            scored = entry[split_name].pop("scored")
            kept = (
                scored
                if chosen is None
                else scored[scored["meta_proba"] >= chosen]
            )
            entry[split_name] = {
                "retained": _metrics(kept),
                "retained_ci": _with_ci(kept),
                "rejected": _metrics(scored[~scored.index.isin(kept.index)]),
            }
        results["secondary"][name] = entry
        print(
            f"  {name}: val AUC {entry['val_auc']} threshold {chosen} | "
            f"val mean {entry['val']['retained'].get('mean_net_bps')} bps "
            f"vs primary {results['primary_only']['val']['mean_net_bps']}"
        )

    # ---- 3. pre-registered decisions ----
    pval, ptest = results["primary_only"]["val"], results["primary_only"]["test"]
    stop = all(
        (e["val_auc"] or 0) <= 0.5 for e in results["secondary"].values()
    )
    for entry in results["secondary"].values():
        v, t = entry["val"]["retained"], entry["test"]["retained"]
        useful = (
            v.get("n_trades", 0) > 0
            and v.get("mean_net_bps", -1e9) > pval["mean_net_bps"]
            and v.get("profit_factor", 0) > pval["profit_factor"]
            and t.get("profit_factor", 0) >= ptest["profit_factor"]
        )
        entry["verdict"] = "USEFUL" if useful else "KILL"
    results["status"] = "STOPPED_NO_PRIMARY_INFORMATION" if stop else "EVALUATED"
    results["note"] = (
        "threshold selected on validation only; test reported untouched"
    )

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "p5_meta_labeling.json").write_text(
        json.dumps(results, indent=2, default=str), encoding="utf-8"
    )
    (ROOT / "P5_META_LABELING.md").write_text(
        render_markdown(results), encoding="utf-8"
    )
    print(f"status: {results['status']}")
    print(f"written: {RESULTS / 'p5_meta_labeling.json'} and P5_META_LABELING.md")
    return 0


def render_markdown(results: dict) -> str:
    p = results["primary_only"]
    lines = [
        "# P5 - Meta-Labeling (Cycle 26, Phase 1)",
        "",
        f"Pre-registration: `{results['pre_registration']}`. Cost per round trip "
        f"{results['cost_per_round_trip'] * 1e4:.1f} bps. Thresholds are selected on "
        "validation only; test is reported untouched.",
        "",
        "## Primary only (all non-flat candidates)",
        "",
        "| Split | Trades | Win rate | PF | Mean net | Total net | Max DD | Sharpe/date |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for split in ("val", "test"):
        m = p[split]
        lines.append(
            f"| {split} | {m['n_trades']} | {m['win_rate']} | {m['profit_factor']} | "
            f"{m['mean_net_bps']} bps | {m['total_net_pct']}% | {m['max_drawdown_pct']}% | "
            f"{m['sharpe_per_date']} |"
        )
    lines += [
        "",
        "## Secondary (meta-labeled) at the validation-selected threshold",
        "",
        "| Model | Val AUC | Threshold | Retained (val) | Val mean | Val PF | "
        "Rejected mean | Test retained | Test mean | Test PF | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, e in results["secondary"].items():
        v, t = e["val"]["retained"], e["test"]["retained"]
        rej = e["val"]["rejected"]
        lines.append(
            f"| {name} | {e['val_auc']} | {e['threshold']} | {v.get('n_trades')} | "
            f"{v.get('mean_net_bps')} bps | {v.get('profit_factor')} | "
            f"{rej.get('mean_net_bps')} bps | {t.get('n_trades')} | "
            f"{t.get('mean_net_bps')} bps | {t.get('profit_factor')} | {e['verdict']} |"
        )
    lines += [
        "",
        f"**Status: {results['status']}.**",
        "",
        "Decision rule: USEFUL only if val mean net and val PF both beat the primary-only "
        "figures AND test PF does not regress. A statistically significant improvement "
        "would still have to clear the 37.8 bps cost floor to be a profitable strategy.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
