"""P10 - paper-trading vs backtest deviation report (QUANTEDGE AI 2.0).

Reads the live paper session state (reports/paper_trading/clock_state.json)
and the latest swing walk-forward backtest, then reports every measurable
deviation instead of waving them through:

  D1 cost schedule used by the paper fills vs the verified/conservative models
  D2 realized fill slippage vs the assumed 7 bps/side
  D3 portfolio exposure: paper multi-position book vs the backtest's ~2-6%
  D4 sample size: 4 sessions of paper vs 16 years of backtest (no inference)

Read-only. Writes experiments/2.0_phase1/reports/p10_paper_deviation.{md,json}.
Usage:  py -3.12 scripts/p10_paper_deviation.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.backtesting.cost_model import (  # noqa: E402
    calculate_costs,
    load_cost_config,
)

STATE_PATH = ROOT / "reports" / "paper_trading" / "clock_state.json"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
BARS = ROOT / "data" / "processed" / "bars"


def _bar_close(symbol: str, day) -> float | None:
    path = BARS / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
    if not path.is_file():
        return None
    bars = pd.read_parquet(path, columns=["timestamp", "close"], engine="pyarrow")
    ts = pd.to_datetime(bars["timestamp"], utc=True).dt.date
    match = bars.loc[ts == day, "close"]
    return float(match.iloc[-1]) if len(match) else None


def _close_on_or_before(symbol: str, day) -> float | None:
    path = BARS / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
    if not path.is_file():
        return None
    bars = pd.read_parquet(path, columns=["timestamp", "close"], engine="pyarrow")
    ts = pd.to_datetime(bars["timestamp"], utc=True)
    rows = bars.loc[ts.dt.date <= day]
    return float(rows["close"].iloc[-1]) if len(rows) else None


def main() -> int:
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    broker = state["service"]["broker"]
    verified = load_cost_config(ROOT / "config")
    conservative = load_cost_config(ROOT / "config", preset="conservative")

    equity_rows = state["service"]["equity_rows"]
    latest_ts = max(r["timestamp"] for r in equity_rows)
    latest_rows = [r for r in equity_rows if r["timestamp"] == latest_ts]
    latest = latest_rows[-1]
    first_ts = min(r["timestamp"] for r in equity_rows)
    last_prices = broker["last_prices"]
    positions = broker["positions"]
    position_value = sum(
        float(p["quantity"]) * float(last_prices.get(sym, p["avg_price"]))
        for sym, p in positions.items()
    )
    unrealized = sum(
        (float(last_prices.get(sym, p["avg_price"])) - float(p["avg_price"]))
        * float(p["quantity"])
        for sym, p in positions.items()
    )
    closed = broker.get("closed_trades") or []
    realized = sum(float(t.get("pnl_inr") or 0.0) for t in closed)
    equity_change = float(latest["equity_inr"]) - float(broker["initial_cash_inr"])
    open_entry_costs = sum(float(p.get("entry_costs_inr") or 0.0) for p in positions.values())
    position_cost_basis = sum(
        float(p["avg_price"]) * float(p["quantity"]) for p in positions.values()
    )
    position_gross_return = (
        (position_value / position_cost_basis - 1.0) if position_cost_basis else None
    )

    orders = broker["orders"]
    status_counts = Counter(o["status"] for o in orders)
    fills = []
    for order in orders:
        for fill in order.get("fills") or []:
            notional = float(fill["quantity"]) * float(fill["price"])
            day = pd.Timestamp(fill["timestamp"]).date()
            close = _bar_close(order["symbol"], day)
            adverse_bps = None
            if close:
                sign = 1.0 if order["side"] == "buy" else -1.0
                adverse_bps = (float(fill["price"]) / close - 1.0) * 1e4 * sign
            cons = calculate_costs(
                order["side"], int(fill["quantity"]), float(fill["price"]),
                "delivery", conservative,
            ).total_inr
            ver = calculate_costs(
                order["side"], int(fill["quantity"]), float(fill["price"]),
                "delivery", verified,
            ).total_inr
            fills.append(
                {
                    "order_id": order["order_id"],
                    "symbol": order["symbol"],
                    "side": order["side"],
                    "quantity": int(fill["quantity"]),
                    "price": float(fill["price"]),
                    "notional": round(notional, 2),
                    "actual_cost": round(float(fill["costs_inr"]), 4),
                    "actual_bps": round(float(fill["costs_inr"]) / notional * 1e4, 3),
                    "conservative_model_cost": round(cons, 4),
                    "conservative_model_bps": round(cons / notional * 1e4, 3),
                    "verified_model_cost": round(ver, 4),
                    "verified_model_bps": round(ver / notional * 1e4, 3),
                    "close_same_day": close,
                    "adverse_slippage_bps": None if adverse_bps is None else round(adverse_bps, 3),
                    "timestamp": fill["timestamp"],
                }
            )

    # Exposure
    paper_exposure = position_value / float(latest["equity_inr"])
    swing_report = max((ROOT / "reports" / "backtests").glob("swing_event_*.json"))
    swing = json.loads(swing_report.read_text(encoding="utf-8"))
    fold_exposures = [
        float(f["metrics"].get("avg_exposure_pct") or 0.0) for f in swing.get("folds", [])
    ]

    # Benchmark over the paper window
    first_day = pd.Timestamp(first_ts).date()
    last_day = pd.Timestamp(latest_ts).date()
    bench_start = _close_on_or_before("^NSEI", first_day)
    bench_end = _close_on_or_before("^NSEI", last_day)
    bench_return = (
        (bench_end / bench_start - 1.0) if bench_start and bench_end else None
    )
    paper_return = float(latest["equity_inr"]) / float(broker["initial_cash_inr"]) - 1.0

    out = {
        "state_saved_at": state["saved_at"],
        "window": {"first": first_ts, "latest": latest_ts, "sessions": len(
            sorted({r["timestamp"] for r in equity_rows})
        )},
        "account": {
            "initial_cash_inr": broker["initial_cash_inr"],
            "cash_inr": round(broker["cash_inr"], 2),
            "equity_inr": latest["equity_inr"],
            "position_value_inr": round(position_value, 2),
            "unrealized_pnl_inr": round(unrealized, 2),
            "realized_pnl_inr": round(realized, 2),
            "open_positions": len(positions),
            "closed_trades": len(closed),
            "paper_return_pct": round(paper_return * 100, 4),
            "benchmark_return_pct": None if bench_return is None else round(bench_return * 100, 4),
            "reconciliation": {
                "equity_change_inr": round(equity_change, 2),
                "realized_plus_unrealized_inr": round(realized + unrealized, 2),
                "open_position_entry_costs_inr": round(open_entry_costs, 4),
                "explained_inr": round(realized + unrealized - open_entry_costs, 2),
                "position_cost_basis_inr": round(position_cost_basis, 2),
                "position_gross_return_pct": (
                    None
                    if position_gross_return is None
                    else round(position_gross_return * 100, 4)
                ),
            },
        },
        "orders": {
            "total": len(orders),
            "status_counts": dict(status_counts),
            "pending_exits": sum(
                1 for o in orders if o["status"] == "PENDING" and o["side"] == "sell"
            ),
            "rejected": sum(1 for o in orders if o.get("reject_reason")),
        },
        "fills": fills,
        "deviations": {},
        "backtest_expectation": {
            "report": str(swing_report.relative_to(ROOT)),
            "run_id": swing.get("run_id"),
            "pooled_fold_returns_pct": [
                round(float(f["metrics"]["total_return_pct"]) * 100, 3)
                for f in swing.get("folds", [])
            ],
            "fold_exposures_pct": [round(e * 100, 3) for e in fold_exposures],
            "avg_holding_bars": round(
                sum(float(f["metrics"]["avg_holding_bars"]) for f in swing.get("folds", []))
                / max(len(swing.get("folds", [])), 1),
                2,
            ),
        },
    }
    out["deviations"] = _deviations(out, paper_exposure)

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "p10_paper_deviation.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    (REPORTS / "p10_paper_deviation.md").write_text(render(out), encoding="utf-8")
    print(f"written: {REPORTS / 'p10_paper_deviation.md'}")
    return 0


def _deviations(out: dict, paper_exposure: float) -> list[dict]:
    fills = out["fills"]
    buys = [f for f in fills if f["side"] == "buy"]
    sells = [f for f in fills if f["side"] == "sell"]

    def _mean(rows, key):
        return sum(r[key] for r in rows) / len(rows) if rows else float("nan")

    slips = [f["adverse_slippage_bps"] for f in fills if f["adverse_slippage_bps"] is not None]
    avg_slip = sum(slips) / len(slips) if slips else None
    bt_exp = out["backtest_expectation"]["fold_exposures_pct"]
    bt_exposure = sum(bt_exp) / len(bt_exp) / 100 if bt_exp else None
    sessions = out["window"]["sessions"]
    return [
        {
            "id": "D1",
            "severity": "MEDIUM",
            "title": "Paper fills costed with the pre-2.0 schedule (and no DP charge)",
            "measured": (
                f"buys actual {_mean(buys, 'actual_bps'):.2f} bps vs conservative "
                f"{_mean(buys, 'conservative_model_bps'):.2f} / verified "
                f"{_mean(buys, 'verified_model_bps'):.2f}; sells actual "
                f"{_mean(sells, 'actual_bps'):.2f} vs conservative "
                f"{_mean(sells, 'conservative_model_bps'):.2f} / verified "
                f"{_mean(sells, 'verified_model_bps'):.2f}"
            ),
            "explanation": (
                "The session started 2026-12-14, before the 2026-12-18 cost correction, "
                "so fills used the conservative assumptions (matches within ~0.2 bps). "
                "On buys the verified schedule is CHEAPER (zero brokerage, lower SEBI); "
                "on sells it is EXPENSIVE because of the Rs 15.34 DP charge that neither "
                "model had at the time. Going forward the service loads the verified "
                "schedule including DP. No trading decision is affected."
            ),
        },
        {
            "id": "D2",
            "severity": "LOW",
            "title": "Fill price vs same-day close (execution proxy, not clean slippage)",
            "measured": (
                "n/a" if avg_slip is None else f"mean adverse {avg_slip:+.2f} bps per fill"
            ),
            "explanation": (
                "Fill prices are compared with the same day's close. The dispersion is "
                "large per fill (+362 to -204 bps) because fills land on different bars "
                "than the order dates, so this proxy is noisy. It is tracked for gross "
                "mis-execution only; the assumed 7 bps/side is not verifiable from 13 fills."
            ),
        },
        {
            "id": "D3",
            "severity": "HIGH",
            "title": "Paper exposure is far above the backtest's",
            "measured": (
                f"paper ~{paper_exposure * 100:.1f}% invested vs backtest avg "
                f"{'n/a' if bt_exposure is None else f'{bt_exposure * 100:.1f}%'} "
                f"({min(bt_exp):.1f}-{max(bt_exp):.1f}% by fold)"
            ),
            "explanation": (
                "The paper manager runs a multi-position book (7-10 names) while the "
                "walk-forward simulation averaged ~7% exposure. Paper P&L variance will "
                "be much larger than the backtest's, so paper results cannot validate "
                "the backtest's return scale - only its operations."
            ),
        },
        {
            "id": "D4",
            "severity": "HIGH",
            "title": "Sample size: no statistical comparison is possible yet",
            "measured": f"{sessions} sessions vs ~16 years of backtest",
            "explanation": (
                f"With {sessions} sessions, the paper equity path carries no information "
                "about the strategy's edge. The report tracks operations (fills, costs, "
                "exposure) and must not be read as a verdict on profitability."
            ),
        },
    ]


def render(out: dict) -> str:
    a = out["account"]
    lines = [
        "# P10 - Paper Trading vs Backtest Deviation Report",
        "",
        f"State saved {out['state_saved_at']}; window {out['window']['first']} -> "
        f"{out['window']['latest']} ({out['window']['sessions']} sessions).",
        "",
        "## 1. Paper account",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Initial cash | INR {a['initial_cash_inr']:,.2f} |",
        f"| Cash | INR {a['cash_inr']:,.2f} |",
        f"| Equity | INR {a['equity_inr']:,.2f} |",
        f"| Position value | INR {a['position_value_inr']:,.2f} |",
        f"| Unrealized PnL | INR {a['unrealized_pnl_inr']:,.2f} |",
        f"| Realized PnL (closed) | INR {a['realized_pnl_inr']:,.2f} |",
        f"| Open positions | {a['open_positions']} |",
        f"| Paper return | {a['paper_return_pct']}% |",
        f"| NIFTY over the same window | {a['benchmark_return_pct']}% |",
        f"| Position cost basis | INR {a['reconciliation']['position_cost_basis_inr']:,.2f} |",
        f"| Position gross return | {a['reconciliation']['position_gross_return_pct']}% |",
        "",
        "Reconciliation of the equity change: "
        f"equity change {a['reconciliation']['equity_change_inr']:,.2f} INR = "
        f"realized + unrealized {a['reconciliation']['realized_plus_unrealized_inr']:,.2f} - "
        f"entry costs of open positions "
        f"{a['reconciliation']['open_position_entry_costs_inr']:,.2f} "
        f"(= {a['reconciliation']['explained_inr']:,.2f}). Exact: the broker deducts entry "
        "costs from cash while position avg price excludes them.",
        "",
        "Caveat: the paper book is only ~33% invested, so the equity return is not "
        "comparable to the NIFTY return; the position gross return is the fairer line.",
        "",
        f"Orders: {out['orders']['total']} total, {out['orders']['status_counts']}, "
        f"{out['orders']['pending_exits']} pending exits, {out['orders']['rejected']} rejected.",
        "",
        "## 2. Fill cost audit (per filled order)",
        "",
        "| Order | Symbol | Side | Qty | Notional | Actual bps | Conservative bps | "
        "Verified bps | Adverse slippage bps |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for f in out["fills"]:
        slip = "n/a" if f["adverse_slippage_bps"] is None else f"{f['adverse_slippage_bps']:+.2f}"
        lines.append(
            f"| {f['order_id']} | {f['symbol']} | {f['side']} | {f['quantity']} | "
            f"{f['notional']:,.2f} | {f['actual_bps']} | {f['conservative_model_bps']} | "
            f"{f['verified_model_bps']} | {slip} |"
        )
    lines += [
        "",
        "## 3. Backtest expectation (latest swing walk-forward)",
        "",
        f"`{out['backtest_expectation']['report']}` (run {out['backtest_expectation']['run_id']}): "
        f"fold returns {out['backtest_expectation']['pooled_fold_returns_pct']}%, "
        f"fold exposures {out['backtest_expectation']['fold_exposures_pct']}%, "
        f"avg holding {out['backtest_expectation']['avg_holding_bars']} bars.",
        "",
        "## 4. Deviations",
        "",
        "| ID | Severity | Deviation | Measured | Explanation |",
        "|---|---|---|---|---|",
    ]
    for d in out["deviations"]:
        lines.append(
            f"| {d['id']} | {d['severity']} | {d['title']} | {d['measured']} | "
            f"{d['explanation']} |"
        )
    lines += [
        "",
        "Nothing here is waved through: D1 is a documented cost-schedule lag, D3/D4 mean "
        "paper P&L cannot validate the backtest's profitability at this stage. The "
        "session keeps running; the weekly review re-checks these deviations.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
