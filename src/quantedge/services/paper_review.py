"""Weekly forward-evidence review for the paper clock (cycle 9).

Summarizes the durable evidence produced by continuous clock runs:
per-cycle journals (``paper_clock_<run>_cycles.jsonl``, cycle 8) and the
latest state snapshot. Pure file reading — no broker, no network — so a
review is safe to run anytime, including while the clock is running.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


def _read_cycles(reports_dir: Path) -> tuple[list[dict], int]:
    entries: list[dict] = []
    malformed = 0
    for path in sorted(reports_dir.glob("paper_clock_*_cycles.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except ValueError:
                malformed += 1
    entries.sort(key=lambda e: str(e.get("timestamp") or ""))
    return entries, malformed


def _parse_ts(value) -> datetime | None:
    if value is None:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo is not None else ts.replace(tzinfo=UTC)


def summarize_paper_evidence(
    reports_dir: Path | str, snapshot_path: Path | str | None = None
) -> dict:
    """Aggregate cycles journals + snapshot into one review summary."""
    reports = Path(reports_dir)
    entries, malformed = _read_cycles(reports) if reports.is_dir() else ([], 0)
    ok = [e for e in entries if e.get("status") == "ok"]
    errors = [e for e in entries if e.get("status") == "cycle_error"]
    equities = [
        float(e["health"]["equity_inr"])
        for e in entries
        if isinstance(e.get("health"), dict) and e["health"].get("equity_inr") is not None
    ]

    summary: dict = {
        "generated_at": datetime.now(UTC).isoformat(),
        "cycles_total": len(entries),
        "cycles_ok": len(ok),
        "cycles_error": len(errors),
        "cycles_malformed_lines": malformed,
        "bars_processed_total": int(sum(int(e.get("bars_processed") or 0) for e in ok)),
        "kill_switch_cycles": int(sum(1 for e in entries if e.get("kill_switch_active"))),
        "equity_first_inr": equities[0] if equities else None,
        "equity_last_inr": equities[-1] if equities else None,
        "equity_min_inr": min(equities) if equities else None,
        "equity_max_inr": max(equities) if equities else None,
        "first_cycle_at": entries[0].get("timestamp") if entries else None,
        "last_cycle_at": entries[-1].get("timestamp") if entries else None,
        "snapshot_found": False,
        "pending_orders": [],
        "open_positions": 0,
        "closed_trades": 0,
        "realized_pnl_inr": 0.0,
        "cash_inr": None,
        "incidents_by_type": {},
    }

    snap_path = Path(snapshot_path) if snapshot_path else reports / "clock_state.json"
    if snap_path.is_file():
        state = json.loads(snap_path.read_text(encoding="utf-8"))
        service = state.get("service", {})
        broker = service.get("broker", {})
        saved_at = _parse_ts(state.get("saved_at"))
        summary["snapshot_found"] = True
        summary["snapshot_saved_at"] = state.get("saved_at")
        pending = []
        for order in broker.get("orders", []):
            if str(order.get("status")) not in ("PENDING", "PARTIALLY_FILLED"):
                continue
            created = _parse_ts(order.get("created_at"))
            age_days = (
                round((saved_at - created).total_seconds() / 86400.0, 2)
                if saved_at and created
                else None
            )
            pending.append(
                {
                    "symbol": order.get("symbol"),
                    "side": order.get("side"),
                    "quantity": order.get("quantity"),
                    "created_at": order.get("created_at"),
                    "age_days_at_snapshot": age_days,
                }
            )
        summary["pending_orders"] = pending
        summary["open_positions"] = len(broker.get("positions") or {})
        closed = broker.get("closed_trades") or []
        summary["closed_trades"] = len(closed)
        summary["realized_pnl_inr"] = round(
            float(sum(float(t.get("pnl_inr") or 0.0) for t in closed)), 2
        )
        summary["cash_inr"] = broker.get("cash_inr")
        summary["incidents_by_type"] = dict(
            Counter(str(i.get("type")) for i in (service.get("incidents") or []))
        )
    return summary


def render_markdown(summary: dict) -> str:
    equities = summary.get("equity_last_inr")
    lines = [
        "# Paper Forward-Evidence Review",
        "",
        f"- Generated: {summary['generated_at']}",
        f"- Cycles: {summary['cycles_total']} total "
        f"({summary['cycles_ok']} ok, {summary['cycles_error']} errors, "
        f"{summary['cycles_malformed_lines']} malformed lines)",
        f"- Bars processed (ok cycles): {summary['bars_processed_total']}",
        f"- Kill-switch-active cycles: {summary['kill_switch_cycles']}",
        f"- Cycle window: {summary['first_cycle_at']} -> {summary['last_cycle_at']}",
        f"- Equity INR: first={summary['equity_first_inr']} "
        f"last={equities} min={summary['equity_min_inr']} max={summary['equity_max_inr']}",
        f"- Snapshot: found={summary['snapshot_found']} "
        f"saved_at={summary.get('snapshot_saved_at')}",
        f"- Pending orders: {len(summary['pending_orders'])} | "
        f"Open positions: {summary['open_positions']} | "
        f"Closed trades: {summary['closed_trades']} | "
        f"Realized PnL INR: {summary['realized_pnl_inr']}",
        f"- Cash INR: {summary['cash_inr']}",
        f"- Incidents by type: {summary['incidents_by_type'] or '{}'}",
        "",
        "## Pending orders at snapshot",
        "",
    ]
    if summary["pending_orders"]:
        for o in summary["pending_orders"]:
            lines.append(
                f"- {o['symbol']} {o['side']} qty={o['quantity']} "
                f"created={o['created_at']} age_days={o['age_days_at_snapshot']}"
            )
    else:
        lines.append("- (none)")
    lines += [
        "",
        "Paper simulation only — no real orders were placed. "
        "Evidence is forward (post-implementation) only; "
        "backtest results are not counted here.",
        "",
    ]
    return "\n".join(lines)


def write_review(
    reports_dir: Path | str, snapshot_path: Path | str | None = None
) -> tuple[Path, dict]:
    reports = Path(reports_dir)
    reports.mkdir(parents=True, exist_ok=True)
    summary = summarize_paper_evidence(reports, snapshot_path)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = reports / f"paper_review_{stamp}.md"
    path.write_text(render_markdown(summary), encoding="utf-8")
    return path, summary
