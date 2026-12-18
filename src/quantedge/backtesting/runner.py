"""Backtest runner (Phase 10): strategy signals -> risk engine -> event engine.

Capital scenarios are explicit: the Phase 1 research capital (Rs 20,000)
yields zero-share sizes for most swing signals (median risk share ~Rs 55
vs Rs 50 risk budget) - that is a finding, not a bug. Sensitivity runs at
Rs 100k/500k show what the same rules would do with scalable capital.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.backtesting.cost_model import load_cost_config
from quantedge.backtesting.engine import EventDrivenBacktester
from quantedge.backtesting.portfolio_simulator import Portfolio
from quantedge.backtesting.reports import compute_metrics
from quantedge.backtesting.vectorbt_adapter import run_vectorbt_exploration
from quantedge.backtesting.walk_forward import fold_boundaries
from quantedge.core.config import load_settings
from quantedge.core.logging import get_logger
from quantedge.data.storage import ParquetStore
from quantedge.regimes.causal import causal_rule_labels, validate_block
from quantedge.risk.engine import RiskEngine, RiskEngineConfig
from quantedge.strategies.config import load_strategy_config
from quantedge.strategies.runner import _instantiate

log = get_logger(__name__)


def _session_date(ts) -> pd.Timestamp:
    """Naive-UTC calendar date of a timestamp: the session a bar/signal belongs to.

    Daily bars are stamped 03:45 UTC (09:15 IST) so the UTC date equals the
    NSE session date; tz-aware stamps are converted to UTC first so an IST
    intraday stamp resolves to the same date; tz-naive stamps pass through."""
    t = pd.Timestamp(ts)
    if t.tz is not None:
        t = t.tz_convert("UTC").tz_localize(None)
    return t.normalize()


def causal_regime_label_map(data_dir: Path, block: list[str]) -> dict[pd.Timestamp, str]:
    """Point-in-time rule labels keyed by session DATE (naive midnight UTC).

    Labels come from ``causal_rule_labels`` (thresholds fit only on sessions
    strictly before each labeled day), so a filter built from this map has no
    future leakage. Unlabeled days are omitted -> never blocked.
    ``block`` is validated first so a typo fails loud instead of silently
    blocking nothing.

    Keyed by date rather than the exact 03:45 UTC bar stamp so intraday
    signal timestamps (09:15+ IST) resolve to their session too.
    """
    validate_block(block)
    path = Path(data_dir) / "regimes" / "benchmark_regimes_v1.parquet"
    if not path.is_file():
        raise FileNotFoundError(
            f"regime_block requires {path} - run the regimes pipeline first"
        )
    reg = pd.read_parquet(path, engine="pyarrow")
    labels = causal_rule_labels(reg)
    return {
        _session_date(ts): str(lab)
        for ts, lab in zip(reg["timestamp"], labels, strict=True)
        if lab is not None
    }


def block_signals_by_regime(
    signals: list, label_map: dict[pd.Timestamp, str], block: list[str]
) -> tuple[list, int]:
    """Drop signals whose entry session's causal regime is in ``block``.

    Signals on unlabeled sessions (insufficient history) or sessions absent
    from the regime panel are KEPT: a filter blocks only on positive
    evidence. Returns (kept_signals, dropped_count)."""
    blocked = set(block)
    kept: list = []
    dropped = 0
    for s in signals:
        if label_map.get(_session_date(s.timestamp)) in blocked:
            dropped += 1
        else:
            kept.append(s)
    return kept, dropped


def filter_signals_point_in_time(signals, symbol: str, pit_index: dict) -> tuple[list, int]:
    """Keep only signals dated while `symbol` was an index member.

    Returns (kept_signals, dropped_count)."""
    from quantedge.data.universe_history import is_member

    kept = [s for s in signals if is_member(pit_index, symbol, pd.Timestamp(s.timestamp).date())]
    return kept, int(len(signals) - len(kept))


def build_global_calendar(features_by_symbol: dict[str, pd.DataFrame]) -> pd.DatetimeIndex:
    """Sorted union of all symbol timestamps (the fold calendar)."""
    stamps: set = set()
    for feats in features_by_symbol.values():
        stamps.update(pd.Timestamp(t) for t in feats["timestamp"])
    return pd.DatetimeIndex(sorted(stamps))


def slice_fold_by_calendar(
    features_by_symbol: dict[str, pd.DataFrame],
    signals_by_symbol: dict[str, list],
    calendar: pd.DatetimeIndex,
    start: int,
    end: int,
) -> tuple[dict[str, pd.DataFrame], dict[str, list]]:
    """Keep bars/signals whose timestamp lies in ``calendar[start:end]``.

    Symbols list on different dates, so a fold must be a DATE range, not a row
    range: slicing each symbol to ``min(rows)`` cut every symbol at a different
    date (e.g. first 817 rows = 2016-2020 for one name, 2023-2026 for another),
    silently discarding most signals while the union equity curve still looked
    full-length. Signal ``bar_index`` values are remapped into the sliced frame.
    """
    if len(calendar) == 0 or start >= end:
        return {}, {}
    lo = calendar[start]
    hi = calendar[end] if end < len(calendar) else None
    bars_fold: dict[str, pd.DataFrame] = {}
    sigs_fold: dict[str, list] = {}
    for symbol, feats in features_by_symbol.items():
        ts = feats["timestamp"]
        mask = ts.ge(lo)
        if hi is not None:
            mask = mask & ts.lt(hi)
        positions = np.flatnonzero(mask.to_numpy())
        if positions.size == 0:
            continue
        keep = {int(p): new_i for new_i, p in enumerate(positions)}
        bars_fold[symbol] = feats.iloc[positions].reset_index(drop=True)
        shifted = []
        for s in signals_by_symbol.get(symbol, []):
            if s.bar_index is not None and int(s.bar_index) in keep:
                shifted.append(dataclasses.replace(s, bar_index=keep[int(s.bar_index)]))
        sigs_fold[symbol] = shifted
    return bars_fold, sigs_fold


def _benchmark_curve(data_dir: Path, initial_equity: float) -> pd.DataFrame | None:
    path = Path(data_dir) / "processed" / "bars" / "IDX_NSEI_1d.parquet"
    if not path.is_file():
        return None
    bars = pd.read_parquet(path, engine="pyarrow").sort_values("timestamp")
    first_close = float(bars["close"].iloc[0])
    return pd.DataFrame(
        {
            "timestamp": bars["timestamp"].reset_index(drop=True),
            "equity_inr": initial_equity * bars["close"].astype(float).to_numpy() / first_close,
        }
    )


def _run_once(
    strategy_id,
    bars_by_symbol,
    signals_by_symbol,
    *,
    capital,
    mode,
    cost_config,
    risk_settings,
    trailing_start_r,
    trailing_atr_mult,
    research_override,
    forced_exit="15:15",
):
    risk_engine = RiskEngine(risk_config=risk_settings.risk, config=RiskEngineConfig())
    portfolio = Portfolio(capital)
    bt = EventDrivenBacktester(
        bars_by_symbol=bars_by_symbol,
        signals_by_symbol=signals_by_symbol,
        risk_engine=risk_engine,
        portfolio=portfolio,
        cost_config=cost_config,
        mode=mode,
        trailing_start_r=trailing_start_r,
        trailing_atr_mult=trailing_atr_mult,
        forced_exit=forced_exit,
        research_override=research_override,
        model_approved=True,  # Phase 9 rule strategies under test (documented)
    )
    result = bt.run()
    return result, risk_engine


def run_event_backtest(
    strategy_id: str,
    data_dir: Path | str,
    config_dir: Path | str,
    symbols: list[str],
    capital: float = 100_000.0,
    frequency: str | None = None,
    walk_forward_folds: int = 1,
    research_override: bool = False,
    regime_block: list[str] | None = None,
) -> dict:
    data_dir = Path(data_dir)
    config = load_strategy_config(config_dir, strategy_id)
    strategy = _instantiate(strategy_id, config, data_dir)
    status = strategy.get_strategy_status()
    if strategy_id == "scalping":
        return {
            "strategy_id": strategy_id,
            "status": "disabled",
            "disabled_reason": status.get("disabled_reason"),
        }
    if not strategy.enabled and not research_override:
        return {
            "strategy_id": strategy_id,
            "status": "disabled_by_config",
            "note": "pass research_override for offline evaluation only",
        }

    freq = frequency or ("5m" if strategy_id == "intraday" else "1d")
    mode = "intraday" if strategy_id == "intraday" else "delivery"
    settings = load_settings(config_dir)
    cost_config = load_cost_config(config_dir)
    store = ParquetStore(data_dir)

    # Point-in-time gating: drop signals for dates when the symbol was
    # not an index member (if a membership history file exists).
    pit_index = None
    pit_path = Path(config_dir) / "universe_history.csv"
    if pit_path.is_file():
        from quantedge.data.universe_history import load_membership_index

        pit_index = load_membership_index(pit_path)
    pit_filtered_counts: dict[str, int] = {}

    # Generate features/signals once on full frames per symbol.
    features_by_symbol: dict[str, pd.DataFrame] = {}
    signals_by_symbol: dict[str, list] = {}
    for symbol in symbols:
        path = store.processed_path(symbol, freq)
        if not path.is_file():
            continue
        bars = pd.read_parquet(path, engine="pyarrow")
        # Merge PIT fundamental features when available (positional filter etc.)
        fund_path = (
            Path(data_dir)
            / "features"
            / f"{symbol.replace('^', 'IDX_')}_{freq}_fundamentals_v1.parquet"
        )
        if fund_path.is_file():
            fund = pd.read_parquet(fund_path, engine="pyarrow")
            bars = bars.merge(fund, on=["timestamp", "symbol"], how="left")
        features = strategy.generate_features(bars)
        signals, _rej = strategy.generate_signal(features)
        if pit_index:
            signals, dropped = filter_signals_point_in_time(signals, symbol, pit_index)
            pit_filtered_counts[symbol] = int(dropped)
        features_by_symbol[symbol] = features
        signals_by_symbol[symbol] = signals

    # Optional causal entry filter (research): drop signals whose entry
    # session's point-in-time regime is in `regime_block`. Labels are fit
    # per-day on strictly-past data only (regimes/causal.py).
    regime_blocked_counts: dict[str, int] = {}
    if regime_block:
        label_map = causal_regime_label_map(data_dir, regime_block)
        for symbol in list(signals_by_symbol):
            kept, dropped = block_signals_by_regime(
                signals_by_symbol[symbol], label_map, regime_block
            )
            signals_by_symbol[symbol] = kept
            if dropped:
                regime_blocked_counts[symbol] = int(dropped)
        log.info(
            "regime_block=%s dropped %d signals across %d symbols",
            regime_block,
            sum(regime_blocked_counts.values()),
            len(regime_blocked_counts),
        )

    trailing_start = config.get("trailing_start_r") if strategy_id != "intraday" else None
    trailing_mult = float(config.get("trailing_atr_mult", 2.0))

    # Folds are defined on the GLOBAL calendar (union of symbol timestamps).
    # A row-count slice on min(rows) would cut each symbol at a different date
    # (listings start on different days) and discard most signals - found and
    # fixed in cycle 28; see slice_fold_by_calendar's docstring.
    calendar = build_global_calendar(features_by_symbol)
    n_cal = len(calendar)
    folds = (
        fold_boundaries(n_cal, walk_forward_folds) if walk_forward_folds > 1 else [(0, n_cal)]
    )

    def _slice_fold(start: int, end: int):
        return slice_fold_by_calendar(features_by_symbol, signals_by_symbol, calendar, start, end)
    fold_results = []
    all_trades: list[dict] = []
    for fi, (start, end) in enumerate(folds):
        bars_fold, sigs_fold = _slice_fold(start, end)
        result, risk_engine = _run_once(
            strategy_id,
            bars_fold,
            sigs_fold,
            capital=capital,
            mode=mode,
            cost_config=cost_config,
            risk_settings=settings,
            trailing_start_r=trailing_start,
            trailing_atr_mult=trailing_mult,
            research_override=research_override,
            forced_exit=str(config.get("forced_exit", "15:15")),
        )
        bench = _benchmark_curve(data_dir, capital) if mode == "delivery" else None
        if bench is not None and walk_forward_folds > 1:
            # slice benchmark to the fold's DATE window (calendar indices)
            bts = bench["timestamp"]
            bmask = bts.ge(calendar[start])
            if end < n_cal:
                bmask = bmask & bts.lt(calendar[end])
            bench_fold = bench[bmask]
            bench = bench_fold if len(bench_fold) > 1 else None
        metrics = compute_metrics(
            result["equity_curve"],
            result["trades"],
            capital,
            benchmark_curve=bench,
            periods_per_year=252 if mode == "delivery" else 252 * 75,
        )
        fold_results.append(
            {
                "fold": fi,
                "bars": [int(start), int(end)],
                "metrics": metrics,
                "audit_counts": pd.Series([e["type"] for e in result["events"]])
                .value_counts()
                .to_dict(),
                "kill_switch": risk_engine.kill_switch.status(),
                "risk_rejections": [e for e in result["events"] if e["type"] == "RISK_REJECTION"][
                    :5
                ],
            }
        )
        all_trades.extend(result["trades"])
        if fi == 0 and walk_forward_folds == 1:
            main_result = result
            main_metrics = metrics

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    if walk_forward_folds == 1:
        pooled_metrics = main_metrics
        equity_curve = main_result["equity_curve"]
    else:
        pooled_metrics = compute_metrics(
            fold_results[0]["metrics"] and pd.DataFrame(), [], capital
        )  # placeholder replaced below
        # pooled = aggregate fold metrics honestly (no fake concatenated curve)
        pooled_metrics = {
            "status": "walk_forward_folds",
            "folds": [
                {
                    "fold": f["fold"],
                    "total_return_pct": f["metrics"].get("total_return_pct"),
                    "trades": f["metrics"].get("trades"),
                    "max_drawdown_pct": f["metrics"].get("max_drawdown_pct"),
                }
                for f in fold_results
            ],
            "total_trades": int(sum(f["metrics"].get("trades", 0) for f in fold_results)),
            "mean_fold_return_pct": float(
                sum(f["metrics"].get("total_return_pct", 0.0) for f in fold_results)
                / len(fold_results)
            )
            if fold_results
            else 0.0,
        }
        equity_curve = pd.DataFrame()

    reports_dir = data_dir.parent / "reports" / "backtests"
    reports_dir.mkdir(parents=True, exist_ok=True)
    first_feats = next(iter(features_by_symbol.values()), pd.DataFrame({"close": []}))
    payload = {
        "strategy_id": strategy_id,
        "run_id": run_id,
        "capital_inr": float(capital),
        "mode": mode,
        "frequency": freq,
        "symbols": symbols,
        "walk_forward_folds": int(walk_forward_folds),
        "research_override": bool(research_override),
        "regime_block": list(regime_block) if regime_block else None,
        "regime_blocked_signals_by_symbol": regime_blocked_counts,
        "regime_blocked_signals_total": int(sum(regime_blocked_counts.values())),
        "pit_filtered_signals_by_symbol": pit_filtered_counts,
        "pit_filtering_applied": pit_index is not None,
        "metrics": pooled_metrics,
        "folds": fold_results if walk_forward_folds > 1 else None,
        "vectorbt_path_a": run_vectorbt_exploration(first_feats, [0] * len(first_feats))
        if strategy_id == "swing" and features_by_symbol
        else {"status": "skipped"},
        "costs_config": {
            "slippage_bps": cost_config.slippage_bps_per_side,
            "half_spread_bps": cost_config.half_spread_bps,
            "participation_pct": cost_config.max_participation_pct_of_bar_volume,
        },
        "created_at": datetime.now(UTC).isoformat(),
    }
    out_path = reports_dir / f"{strategy_id}_event_{run_id}.json"
    out_path.write_text(
        json.dumps({**payload, "trades": all_trades}, indent=2, default=str), encoding="utf-8"
    )
    if not equity_curve.empty:
        equity_curve.to_parquet(
            reports_dir / f"{strategy_id}_event_{run_id}_equity.parquet",
            engine="pyarrow",
            index=False,
        )
    payload["report_path"] = str(out_path)
    payload["trades_count"] = int(len(all_trades))
    return payload


def capital_scenarios(
    strategy_id: str,
    data_dir,
    config_dir,
    symbols,
    capitals=(20_000.0, 100_000.0, 500_000.0),
    research_override: bool = False,
) -> list[dict]:
    """Same fixed strategy across capital levels (sizing feasibility scan)."""
    out = []
    for cap in capitals:
        r = run_event_backtest(
            strategy_id,
            data_dir,
            config_dir,
            symbols,
            capital=cap,
            walk_forward_folds=1,
            research_override=research_override,
        )
        m = r.get("metrics", {})
        out.append(
            {
                "capital_inr": cap,
                "status": r.get("status"),
                "trades": m.get("trades") if isinstance(m, dict) else None,
                "total_return_pct": m.get("total_return_pct") if isinstance(m, dict) else None,
                "max_drawdown_pct": m.get("max_drawdown_pct") if isinstance(m, dict) else None,
            }
        )
    return out
