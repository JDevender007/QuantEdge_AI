"""Strategy backtest runner (Phase 9 prototype simulation; Phase 10 owns
the event-driven engine). Research-only: no orders are ever created here.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from quantedge.core.logging import get_logger
from quantedge.data.storage import ParquetStore
from quantedge.strategies.config import load_strategy_config
from quantedge.strategies.evaluation import (
    simple_benchmarks,
    simulate_daily_trades,
    simulate_intraday_trades,
    trade_metrics,
)

log = get_logger(__name__)


def _instantiate(strategy_id: str, config: dict, data_dir: Path):
    if strategy_id == "swing":
        from quantedge.strategies.swing import SwingStrategy

        return SwingStrategy(config)
    if strategy_id == "intraday":
        from quantedge.strategies.intraday import IntradayStrategy

        return IntradayStrategy(config)
    if strategy_id == "positional":
        from quantedge.strategies.positional import PositionalStrategy

        bench = None
        bench_path = Path(data_dir) / "processed" / "bars" / "IDX_NSEI_1d.parquet"
        if bench_path.is_file():
            bench = pd.read_parquet(bench_path, engine="pyarrow")
        return PositionalStrategy(config, benchmark=bench)
    if strategy_id == "scalping":
        from quantedge.strategies.scalping import ScalpingStrategy

        return ScalpingStrategy(config)
    if strategy_id == "pead":
        from quantedge.strategies.pead import PeadStrategy

        # official NSE result-announcement timestamps (point-in-time event source)
        ann_path = Path(data_dir) / "external" / "fundamentals_announcement_dates.parquet"
        ann = pd.read_parquet(ann_path, engine="pyarrow") if ann_path.is_file() else None
        if ann is not None:
            ann = ann.copy()
            ann["announced_at"] = pd.to_datetime(ann["announced_at"], utc=True)
            ann["symbol"] = ann["symbol"].astype(str)
        return PeadStrategy(config, announcements=ann)
    raise ValueError(f"Unknown strategy {strategy_id!r}")


def _load_regime_map(data_dir: Path) -> dict:
    path = Path(data_dir) / "regimes" / "benchmark_regimes_v1.parquet"
    if not path.is_file():
        return {}
    regimes = pd.read_parquet(path, engine="pyarrow")
    pairs = zip(regimes["timestamp"], regimes["regime_rule"], strict=True)
    return {pd.Timestamp(t): str(r) for t, r in pairs}


def run_strategy_backtest(
    strategy_id: str,
    data_dir: Path | str,
    config_dir: Path | str,
    symbols: list[str],
    frequency: str | None = None,
    research_override: bool = False,
) -> dict:
    config = load_strategy_config(config_dir, strategy_id)
    strategy = _instantiate(strategy_id, config, Path(data_dir))
    status = strategy.get_strategy_status()
    freq = frequency or ("5m" if strategy_id == "intraday" else "1d")
    cost = float(config.get("transaction_cost_per_side_pct", 0.001))

    if strategy_id == "scalping":
        return {
            "strategy_id": strategy_id,
            "status": "disabled",
            "disabled_reason": status.get("disabled_reason"),
            "trades": 0,
        }
    if not strategy.enabled and not research_override:
        return {
            "strategy_id": strategy_id,
            "status": "disabled_by_config",
            "trades": 0,
            "note": "pass research_override=True for offline evaluation only",
        }

    store = ParquetStore(data_dir)
    regime_map = _load_regime_map(Path(data_dir))
    all_trades: list[dict] = []
    all_trades_filtered: list[dict] = []
    per_symbol: dict[str, dict] = {}
    benchmark_rows: list[dict] = []
    total_signals = 0

    for symbol in symbols:
        path = store.processed_path(symbol, freq)
        if not path.is_file():
            per_symbol[symbol] = {"error": f"no processed bars at {path}"}
            continue
        bars = pd.read_parquet(path, engine="pyarrow")
        features = strategy.generate_features(bars)
        signals, rejected = strategy.generate_signal(features)
        total_signals += len(signals)

        if strategy_id == "intraday":
            trades = simulate_intraday_trades(
                features,
                signals,
                cost_per_side=cost,
                forced_exit=str(config.get("forced_exit", "15:15")),
            )
            bench = {}
        else:
            trades = simulate_daily_trades(
                features,
                signals,
                cost_per_side=cost,
                trailing_start_r=config.get("trailing_start_r"),
                trailing_atr_mult=float(config.get("trailing_atr_mult", 2.0)),
            )
            # regime-filtered variant (swing/positional): skip BEAR/HIGH_VOL signals
            filtered_signals = [
                s
                for s in signals
                if regime_map.get(pd.Timestamp(s.timestamp), "UNKNOWN")
                not in ("BEAR_TREND", "HIGH_VOLATILITY")
            ]
            trades_filtered = simulate_daily_trades(
                features,
                filtered_signals,
                cost_per_side=cost,
                trailing_start_r=config.get("trailing_start_r"),
                trailing_atr_mult=float(config.get("trailing_atr_mult", 2.0)),
            )
            all_trades_filtered.extend(trades_filtered)
            bench = simple_benchmarks(features, cost_per_side=cost)
            benchmark_rows.append(bench)

        all_trades.extend(trades)
        per_symbol[symbol] = {
            "bars": int(len(bars)),
            "signals": int(len(signals)),
            "rejected_rows": int(len(rejected)),
            "trades": trade_metrics(trades),
            "benchmarks": bench,
        }
        log.info("%s %s: signals=%d trades=%d", strategy_id, symbol, len(signals), len(trades))

    pooled = trade_metrics(all_trades)
    pooled_filtered = trade_metrics(all_trades_filtered) if all_trades_filtered else None
    bench_agg: dict = {}
    if benchmark_rows:
        for key in benchmark_rows[0]:
            vals = [r[key] for r in benchmark_rows if key in r]
            bench_agg[key] = float(sum(vals) / len(vals)) if vals else None

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    result = {
        "strategy_id": strategy_id,
        "run_id": run_id,
        "status": "ok",
        "research_override": bool(research_override),
        "frequency": freq,
        "symbols": symbols,
        "total_signals": int(total_signals),
        "pooled": pooled,
        "pooled_regime_filtered": pooled_filtered,
        "benchmarks_mean_across_symbols": bench_agg,
        "per_symbol": per_symbol,
        "config": config,
        "note": (
            "Phase 9 prototype simulation (next-bar-open entries, "
            "stop-first ambiguity). Phase 10 event engine supersedes."
        ),
    }
    reports_dir = Path(data_dir).parent / "reports" / "strategies"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"{strategy_id}_backtest_{run_id}.json"
    out_path.write_text(
        json.dumps({**result, "all_trades": all_trades}, indent=2, default=str), encoding="utf-8"
    )
    result["report_path"] = str(out_path)
    result["all_trades"] = all_trades
    return result


def all_strategy_statuses(config_dir: Path | str, data_dir: Path | str) -> list[dict]:
    statuses = []
    for strategy_id in ("swing", "intraday", "positional", "scalping", "pead"):
        config = load_strategy_config(config_dir, strategy_id)
        strategy = _instantiate(strategy_id, config, Path(data_dir))
        statuses.append(strategy.get_strategy_status())
    return statuses
