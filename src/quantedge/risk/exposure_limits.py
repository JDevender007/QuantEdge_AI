"""Exposure limit checks (Phase 10). Sector map is research-grade general
classification - verify against exchange industry classification before
any paper/live use."""

from __future__ import annotations

SECTOR_MAP = {
    "RELIANCE": "Energy",
    "TCS": "IT",
    "HDFCBANK": "Financials",
    "INFY": "IT",
    "ICICIBANK": "Financials",
    "^NSEI": "Index",
}


def check_exposure(
    *,
    equity_inr: float,
    current_gross_exposure_inr: float,
    new_notional_inr: float,
    max_gross_exposure_pct: float,
    symbol: str,
    current_sector_exposure_inr: float,
    max_sector_exposure_pct: float,
) -> list[str]:
    reasons: list[str] = []
    if equity_inr > 0:
        if (current_gross_exposure_inr + new_notional_inr) > max_gross_exposure_pct * equity_inr:
            reasons.append("gross_exposure_limit_exceeded")
        if (current_sector_exposure_inr + new_notional_inr) > max_sector_exposure_pct * equity_inr:
            reasons.append("sector_exposure_limit_exceeded")
    return reasons
