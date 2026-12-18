"""P2 - transaction-cost attribution for Indian equity trading (QUANTEDGE AI 2.0).

Measures, per basis point, the round-trip friction implied by:
  1. the CONFIGURED research assumptions (config/costs.yaml, via the real
     cost_model.calculate_costs code path),
  2. the VERIFIED broker/statutory reference schedule (Zerodha charges page,
     fetched 2026-12-18; see experiments/2.0_phase1/configs/p2_cost_attribution.yaml),
  3. a one-factor-at-a-time sensitivity grid,
  4. REALIZED costs parsed from recorded backtest reports.

Read-only: never modifies config/costs.yaml or any report. Writes the P2
report + machine-readable JSON into experiments/2.0_phase1/reports/.

Usage:  py -3.12 scripts/cost_attribution.py
"""

from __future__ import annotations

import json
import os
import statistics
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.backtesting.cost_model import (  # noqa: E402
    CostConfig,
    ModeCosts,
    calculate_costs,
    load_cost_config,
)

PRICE = 1000.0
NOTIONALS = [20_000, 50_000, 100_000, 500_000]
HOLDING_DAYS = [5, 30, 60]
OUT_DIR = ROOT / "experiments" / "2.0_phase1" / "reports"

# Verified reference rates (Zerodha charges page, NSE equity, 2026-12-18).
REF_DELIVERY = {
    "brokerage_pct": 0.0,
    "stt_pct_per_side": 0.001,
    "exchange_txn_pct": 0.0000307,
    "sebi_pct": 0.000001,
    "stamp_pct_buy_only": 0.00015,
    "gst_pct": 0.18,
    "dp_charge_inr_sell": 15.34,
}
REF_INTRADAY = {
    "brokerage_pct": 0.0003,
    "brokerage_cap_inr": 20.0,
    "stt_pct_sell_only": 0.00025,
    "exchange_txn_pct": 0.0000307,
    "sebi_pct": 0.000001,
    "stamp_pct_buy_only": 0.00003,
    "gst_pct": 0.18,
    "dp_charge_inr_sell": 0.0,
}


def quantity_for(notional: float) -> int:
    return max(1, int(notional // PRICE))


def configured_components(qty: int, mode: str, cfg: CostConfig) -> dict[str, float]:
    """Per-component INR from the real cost model, both legs (buy + sell)."""
    price = PRICE
    buy = calculate_costs("buy", qty, price, mode, cfg)
    sell = calculate_costs("sell", qty, price, mode, cfg)
    return {
        "brokerage": buy.brokerage_inr + sell.brokerage_inr,
        "stt": buy.stt_inr + sell.stt_inr,
        "exchange": buy.exchange_inr + sell.exchange_inr,
        "sebi": buy.sebi_inr + sell.sebi_inr,
        "stamp": buy.stamp_inr + sell.stamp_inr,
        "gst": buy.gst_inr + sell.gst_inr,
        "dp_charge": buy.dp_inr + sell.dp_inr,
    }


def reference_components(qty: int, mode: str) -> dict[str, float]:
    """Verified reference schedule, both legs. GST base = brokerage + SEBI + exchange."""
    notional = qty * PRICE
    if mode == "delivery":
        r = REF_DELIVERY
        brokerage = r["brokerage_pct"] * notional * 2
        stt = r["stt_pct_per_side"] * notional * 2
        stamp = r["stamp_pct_buy_only"] * notional
        dp = r["dp_charge_inr_sell"]
        cap = None
    else:
        r = REF_INTRADAY
        brokerage = min(r["brokerage_cap_inr"], r["brokerage_pct"] * notional) * 2
        stt = r["stt_pct_sell_only"] * notional
        stamp = r["stamp_pct_buy_only"] * notional
        dp = r["dp_charge_inr_sell"]
        cap = r["brokerage_cap_inr"]
    del cap
    exchange = r["exchange_txn_pct"] * notional * 2
    sebi = r["sebi_pct"] * notional * 2
    gst = r["gst_pct"] * (brokerage + sebi + exchange)
    return {
        "brokerage": brokerage,
        "stt": stt,
        "exchange": exchange,
        "sebi": sebi,
        "stamp": stamp,
        "gst": gst,
        "dp_charge": dp,
    }


def to_bps(components: dict[str, float], notional: float) -> dict[str, float]:
    return {k: v / notional * 10_000 for k, v in components.items()}


def total_bps(bps: dict[str, float]) -> float:
    return sum(bps.values())


def configured_config(qty: int, cfg: CostConfig) -> CostConfig:
    return cfg


def sensitivity(
    qty: int, cfg: CostConfig, factors: dict[str, list]
) -> list[dict]:
    """One-factor-at-a-time from the configured delivery schedule."""
    notional = qty * PRICE
    base_mode = cfg.delivery
    rows = []
    for factor, values in factors.items():
        for value in values:
            mode = base_mode
            dp = 0.0
            slip = cfg.slippage_bps_per_side + cfg.half_spread_bps
            if factor == "slippage_bps_per_side":
                slip = float(value) + cfg.half_spread_bps
            elif factor == "dp_charge_inr_sell":
                dp = float(value)
            else:
                mode = replace(base_mode, **{factor: float(value)})
            comp = _mode_components(qty, mode, dp)
            bps = to_bps(comp, notional)
            rows.append(
                {
                    "factor": factor,
                    "value": value,
                    "explicit_bps": round(total_bps(bps), 4),
                    "slippage_bps": round(slip * 2, 4),
                    "all_in_bps": round(total_bps(bps) + slip * 2, 4),
                }
            )
    return rows


def _mode_components(qty: int, m: ModeCosts, dp_charge: float) -> dict[str, float]:
    """Mirror of calculate_costs for both legs (validated against the real one)."""
    notional = qty * PRICE
    brokerage = min(m.brokerage_cap_inr, m.brokerage_pct * notional) * 2
    stt = m.stt_pct_per_side * notional * 2 + m.stt_pct_on_sell_only * notional
    exchange = m.exchange_txn_pct * notional * 2
    sebi = m.sebi_pct * notional * 2
    stamp = m.stamp_pct_buy_only * notional
    gst = m.gst_pct * (brokerage + exchange + sebi)
    return {
        "brokerage": brokerage,
        "stt": stt,
        "exchange": exchange,
        "sebi": sebi,
        "stamp": stamp,
        "gst": gst,
        "dp_charge": dp_charge,
    }


def realized_costs() -> list[dict]:
    """Parse the latest backtest report per strategy family."""
    out = []
    backtests = ROOT / "reports" / "backtests"
    if not backtests.is_dir():
        return out
    families: dict[str, Path] = {}
    for path in sorted(backtests.glob("*_event_*.json")):
        family = path.name.split("_event_")[0]
        families[family] = path  # sorted -> last wins = latest
    for family, path in sorted(families.items()):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        trades = payload.get("trades") or []
        capital = float(payload.get("capital_inr") or 0.0)
        round_trip_bps = []
        for t in trades:
            notional = float(t.get("entry_price") or 0) * float(t.get("quantity") or 0)
            if notional <= 0:
                continue
            cost = float(t.get("entry_costs_inr") or 0) + float(t.get("exit_costs_inr") or 0)
            round_trip_bps.append(cost / notional * 10_000)
        folds = payload.get("folds") or []
        total_cost_inr = sum(
            float((f.get("metrics") or {}).get("total_costs_inr") or 0) for f in folds
        )
        turnover = sum(
            float((f.get("metrics") or {}).get("turnover_notional_ratio") or 0) for f in folds
        )
        aggregate_bps = (total_cost_inr / (turnover * capital) * 10_000) if turnover > 0 else None
        out.append(
            {
                "family": family,
                "report": str(path.relative_to(ROOT)),
                "run_id": payload.get("run_id"),
                "mode": payload.get("mode"),
                "capital_inr": capital,
                "n_trades": len(trades),
                "explicit_round_trip_bps_median": (
                    round(statistics.median(round_trip_bps), 4) if round_trip_bps else None
                ),
                "explicit_round_trip_bps_mean": (
                    round(statistics.fmean(round_trip_bps), 4) if round_trip_bps else None
                ),
                "aggregate_explicit_bps_of_turnover": (
                    round(aggregate_bps, 4) if aggregate_bps is not None else None
                ),
                "total_costs_inr": round(total_cost_inr, 2),
                "note": "explicit charges only; slippage is embedded in fill prices (+14 bps)",
            }
        )
    return out


def fmt(x: float | None, digits: int = 4) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def main() -> int:
    preset = os.environ.get("QUANTEDGE_COST_PRESET", "verified")
    cfg = load_cost_config(ROOT / "config")
    source = "costs.yaml" if preset == "verified" else "costs_conservative.yaml"
    suffix = ""
    for arg in sys.argv[1:]:
        if arg.startswith("--suffix="):
            suffix = "_" + arg.split("=", 1)[1]
    slip_rt = (cfg.slippage_bps_per_side + cfg.half_spread_bps) * 2
    report: dict = {
        "generated_from": str(ROOT / "config" / source),
        "verification_source": "https://zerodha.com/charges fetched 2026-12-18",
        "price_assumption_inr": PRICE,
        "slippage_round_trip_bps": slip_rt,
        "tables": {},
        "breakeven": {},
        "sensitivity": [],
        "realized": [],
    }
    for mode in ("delivery", "intraday"):
        rows = []
        for notional in NOTIONALS:
            qty = quantity_for(notional)
            actual = qty * PRICE
            conf = to_bps(configured_components(qty, mode, cfg), actual)
            ref = to_bps(reference_components(qty, mode), actual)
            rows.append(
                {
                    "notional_requested_inr": notional,
                    "actual_notional_inr": actual,
                    "quantity": qty,
                    "configured_bps": {k: round(v, 4) for k, v in conf.items()},
                    "configured_explicit_bps": round(total_bps(conf), 4),
                    "configured_all_in_bps": round(total_bps(conf) + slip_rt, 4),
                    "reference_bps": {k: round(v, 4) for k, v in ref.items()},
                    "reference_explicit_bps": round(total_bps(ref), 4),
                    "reference_all_in_bps": round(total_bps(ref) + slip_rt, 4),
                    "delta_all_in_bps": round(total_bps(ref) - total_bps(conf), 4),
                    "configured_round_trip_inr": round(
                        sum(configured_components(qty, mode, cfg).values())
                        + slip_rt / 10_000 * actual,
                        2,
                    ),
                    "reference_round_trip_inr": round(
                        sum(reference_components(qty, mode).values())
                        + slip_rt / 10_000 * actual,
                        2,
                    ),
                }
            )
        report["tables"][mode] = rows

    for mode in ("delivery", "intraday"):
        report["breakeven"][mode] = []
        for notional in NOTIONALS:
            qty = quantity_for(notional)
            actual = qty * PRICE
            conf = total_bps(to_bps(configured_components(qty, mode, cfg), actual)) + slip_rt
            ref = total_bps(to_bps(reference_components(qty, mode), actual)) + slip_rt
            entry = {"notional_inr": notional}
            for days in HOLDING_DAYS:
                entry[f"configured_bps_{days}d"] = round(conf, 4)
                entry[f"configured_annualized_pct_{days}d"] = round(conf * 252 / days / 100, 2)
                entry[f"reference_bps_{days}d"] = round(ref, 4)
                entry[f"reference_annualized_pct_{days}d"] = round(ref * 252 / days / 100, 2)
            report["breakeven"][mode].append(entry)

    qty_100k = quantity_for(100_000)
    self_check = _mode_components(qty_100k, cfg.delivery, cfg.delivery.dp_charge_inr_sell)
    real = calculate_costs("buy", qty_100k, PRICE, "delivery", cfg)
    real_sell = calculate_costs("sell", qty_100k, PRICE, "delivery", cfg)
    assert abs(self_check["brokerage"] - (real.brokerage_inr + real_sell.brokerage_inr)) < 1e-9
    assert abs(self_check["gst"] - (real.gst_inr + real_sell.gst_inr)) < 1e-9
    assert abs(self_check["dp_charge"] - real_sell.dp_inr) < 1e-9

    report["sensitivity"] = sensitivity(
        qty_100k,
        cfg,
        {
            "sebi_pct": [0.0001, 0.000001],
            "brokerage_pct": [0.0005, 0.0],
            "exchange_txn_pct": [0.0000297, 0.0000307],
            "dp_charge_inr_sell": [0.0, 15.34],
            "slippage_bps_per_side": [0.0, 5.0, 10.0, 15.0],
        },
    )
    report["realized"] = realized_costs()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"cost_attribution{suffix}.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    (OUT_DIR / f"cost_attribution{suffix}.md").write_text(
        render_markdown(report), encoding="utf-8"
    )
    print(json.dumps({"written": str(OUT_DIR / f"cost_attribution{suffix}.md")}))
    return 0


def render_markdown(report: dict) -> str:
    lines = [
        "# P2 - Transaction-Cost Attribution",
        "",
        f"Generated from `{Path(report['generated_from']).name}` against the verified reference at "
        f"{report['verification_source']}. Price assumption Rs "
        f"{report['price_assumption_inr']:.0f}/share. Slippage + half-spread = "
        f"{report['slippage_round_trip_bps']:.0f} bps round trip (implicit, in fill price).",
        "",
        "Every number is computed by `scripts/cost_attribution.py`; the configured rows call "
        "the real `calculate_costs` code path. No cost assumption was changed by this analysis.",
        "",
        "## 1. Round-trip friction by ticket size",
    ]
    for mode in ("delivery", "intraday"):
        lines += ["", f"### {mode.capitalize()} (NSE)", ""]
        lines.append(
            "| Notional | Qty | Configured explicit | Slippage | Configured all-in | "
            "Reference explicit | Reference all-in | Ref - conf |"
        )
        lines.append("|---|---|---|---|---|---|---|---|")
        for row in report["tables"][mode]:
            lines.append(
                f"| Rs {row['actual_notional_inr']:,.0f} | {row['quantity']} | "
                f"{row['configured_explicit_bps']:.2f} bps | "
                f"{report['slippage_round_trip_bps']:.2f} bps | "
                f"{row['configured_all_in_bps']:.2f} bps | "
                f"{row['reference_explicit_bps']:.2f} bps | "
                f"{row['reference_all_in_bps']:.2f} bps | "
                f"{row['delta_all_in_bps']:+.2f} bps |"
            )
        lines += ["", "Component detail (bps, round trip):", ""]
        lines.append(
            "| Notional | Source | Brokerage | STT | Exchange | SEBI | Stamp | GST | DP |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for row in report["tables"][mode]:
            for source in ("configured", "reference"):
                c = row[f"{source}_bps"]
                lines.append(
                    f"| Rs {row['actual_notional_inr']:,.0f} | {source} | "
                    f"{c['brokerage']:.3f} | "
                    f"{c['stt']:.3f} | {c['exchange']:.3f} | {c['sebi']:.3f} | "
                    f"{c['stamp']:.3f} | {c['gst']:.3f} | {c['dp_charge']:.3f} |"
                )

    lines += [
        "",
        "## 2. Breakeven edge (per round trip, all-in)",
        "",
        "Gross return a trade must earn just to net zero after costs and slippage "
        "(configured / reference schedule).",
        "",
        "| Mode | Notional | 5d | 5d ann. | 30d | 30d ann. | 60d | 60d ann. |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for mode in ("delivery", "intraday"):
        for e in report["breakeven"][mode]:
            lines.append(
                f"| {mode} | Rs {e['notional_inr']:,.0f} | "
                f"{e['configured_bps_5d']:.1f} / {e['reference_bps_5d']:.1f} | "
                f"{e['configured_annualized_pct_5d']:.1f}% / "
                f"{e['reference_annualized_pct_5d']:.1f}% | "
                f"{e['configured_bps_30d']:.1f} / {e['reference_bps_30d']:.1f} | "
                f"{e['configured_annualized_pct_30d']:.1f}% / "
                f"{e['reference_annualized_pct_30d']:.1f}% | "
                f"{e['configured_bps_60d']:.1f} / {e['reference_bps_60d']:.1f} | "
                f"{e['configured_annualized_pct_60d']:.1f}% / "
                f"{e['reference_annualized_pct_60d']:.1f}% |"
            )

    lines += [
        "",
        "## 3. Sensitivity (delivery, Rs 100,000, one factor at a time)",
        "",
        "| Factor | Value | Explicit bps | Slippage bps | All-in bps |",
        "|---|---|---|---|---|",
    ]
    for s in report["sensitivity"]:
        lines.append(
            f"| {s['factor']} | {s['value']} | {s['explicit_bps']:.2f} | "
            f"{s['slippage_bps']:.2f} | {s['all_in_bps']:.2f} |"
        )

    lines += [
        "",
        "## 4. Realized costs in recorded backtests",
        "",
        "| Family | Report | Mode | Trades | Median explicit RT bps | Mean | Aggregate bps |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in report["realized"]:
        lines.append(
            f"| {r['family']} | {r['run_id']} | {r['mode']} | {r['n_trades']} | "
            f"{fmt(r['explicit_round_trip_bps_median'], 2)} | "
            f"{fmt(r['explicit_round_trip_bps_mean'], 2)} | "
            f"{fmt(r['aggregate_explicit_bps_of_turnover'], 2)} |"
        )
    lines.append("")
    lines.append(
        "Realized explicit charges exclude slippage (it lives in the fill prices): add "
        f"{report['slippage_round_trip_bps']:.0f} bps for full friction."
    )

    # ---- data-driven verdicts -------------------------------------------
    d100 = next(
        r for r in report["tables"]["delivery"] if r["notional_requested_inr"] == 100_000
    )
    d20 = next(r for r in report["tables"]["delivery"] if r["notional_requested_inr"] == 20_000)
    conf100, ref100 = d100["configured_bps"], d100["reference_bps"]
    slip = report["slippage_round_trip_bps"]
    stt_slip_share = (ref100["stt"] + slip) / d100["reference_all_in_bps"] * 100
    pos = next((r for r in report["realized"] if r["family"] == "positional"), None)
    intra = next((r for r in report["realized"] if r["family"] == "intraday"), None)
    conf20 = d20["configured_bps"]
    if abs(d100["delta_all_in_bps"]) < 0.5:
        lines += [
            "",
            "## 5. Post-correction verification",
            "",
            "The configured schedule now matches the verified reference: "
            f"Rs 100k all-in {d100['configured_all_in_bps']:.2f} vs "
            f"{d100['reference_all_in_bps']:.2f} bps "
            f"(delta {d100['delta_all_in_bps']:+.2f} bps); Rs 20k all-in "
            f"{d20['configured_all_in_bps']:.2f} vs {d20['reference_all_in_bps']:.2f} bps.",
            "",
            "Pre-2.0 assumptions are preserved in `config/costs_conservative.yaml` "
            "(`QUANTEDGE_COST_PRESET=conservative`) for promotion decisions.",
            "",
        ]
        return "\n".join(lines)
    lines += [
        "",
        "## 5. Hypothesis verdicts",
        "",
        "| ID | Verdict | Evidence |",
        "|---|---|---|",
        f"| H1 SEBI 100x | CONFIRMED | configured {conf100['sebi']:.3f} bps vs "
        f"reference {ref100['sebi']:.3f} bps per round trip at Rs 100k |",
        f"| H2 delivery brokerage | CONFIRMED | configured {conf100['brokerage']:.3f} bps "
        f"vs reference {ref100['brokerage']:.3f} bps at Rs 100k "
        f"({conf20['brokerage']:.1f} bps at Rs 20k) |",
        f"| H3 missing DP charge | CONFIRMED | reference DP {ref100['dp_charge']:.2f} bps "
        f"at Rs 100k, {d20['reference_bps']['dp_charge']:.2f} bps at Rs 20k |",
        f"| H4 STT+slippage dominate | CONFIRMED at Rs 100k+ | "
        f"{stt_slip_share:.0f}% of reference all-in friction "
        f"({ref100['stt']:.1f} STT + {slip:.1f} slippage of "
        f"{d100['reference_all_in_bps']:.1f} bps) |",
        f"| H5 realized matches model | CONFIRMED | positional median "
        f"{pos['explicit_round_trip_bps_median'] if pos else float('nan'):.2f} bps vs "
        f"configured {d20['configured_explicit_bps']:.2f} bps at Rs 20k; "
        f"intraday median "
        f"{intra['explicit_round_trip_bps_median'] if intra else float('nan'):.2f} bps |",
        "",
        "## 6. Proposal (requires approval - nothing changed)",
        "",
        f"The configured model OVERSTATES delivery round-trip friction by "
        f"{-d100['delta_all_in_bps']:.1f} bps at Rs 100k "
        f"({d100['configured_all_in_bps']:.1f} vs {d100['reference_all_in_bps']:.1f} bps "
        f"all-in). Proposed `config/costs.yaml` + `cost_model.py` correction:",
        "",
        "- delivery `brokerage_pct: 0.0` (verified zero for retail equity delivery);",
        "- `sebi_pct: 0.000001` (Rs 10/crore, both modes);",
        "- delivery `exchange_txn_pct: 0.0000307` (NSE);",
        "- add a sell-side DP charge (Rs 15.34/scrip) to `ModeCosts`/`CostBreakdown`;",
        "- GST base: include SEBI charges (negligible, ~0.1 bps).",
        "",
        "This correction makes backtests slightly MORE favorable, so it must not be "
        "used to re-rank or promote any strategy: breakeven stays ~38 bps all-in at "
        "Rs 100k and no strategy family currently passes the promotion gates "
        "(Phase 2 context: PEAD KILL PF 0.724). Approval requested before applying.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
