"""Cycle 26: probability calibration for the barrier model.

Protocol: barrier LogReg fitted on the first ~80% of the train split
(last 20 fit rows/symbol purged); Platt (sigmoid) and isotonic
calibrators fitted with cv='prefit' on the disjoint later calibration
slice. Raw vs calibrated variants are compared on untouched
validation/test: log-loss, balanced accuracy, ECE for P(take-profit),
and faithful barrier event-simulation economics (net 25 bps/side),
including an EV-gate retest using calibrated probabilities.
Research diagnostic only — generates no orders.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss

from quantedge.core.config import default_config_dir
from quantedge.data.universe_history import load_membership_index
from quantedge.features.feature_pipeline import FEATURE_REGISTRY
from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS
from quantedge.models.classifiers import get_classifier, predict_proba_aligned
from quantedge.models.dataset import decode, load_panel, prepare_splits, xy
from quantedge.research.calibration import (
    MulticlassCalibrator,
    expected_calibration_error,
    time_split_fit_cal,
)
from quantedge.research.filters import passes_ev_filter
from quantedge.strategies.base import Signal
from quantedge.strategies.evaluation import simulate_daily_trades, trade_metrics

TARGET = "barrier_label"
TP_PCT, SL_PCT, MAX_HOLD = 0.05, 0.03, 20


def _event_sim(
    proba: np.ndarray,
    classes_dec: list[int],
    frame: pd.DataFrame,
    bars_by_symbol: dict,
    index_maps: dict,
    cost_per_side: float,
    ev_filter: bool = False,
) -> dict:
    pred = np.asarray(classes_dec)[np.argmax(proba, axis=1)]
    p_tp = proba[:, classes_dec.index(1)] if 1 in classes_dec else np.zeros(len(frame))
    p_sl = proba[:, classes_dec.index(-1)] if -1 in classes_dec else np.zeros(len(frame))
    signals: dict[str, list[Signal]] = {}
    f = frame.reset_index(drop=True)
    for j, row in enumerate(f.itertuples()):
        if int(pred[j]) != 1:
            continue
        if ev_filter and not passes_ev_filter(
            float(p_tp[j]), float(p_sl[j]), TP_PCT, SL_PCT, 2 * cost_per_side, 0.0
        ):
            continue
        idx = index_maps.get(row.symbol, {}).get(pd.Timestamp(row.timestamp))
        if idx is None:
            continue
        close = float(row.close)
        signals.setdefault(row.symbol, []).append(
            Signal(
                strategy_id="cycle26_barrier",
                symbol=row.symbol,
                timestamp=row.timestamp,
                direction=1,
                entry_ref=close,
                stop_ref=close * (1.0 - SL_PCT),
                target_ref=close * (1.0 + TP_PCT),
                expected_holding_bars=MAX_HOLD,
                estimated_risk_pct=SL_PCT,
                expected_return_pct=TP_PCT,
                confidence=float(p_tp[j]),
                model_version="cycle26_v1",
                bar_index=int(idx),
            )
        )
    trades: list[dict] = []
    for symbol, sigs in signals.items():
        trades.extend(
            simulate_daily_trades(
                bars_by_symbol[symbol],
                sigs,
                cost_per_side=cost_per_side,
                trailing_start_r=None,
            )
        )
    m = trade_metrics(trades)
    return {
        "signals": int(sum(len(v) for v in signals.values())),
        "trades": int(len(trades)),
        "profit_factor": m["profit_factor"],
        "expectancy_bps": round(float(m["expectancy"]) * 10000, 1)
        if m["expectancy"] is not None
        else None,
        "win_rate": m["win_rate"],
    }


def run(data_dir: Path, config_dir: Path, cost_bps: float) -> dict:
    symbols = sorted(load_membership_index(config_dir / "universe_history.csv").keys())
    panel, _ = load_panel(data_dir, symbols)
    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
    data = prepare_splits(panel, TARGET, feature_columns)

    fit_df, cal_df = time_split_fit_cal(data.splits["train"], cal_frac=0.2, purge_bars=20)
    fitter = get_classifier("logistic_regression", random_state=42)
    x_fit, y_fit = xy(fit_df, data, TARGET)
    fitter.fit(x_fit, y_fit)
    x_cal, y_cal = xy(cal_df, data, TARGET)

    proba_cal, _classes_cal = predict_proba_aligned(fitter, x_cal)
    variants: dict[str, object] = {"raw": None}
    for method in ("sigmoid", "isotonic"):
        calibrator = MulticlassCalibrator(method).fit(proba_cal, y_cal)
        variants[method] = calibrator

    panel_sorted = panel.sort_values(["symbol", "timestamp"], kind="stable")
    bars_by_symbol = {
        s: g.reset_index(drop=True) for s, g in panel_sorted.groupby("symbol", sort=False)
    }
    index_maps = {
        s: {ts: i for i, ts in enumerate(pd.to_datetime(g["timestamp"]))}
        for s, g in bars_by_symbol.items()
    }

    out: dict = {
        "cost_bps_per_side": cost_bps,
        "fit_rows": int(len(fit_df)),
        "cal_rows": int(len(cal_df)),
        "splits": {},
    }
    cost_per_side = cost_bps / 10_000.0
    for split_name in ("val", "test"):
        frame = data.splits[split_name]
        _x, y_enc = xy(frame, data, TARGET)
        y_true_dec = decode(y_enc)
        split_out: dict = {}
        for vname, calibrator in variants.items():
            proba_raw, classes_enc = predict_proba_aligned(fitter, frame[data.feature_columns])
            proba = proba_raw if calibrator is None else calibrator.predict_proba(proba_raw)
            classes_dec = [int(c) - 1 for c in classes_enc]
            pred = np.asarray(classes_dec)[np.argmax(proba, axis=1)]
            p_tp = proba[:, classes_dec.index(1)] if 1 in classes_dec else np.zeros(len(frame))
            from sklearn.metrics import balanced_accuracy_score

            entry = {
                "log_loss": round(float(log_loss(y_enc, proba, labels=[0, 1, 2])), 4),
                "balanced_accuracy": round(float(balanced_accuracy_score(y_true_dec, pred)), 4),
                "ece_p_tp": round(
                    float(expected_calibration_error((y_true_dec == 1).astype(float), p_tp)),
                    4,
                ),
                "event_net": _event_sim(
                    proba, classes_dec, frame, bars_by_symbol, index_maps, cost_per_side
                ),
            }
            if vname != "raw":
                entry["event_net_ev_filtered"] = _event_sim(
                    proba,
                    classes_dec,
                    frame,
                    bars_by_symbol,
                    index_maps,
                    cost_per_side,
                    ev_filter=True,
                )
            split_out[vname] = entry
        out["splits"][split_name] = split_out
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=None)
    parser.add_argument("--cost-bps", type=float, default=25.0)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    config_dir = args.config_dir or default_config_dir()
    result = run(args.data_dir, config_dir, args.cost_bps)
    print(json.dumps(result, indent=2, default=str))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
