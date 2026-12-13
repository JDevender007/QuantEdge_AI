"""Faithful barrier-hold event simulation diagnostic (cycle 15).

The shared ML simulation (daily-rebalanced 1-bar hold) does not match
triple-barrier semantics. This script trains the barrier_label model
(Logistic Regression, cycle 14's strongest classifier) and evaluates it
with the prototype event simulator: signal at bar close when the model
predicts take-profit (+1), entry next bar open, exit at +5% target,
-3% stop, or 20-bar timeout — exactly the label definition. No
trailing stop. Costs: 25 bps/side base case (delivery all-in), plus a
gross (0 bps) sensitivity. Validation split is the gate; test reported.
Research diagnostic only — generates no orders.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.core.config import default_config_dir
from quantedge.data.universe_history import load_membership_index
from quantedge.features.feature_pipeline import FEATURE_REGISTRY
from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS
from quantedge.models.classifiers import get_classifier, predict_proba_aligned
from quantedge.models.dataset import decode, load_panel, prepare_splits, xy
from quantedge.strategies.base import Signal
from quantedge.strategies.evaluation import simulate_daily_trades, trade_metrics

TARGET = "barrier_label"
TP_PCT = 0.05
SL_PCT = 0.03
MAX_HOLD = 20


def _signals_for_split(
    model, panel: pd.DataFrame, data, split_name: str, min_proba: float = 0.0
) -> dict[str, list[Signal]]:
    frame = data.splits[split_name]
    _x, _y = xy(frame, data, TARGET)
    proba, classes_enc = predict_proba_aligned(model, frame[data.feature_columns])
    classes_dec = [int(c) - 1 for c in classes_enc]
    proba_pos = proba[:, classes_dec.index(1)] if 1 in classes_dec else np.zeros(len(frame))
    pred_dec = np.asarray(classes_dec)[np.argmax(proba, axis=1)]

    panel_sorted = panel.sort_values(["symbol", "timestamp"], kind="stable")
    index_maps: dict[str, dict] = {}
    for symbol, grp in panel_sorted.groupby("symbol", sort=False):
        index_maps[symbol] = {ts: i for i, ts in enumerate(pd.to_datetime(grp["timestamp"]))}
    by_symbol_pos = index_maps

    signals: dict[str, list[Signal]] = {}
    frame = frame.copy()
    frame["pred"] = pred_dec
    frame["proba_pos"] = proba_pos
    for row in frame.itertuples():
        if int(row.pred) != 1 or float(row.proba_pos) < min_proba:
            continue
        idx = by_symbol_pos.get(row.symbol, {}).get(pd.Timestamp(row.timestamp))
        if idx is None:
            continue
        close = float(row.close)
        signals.setdefault(row.symbol, []).append(
            Signal(
                strategy_id="barrier_logreg",
                symbol=row.symbol,
                timestamp=row.timestamp,
                direction=1,
                entry_ref=close,
                stop_ref=close * (1.0 - SL_PCT),
                target_ref=close * (1.0 + TP_PCT),
                expected_holding_bars=MAX_HOLD,
                estimated_risk_pct=SL_PCT,
                expected_return_pct=TP_PCT,
                confidence=float(row.proba_pos),
                model_version="barrier_diagnostic_v1",
                bar_index=int(idx),
            )
        )
    return signals


def run(data_dir: Path, config_dir: Path, cost_per_side: float, min_proba: float = 0.0) -> dict:
    symbols = sorted(load_membership_index(config_dir / "universe_history.csv").keys())
    panel, _ = load_panel(data_dir, symbols)
    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
    data = prepare_splits(panel, TARGET, feature_columns)

    model = get_classifier("logistic_regression", random_state=42)
    x_train, y_train = xy(data.splits["train"], data, TARGET)
    model.fit(x_train, y_train)

    panel_sorted = panel.sort_values(["symbol", "timestamp"], kind="stable")
    bars_by_symbol = {
        symbol: grp.reset_index(drop=True)
        for symbol, grp in panel_sorted.groupby("symbol", sort=False)
    }

    out: dict = {
        "cost_per_side_pct": cost_per_side,
        "min_proba": min_proba,
        "splits": {},
    }
    for split_name in ("val", "test"):
        signals_by_symbol = _signals_for_split(model, panel, data, split_name, min_proba)
        all_trades: list[dict] = []
        n_signals = 0
        for symbol, sigs in signals_by_symbol.items():
            n_signals += len(sigs)
            trades = simulate_daily_trades(
                bars_by_symbol[symbol],
                sigs,
                cost_per_side=cost_per_side,
                trailing_start_r=None,
            )
            all_trades.extend(trades)
        metrics = trade_metrics(all_trades)
        # label precision among raw signals in this split
        frame = data.splits[split_name]
        _x, y_enc = xy(frame, data, TARGET)
        _proba, classes_enc = predict_proba_aligned(model, frame[data.feature_columns])
        pred_dec = decode(np.asarray([int(c) for c in classes_enc])[np.argmax(_proba, axis=1)])
        fired = frame.assign(pred=pred_dec)
        fired = fired[fired["pred"] == 1]
        realized_tp = float((fired[TARGET] == 1).mean()) if len(fired) else None
        out["splits"][split_name] = {
            "raw_signals": int(n_signals),
            "trades_executed": int(len(all_trades)),
            "signal_label_precision_pct": round(realized_tp, 4)
            if realized_tp is not None
            else None,
            **metrics,
        }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=None)
    parser.add_argument("--cost-bps", type=float, default=25.0, help="per side")
    parser.add_argument(
        "--min-proba",
        type=float,
        default=0.0,
        help="minimum P(take-profit) to fire a signal (0 = argmax only)",
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    config_dir = args.config_dir or default_config_dir()
    result = run(args.data_dir, config_dir, args.cost_bps / 10_000.0, min_proba=args.min_proba)
    print(json.dumps(result, indent=2, default=str))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
