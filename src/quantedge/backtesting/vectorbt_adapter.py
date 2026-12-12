"""VectorBT rapid-exploration path (Phase 10 Path A).

VectorBT is optional in this environment: if it is not installed, this
adapter reports that explicitly instead of pretending a run happened.
The event-driven engine (Path B) is the primary, auditable path.
"""

from __future__ import annotations

import importlib.util


def vectorbt_available() -> bool:
    return importlib.util.find_spec("vectorbt") is not None


def run_vectorbt_exploration(bars, signals: list[int]) -> dict:
    """Very small smoke wrapper used only when vectorbt is installed."""
    if not vectorbt_available():
        return {
            "status": "unavailable",
            "reason": "vectorbt not installed in shared env; Path B event engine is primary",
        }
    import vectorbt as vbt  # local import by design

    close = bars["close"]
    entries = vbt.signals.SignalsIndex.from_array([s > 0 for s in signals])
    exits = vbt.signals.SignalsIndex.from_array([s < 0 for s in signals])
    pf = vbt.Portfolio.from_signals(close, entries, exits, fees=0.001)
    return {"status": "ok", "total_return_pct": float(pf.total_return())}
