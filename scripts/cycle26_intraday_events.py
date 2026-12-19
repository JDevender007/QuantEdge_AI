"""Cycle 26 Phase 2 - intraday event hypotheses on 5m bars (pre-registered).

Runs the seven hypotheses in research/intraday_events.py over every available
5m symbol file, with next-bar-open execution, conservative exits, the verified
intraday statutory charges and 7 bps/side slippage. Reports per-hypothesis
metrics with cluster-bootstrap CIs and regime splits.

Usage:  py -3.12 scripts/cycle26_intraday_events.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.backtesting.cost_model import CostConfig  # noqa: E402
from quantedge.research.intraday_events import (  # noqa: E402
    HYPOTHESES,
    entry_forward_returns,
    hypothesis_entries,
    session_features,
    simulate_entries,
)
from quantedge.research.meta_labeling import (  # noqa: E402
    cluster_bootstrap_ci,
    max_drawdown_pct,
    per_date_sharpe,
)
from quantedge.research.validation_stats import profit_factor  # noqa: E402

RESULTS = ROOT / "experiments" / "cycle_26" / "results"
BARS = ROOT / "data" / "processed" / "bars"
REGIMES = ROOT / "data" / "regimes" / "benchmark_regimes_v1.parquet"


def _load(symbol: str) -> pd.DataFrame:
    path = BARS / f"{symbol.replace('^', 'IDX_')}_5m.parquet"
    return pd.read_parquet(path, engine="pyarrow")


def _metrics(trades: pd.DataFrame) -> dict:
    if trades.empty:
        return {"n_trades": 0}
    net = trades["net_bps"].astype(float)
    ci = cluster_bootstrap_ci(net, trades["ist_date"])
    return {
        "n_trades": int(len(net)),
        "win_rate": round(float((net > 0).mean()), 4),
        "profit_factor": _round(profit_factor(net)),
        "mean_net_bps": round(float(net.mean()), 2),
        "median_net_bps": round(float(net.median()), 2),
        "total_net_bps": round(float(net.sum()), 1),
        "mean_ci_bps": [round(ci["lo"], 1), round(ci["hi"], 1)],
        "max_drawdown_pct": round(max_drawdown_pct(net / 1e4), 2),
        "sharpe_per_date": _round(per_date_sharpe(net / 1e4, trades["ist_date"])),
        "exit_reasons": trades["exit_reason"].value_counts().to_dict(),
    }


def _round(value, digits: int = 3):
    if value is None:
        return None
    value = float(value)
    return None if not np.isfinite(value) else round(value, digits)


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    files = sorted(BARS.glob("*_5m.parquet"))
    symbols = [p.name.replace("_5m.parquet", "") for p in files]
    equity_symbols = [s for s in symbols if not s.startswith("IDX_")]
    bars, feats = {}, {}
    for symbol in equity_symbols:
        raw = _load(symbol)
        bars[symbol] = raw
        feats[symbol] = session_features(raw).assign(symbol=symbol)
    print(f"loaded {len(equity_symbols)} symbols x 5m bars")

    market = None
    if "IDX_NSEI" in symbols:
        nifty = session_features(_load("IDX_NSEI"))
        market = pd.DataFrame(
            {
                "timestamp": nifty["timestamp"],
                # price-based confirmation: index has no reliable volume for VWAP
                "market_bullish": nifty["close"] > nifty["ema_20"],
            }
        )
    regime_map = {}
    if REGIMES.is_file():
        reg = pd.read_parquet(
            REGIMES, columns=["timestamp", "regime_rule"], engine="pyarrow"
        )
        regime_map = {
            pd.Timestamp(t).date(): r
            for t, r in zip(
                pd.to_datetime(reg["timestamp"], utc=True), reg["regime_rule"],
                strict=True,
            )
        }

    cfg = CostConfig()
    out: dict = {
        "data": {
            "symbols": len(equity_symbols),
            "sessions": int(
                pd.concat(feats.values())["ist_date"].nunique() if feats else 0
            ),
            "window": [
                str(min(f["timestamp"].min() for f in feats.values())),
                str(max(f["timestamp"].max() for f in feats.values())),
            ],
            "market_confirmation_available": market is not None,
            "note": "bar-level 5m evidence only; no tick-level claims",
        },
        "costs": {
            "intraday_schedule": "config/costs.yaml (verified 2026-12-18)",
            "slippage_bps_per_side": cfg.slippage_bps_per_side,
            "half_spread_bps": cfg.half_spread_bps,
        },
        "hypotheses": {},
    }
    for name in HYPOTHESES:
        if name == "H7_market_confirmation" and market is None:
            out["hypotheses"][name] = {"status": "unavailable: no NIFTY 5m bars"}
            print(f"{name}: unavailable")
            continue
        entries_by_symbol = {}
        for symbol, frame in feats.items():
            entries_by_symbol[symbol] = hypothesis_entries(
                frame, market_features=market if name == "H7_market_confirmation" else None
            )[name]
        entries = pd.concat(entries_by_symbol.values(), ignore_index=True)
        trades = simulate_entries(entries, bars, feats, cfg)
        metrics = _metrics(trades)
        forward = entry_forward_returns(entries, feats, cfg)
        metrics["forward_net_bps"] = {
            col: round(float(forward[col].mean()), 2)
            for col in forward.columns
            if col.startswith("net_bps_")
        }
        regimes: dict = {}
        if regime_map and not trades.empty:
            trades["regime"] = trades["ist_date"].map(regime_map)
            for regime, group in trades.dropna(subset=["regime"]).groupby("regime"):
                net = group["net_bps"].astype(float)
                regimes[str(regime)] = {
                    "n_trades": int(len(net)),
                    "mean_net_bps": round(float(net.mean()), 2),
                    "profit_factor": _round(profit_factor(net)),
                }
        out["hypotheses"][name] = {
            "entries": int(len(entries)),
            **metrics,
            "by_regime": regimes,
        }
        print(
            f"{name}: entries {len(entries)} trades {metrics.get('n_trades')} "
            f"mean {metrics.get('mean_net_bps')} bps CI {metrics.get('mean_ci_bps')} "
            f"PF {metrics.get('profit_factor')}"
        )
        if not trades.empty:
            trades.to_parquet(
                RESULTS / f"p2_trades_{name}.parquet", engine="pyarrow", index=False
            )

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "p2_intraday_events.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    (ROOT / "INTRADAY_EVENT_RESEARCH.md").write_text(render(out), encoding="utf-8")
    print(f"written: {RESULTS / 'p2_intraday_events.json'} and INTRADAY_EVENT_RESEARCH.md")
    return 0


def render(out: dict) -> str:
    d = out["data"]
    confirm = "available" if d["market_confirmation_available"] else "unavailable"
    lines = [
        "# Intraday Event Research (Cycle 26, Phase 2)",
        "",
        f"5m bars: {d['symbols']} symbols, {d['sessions']} sessions, {d['window'][0]} .. "
        f"{d['window'][1]}. Market confirmation (NIFTY 5m): {confirm}.",
        "Execution: signal on bar t -> entry at bar t+1 OPEN; stop assumed hit before "
        "target within a bar; forced flat at 15:15 IST; verified intraday statutory "
        f"charges + {out['costs']['slippage_bps_per_side']:.0f} bps slippage + "
        f"{out['costs']['half_spread_bps']:.0f} bps half-spread. Bar-level evidence only - "
        "not tick-level execution quality.",
        "",
        "| Hypothesis | Trades | Win rate | PF | Mean net | Median | 95% CI "
        "| Max DD | Sharpe/date |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, h in out["hypotheses"].items():
        if h.get("status"):
            lines.append(f"| {name} | - | - | - | {h['status']} | | | | |")
            continue
        lines.append(
            f"| {name} | {h['n_trades']} | {h.get('win_rate')} | {h.get('profit_factor')} | "
            f"{h.get('mean_net_bps')} bps | {h.get('median_net_bps')} | "
            f"{h.get('mean_ci_bps')} | {h.get('max_drawdown_pct')}% | "
            f"{h.get('sharpe_per_date')} |"
        )
    lines += ["", "## Regime dependence (production regime_rule at trade date)", ""]
    lines.append("| Hypothesis | Regime | Trades | Mean net | PF |")
    lines.append("|---|---|---|---|---|")
    for name, h in out["hypotheses"].items():
        for regime, r in (h.get("by_regime") or {}).items():
            lines.append(
                f"| {name} | {regime} | {r['n_trades']} | {r['mean_net_bps']} bps | "
                f"{r['profit_factor']} |"
            )
    lines += [
        "",
        "## Limitations",
        "",
        "- One month of 5m bars (Yahoo's intraday window); no 15m history was available.",
        "- Slippage/spread is a fixed assumption, not estimated from these bars.",
        "- Long-only except H5; no shorting infrastructure exists for Indian delivery.",
        "- Regime labels come from the production rule (attribution only, not a filter).",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
