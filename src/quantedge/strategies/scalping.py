"""Scalping strategy: HARD DISABLED in Phase 9.

Scalping cannot be simulated honestly without licensed tick data and
market depth (bid/ask, queue position, partial fills, latency). Daily or
minute candles must never be used to fake it. This module exists so the
selector/status surfaces report `disabled_missing_tick_data` explicitly
instead of silently doing nothing.
"""

from __future__ import annotations

import pandas as pd

from quantedge.strategies.base import BaseStrategy, RejectedSignal, Signal

DISABLED_REASON = "scalping_disabled_missing_tick_data"


class ScalpingStrategy(BaseStrategy):
    strategy_id = "scalping"
    model_version = "scalping_not_implemented"

    def __init__(self, config: dict | None = None):
        super().__init__(config)
        # Fail-closed regardless of config file content.
        self.enabled = False

    def initialize(self, config: dict | None = None) -> None:
        super().initialize(config)
        self.enabled = False

    def generate_signal(self, features: pd.DataFrame) -> tuple[list[Signal], list[RejectedSignal]]:
        rejected = [
            RejectedSignal(
                self.strategy_id,
                str(row.get("symbol", "UNKNOWN")),
                row.get("timestamp"),
                DISABLED_REASON,
                int(idx),
            )
            for idx, row in features.iterrows()
        ]
        return [], rejected

    def get_strategy_status(self) -> dict:
        status = super().get_strategy_status()
        status["enabled"] = False
        status["disabled_reason"] = DISABLED_REASON
        status["requirements"] = [
            "licensed tick data",
            "market depth (bid/ask + quantities)",
            "spread/slippage/queue modelling",
            "partial-fill modelling",
            "latency measurement",
            "broker execution review",
        ]
        return status
