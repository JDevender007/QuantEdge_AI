"""Cycle 25 barrier-signal filter experiments (one mode per run).

Trains the barrier_label Logistic Regression once per invocation and
evaluates a predeclared signal filter in the faithful barrier event
simulator (+5%/-3%/20-bar timeout, next-open entry, one position per
symbol) at 25 bps/side delivery costs. Validation selects; test is
reported. Writes JSON to experiments/cycle25/<mode>.json. Research
diagnostic only — generates no orders.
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
from quantedge.models.dataset import load_panel, prepare_splits, xy
from quantedge.research.filters import (
    cross_section_median,
    market_breadth,
    passes_ev_filter,
    passes_margin_filter,
    trailing_median_turnover,
)
from quantedge.strategies.base import Signal
from quantedge.strategies.evaluation import simulate_daily_trades, trade_metrics

TARGET = "barrier_label"
TP_PCT, SL_PCT, MAX_HOLD = 0.05, 0.03, 20
MODES = ("baseline", "regime", "breadth", "liquidity", "cost_ev", "uncertainty")


def _load_context(data_dir: Path, config_dir: Path):
    index = load_membership_index(config_dir / "universe_history.csv")
    symbols = sorted(index)
    panel, _ = load_panel(data_dir, symbols)
    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
    data = prepare_splits(panel, TARGET, feature_columns)

    model = get_classifier("logistic_regression", random_state=42)
    x_train, y_train = xy(data.splits["train"], data, TARGET)
    model.fit(x_train, y_train)

    panel_sorted = panel.sort_values(["symbol", "timestamp"], kind="stable")
    bars_by_symbol = {
        s: g.reset_index(drop=True) for s, g in panel_sorted.groupby("symbol", sort=False)
    }
    index_maps = {
        s: {ts: i for i, ts in enumerate(pd.to_datetime(g["timestamp"]))}
        for s, g in bars_by_symbol.items()
    }

    regimes = pd.read_parquet(
        data_dir / "regimes" / "benchmark_regimes_v1.parquet", engine="pyarrow"
    )
    regime_map = {
        pd.Timestamp(ts): label
        for ts, label in zip(regimes["timestamp"], regimes["regime_rule"], strict=True)
    }
    breadth = market_breadth(panel, index)
    breadth_map = {pd.Timestamp(ts): float(v) for ts, v in breadth.items()}

    turnover_by_symbol = {
        s: trailing_median_turnover(g["close"], g["volume"]) for s, g in bars_by_symbol.items()
    }
    # align turnover onto each symbol frame by position
    turnover_maps: dict[str, dict] = {}
    for s, g in bars_by_symbol.items():
        vals = turnover_by_symbol[s].to_numpy(dtype=float)
        turnover_maps[s] = {
            pd.Timestamp(ts): (float(vals[i]) if i < len(vals) else np.nan)
            for i, ts in enumerate(g["timestamp"])
        }
    daily_median = cross_section_median(
        {s: pd.Series(m, dtype=float) for s, m in turnover_maps.items()}
    )
    return (
        data,
        model,
        bars_by_symbol,
        index_maps,
        regime_map,
        breadth_map,
        turnover_maps,
        daily_median,
    )


def _passes(mode: str, row: dict) -> bool:
    if int(row["pred"]) != 1:
        return False
    if mode == "baseline":
        return True
    if mode == "regime":
        return row["regime"] is not None and row["regime"] != "HIGH_VOLATILITY"
    if mode == "breadth":
        return row["breadth"] is not None and row["breadth"] >= 0.50
    if mode == "liquidity":
        return (
            row["turnover20"] is not None
            and np.isfinite(row["turnover20"])
            and row["daily_median_turnover"] is not None
            and row["turnover20"] >= row["daily_median_turnover"]
        )
    if mode == "cost_ev":
        return passes_ev_filter(row["p_tp"], row["p_sl"], TP_PCT, SL_PCT, 0.005, 0.0)
    if mode == "uncertainty":
        return passes_margin_filter(row["probas"], 0.25)
    raise ValueError(f"unknown mode {mode}")


def run_mode(mode: str, data_dir: Path, config_dir: Path, cost_bps: float) -> dict:
    (
        data,
        model,
        bars_by_symbol,
        index_maps,
        regime_map,
        breadth_map,
        turnover_maps,
        daily_median,
    ) = _load_context(data_dir, config_dir)
    cost_per_side = cost_bps / 10_000.0
    out: dict = {
        "mode": mode,
        "cost_bps_per_side": cost_bps,
        "target": TARGET,
        "model": "logistic_regression",
        "random_state": 42,
        "splits": {},
        "breakdowns": {},
    }
    pooled_trades: list[dict] = []
    for split_name in ("val", "test"):
        frame = data.splits[split_name].copy()
        proba, classes_enc = predict_proba_aligned(model, frame[data.feature_columns])
        classes_dec = [int(c) - 1 for c in classes_enc]
        pred = np.asarray(classes_dec)[np.argmax(proba, axis=1)]
        p_tp = proba[:, classes_dec.index(1)] if 1 in classes_dec else np.zeros(len(frame))
        p_sl = proba[:, classes_dec.index(-1)] if -1 in classes_dec else np.zeros(len(frame))
        frame["pred"] = pred
        frame["p_tp"] = p_tp
        frame["p_sl"] = p_sl

        signals: dict[str, list[Signal]] = {}
        n_raw = 0
        for j, row in enumerate(frame.itertuples()):
            ts = pd.Timestamp(row.timestamp)
            rec = {
                "pred": int(row.pred),
                "p_tp": float(row.p_tp),
                "p_sl": float(row.p_sl),
                "probas": [float(x) for x in proba[j]],
                "regime": regime_map.get(ts),
                "breadth": breadth_map.get(ts),
                "turnover20": turnover_maps.get(row.symbol, {}).get(ts),
                "daily_median_turnover": daily_median.get(ts),
            }
            if int(row.pred) != 1:
                continue
            n_raw += 1
            if not _passes(mode, rec):
                continue
            idx = index_maps.get(row.symbol, {}).get(ts)
            if idx is None:
                continue
            close = float(row.close)
            signals.setdefault(row.symbol, []).append(
                Signal(
                    strategy_id=f"cycle25_{mode}",
                    symbol=row.symbol,
                    timestamp=row.timestamp,
                    direction=1,
                    entry_ref=close,
                    stop_ref=close * (1.0 - SL_PCT),
                    target_ref=close * (1.0 + TP_PCT),
                    expected_holding_bars=MAX_HOLD,
                    estimated_risk_pct=SL_PCT,
                    expected_return_pct=TP_PCT,
                    confidence=float(row.p_tp),
                    model_version="cycle25_v1",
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
        split_out = {
            "raw_argmax_signals": int(n_raw),
            "signals_after_filter": int(sum(len(v) for v in signals.values())),
            **trade_metrics(trades),
        }
        out["splits"][split_name] = split_out
        for t in trades:
            t2 = dict(t)
            t2["split"] = split_name
            t2["regime"] = regime_map.get(pd.Timestamp(t["signal_time"]))
            pooled_trades.append(t2)

    # Breakdowns (diagnostic reporting; selection remains validation PF)
    by_regime: dict[str, dict] = {}
    bro = pd.DataFrame(pooled_trades)
    if not bro.empty:
        for regime, grp in bro.groupby("regime", dropna=False):
            by_regime[str(regime)] = trade_metrics(grp.to_dict("records"))
    sym_rows = []
    if not bro.empty:
        for symbol, grp in bro.groupby("symbol"):
            if len(grp) >= 15:
                m = trade_metrics(grp.to_dict("records"))
                sym_rows.append(
                    {"symbol": symbol, "trades": int(len(grp)), "profit_factor": m["profit_factor"]}
                )
        sym_rows.sort(key=lambda r: (r["profit_factor"] is None, r["profit_factor"]))
    out["breakdowns"] = {
        "by_regime_pooled": by_regime,
        "per_symbol_min15_worst5": sym_rows[:5],
        "per_symbol_min15_best5": sym_rows[-5:][::-1] if len(sym_rows) >= 5 else sym_rows[::-1],
    }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=MODES)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=None)
    parser.add_argument("--cost-bps", type=float, default=25.0)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    config_dir = args.config_dir or default_config_dir()
    result = run_mode(args.mode, args.data_dir, config_dir, args.cost_bps)
    print(json.dumps(result, indent=2, default=str))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
