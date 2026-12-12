"""Position/order reconciliation (Phase 11).

Expected positions are recomputed independently from the broker's own
fill ledger (all FILLED/PARTIAL fills: buys +, sells -). Any difference
vs the broker's live position book is reported as a mismatch - this is
the check that catches ledger corruption or missed fills.
"""

from __future__ import annotations

from quantedge.execution.paper_broker import PaperBroker


def expected_positions_from_fills(broker: PaperBroker) -> dict[str, int]:
    expected: dict[str, int] = {}
    for order in broker.get_orders():
        for fill in order.fills:
            signed = fill["quantity"] if order.side == "buy" else -fill["quantity"]
            expected[order.symbol] = expected.get(order.symbol, 0) + signed
    return {s: q for s, q in expected.items() if q != 0}


def reconcile(broker: PaperBroker) -> dict:
    expected = expected_positions_from_fills(broker)
    actual = {sym: pos.quantity for sym, pos in broker.positions.items() if pos.quantity != 0}
    mismatches = []
    for symbol in sorted(set(expected) | set(actual)):
        e, a = expected.get(symbol, 0), actual.get(symbol, 0)
        if e != a:
            mismatches.append(
                {"symbol": symbol, "expected_quantity": int(e), "actual_quantity": int(a)}
            )
    # order ledger sanity: filled quantities never exceed order quantities
    ledger_issues = []
    for order in broker.get_orders():
        if order.filled_quantity > order.quantity or order.filled_quantity < 0:
            ledger_issues.append(
                {"order_id": order.order_id, "issue": "filled_quantity_out_of_range"}
            )
        if order.status == "FILLED" and order.remaining != 0:
            ledger_issues.append(
                {"order_id": order.order_id, "issue": "filled_but_remaining_nonzero"}
            )
    return {
        "status": "ok" if not mismatches and not ledger_issues else "mismatch",
        "mismatches": mismatches,
        "ledger_issues": ledger_issues,
        "expected_positions": expected,
        "actual_positions": actual,
    }
