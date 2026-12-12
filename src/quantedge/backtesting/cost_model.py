"""Indian equity cost model (Phase 10) - configurable research assumptions.

calculate_costs() is pure arithmetic over config/costs.yaml. Rates are
ASSUMPTIONS for research sensitivity analysis, not a broker tariff or
statutory advice; verify current charges before paper/live trading.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from quantedge.core.exceptions import ConfigError


@dataclass(frozen=True)
class ModeCosts:
    brokerage_pct: float = 0.0005
    brokerage_cap_inr: float = 20.0
    exchange_txn_pct: float = 0.0000297
    sebi_pct: float = 0.0001
    stamp_pct_buy_only: float = 0.00015
    gst_pct: float = 0.18
    stt_pct_per_side: float = 0.0  # delivery: applied both sides
    stt_pct_on_sell_only: float = 0.0  # intraday: applied on sell side


@dataclass(frozen=True)
class CostConfig:
    delivery: ModeCosts = ModeCosts(stt_pct_per_side=0.001)
    intraday: ModeCosts = ModeCosts(stamp_pct_buy_only=0.00003, stt_pct_on_sell_only=0.00025)
    slippage_bps_per_side: float = 5.0
    half_spread_bps: float = 2.0
    max_participation_pct_of_bar_volume: float = 0.05

    def mode(self, mode: str) -> ModeCosts:
        if mode == "delivery":
            return self.delivery
        if mode == "intraday":
            return self.intraday
        raise ConfigError(f"Unknown cost mode {mode!r}; expected delivery|intraday")


@dataclass(frozen=True)
class CostBreakdown:
    brokerage_inr: float
    stt_inr: float
    exchange_inr: float
    sebi_inr: float
    stamp_inr: float
    gst_inr: float

    @property
    def total_inr(self) -> float:
        return (
            self.brokerage_inr
            + self.stt_inr
            + self.exchange_inr
            + self.sebi_inr
            + self.stamp_inr
            + self.gst_inr
        )


def calculate_costs(
    side: str, quantity: int, price: float, mode: str, config: CostConfig
) -> CostBreakdown:
    if quantity <= 0 or price <= 0:
        return CostBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    m = config.mode(mode)
    notional = abs(quantity) * price
    brokerage = min(m.brokerage_cap_inr, m.brokerage_pct * notional)
    stt = m.stt_pct_per_side * notional
    if side == "sell":
        stt += m.stt_pct_on_sell_only * notional
    exchange = m.exchange_txn_pct * notional
    sebi = m.sebi_pct * notional
    stamp = m.stamp_pct_buy_only * notional if side == "buy" else 0.0
    gst = m.gst_pct * (brokerage + exchange)
    return CostBreakdown(brokerage, stt, exchange, sebi, stamp, gst)


def load_cost_config(config_dir: Path | str) -> CostConfig:
    path = Path(config_dir) / "costs.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    def _mode(name: str, **defaults) -> ModeCosts:
        raw = dict(data.get(name, {}))
        # rename gst key from yaml to dataclass field BEFORE unknown-key check
        if "gst_pct_on_brokerage_and_exchange" in raw:
            raw["gst_pct"] = raw.pop("gst_pct_on_brokerage_and_exchange")
        known = set(ModeCosts.__dataclass_fields__)
        unknown = set(raw) - known
        if unknown:
            raise ConfigError(f"Unknown {name} cost keys: {sorted(unknown)}")
        merged = {**defaults, **raw}
        return ModeCosts(**merged)

    slip = data.get("slippage", {}) or {}
    liq = data.get("liquidity", {}) or {}
    return CostConfig(
        delivery=_mode("delivery"),
        intraday=_mode("intraday"),
        slippage_bps_per_side=float(slip.get("slippage_bps_per_side", 5.0)),
        half_spread_bps=float(slip.get("half_spread_bps", 2.0)),
        max_participation_pct_of_bar_volume=float(
            liq.get("max_participation_pct_of_bar_volume", 0.05)
        ),
    )
