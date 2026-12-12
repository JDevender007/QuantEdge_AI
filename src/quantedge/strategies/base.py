"""Common strategy interface + Signal schema (Phase 9).

Every strategy implements the same surface. Signals are INTENTIONS only:
they must pass the Phase 10 risk engine before any (paper) order exists.
Nothing in this package can place orders.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from quantedge.core.exceptions import DataQualityError


@dataclass(frozen=True)
class Signal:
    strategy_id: str
    symbol: str
    timestamp: object  # bar timestamp (tz-aware) the decision was made on
    direction: int  # +1 long, -1 short
    entry_ref: float
    stop_ref: float
    target_ref: float
    expected_holding_bars: int
    estimated_risk_pct: float
    expected_return_pct: float
    confidence: float
    model_version: str = "rule_v1"
    regime: str = "UNKNOWN"
    bar_index: int | None = None
    rejection_reason: str | None = None

    def __post_init__(self):
        if self.direction == 0:
            raise DataQualityError(
                "flat signals must be represented by absence/rejection, not direction=0"
            )
        if self.direction == 1 and not (self.stop_ref < self.entry_ref < self.target_ref):
            raise DataQualityError(
                "long signal requires stop < entry < target, got "
                f"stop={self.stop_ref} entry={self.entry_ref} target={self.target_ref}"
            )
        if self.direction == -1 and not (self.target_ref < self.entry_ref < self.stop_ref):
            raise DataQualityError("short signal stop/entry/target ordering invalid")
        if not (0.0 <= self.confidence <= 1.0):
            raise DataQualityError("confidence must be in [0,1] (a score, never a guarantee)")


@dataclass
class RejectedSignal:
    strategy_id: str
    symbol: str
    timestamp: object
    reason: str
    bar_index: int | None = None


class BaseStrategy(ABC):
    strategy_id: str = "base"
    model_version: str = "rule_v1"

    def __init__(self, config: dict | None = None):
        self.config: dict = dict(config or {})
        self.enabled: bool = bool(self.config.get("enabled", False))

    def initialize(self, config: dict | None = None) -> None:
        if config:
            self.config.update(config)
            self.enabled = bool(self.config.get("enabled", self.enabled))

    def validate_market_data(self, bars: pd.DataFrame, required: tuple[str, ...]) -> list[str]:
        issues: list[str] = []
        missing = [c for c in required if c not in bars.columns]
        if missing:
            return [f"missing columns: {missing}"]
        if bars.empty:
            return ["empty bar frame"]
        if bars["timestamp"].duplicated().any():
            issues.append("duplicate timestamps")
        if not bars["timestamp"].is_monotonic_increasing:
            issues.append("timestamps not sorted ascending")
        if bars[list(required)].isna().any().any():
            issues.append("NaN values in required columns (warmup rows must be handled by caller)")
        return issues

    def generate_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        return bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()

    @abstractmethod
    def generate_signal(self, features: pd.DataFrame) -> tuple[list[Signal], list[RejectedSignal]]:
        """Scan feature rows; return (accepted signals, rejections with reasons)."""

    def estimate_expected_return(self, signal: Signal, row) -> float:
        return float(signal.direction * (signal.target_ref - signal.entry_ref) / signal.entry_ref)

    def estimate_risk(self, signal: Signal, row) -> float:
        return float(abs(signal.entry_ref - signal.stop_ref) / signal.entry_ref)

    def calculate_position_size(
        self, signal: Signal, equity: float = 20_000.0, risk_fraction: float = 0.0025
    ) -> int:
        """floor(equity * risk_fraction / |entry-stop|), >= 0.

        This is the Phase 9 sizing helper only; the Phase 10 risk engine
        re-checks every size against cash/exposure/daily limits.
        """
        per_share_risk = abs(signal.entry_ref - signal.stop_ref)
        if per_share_risk <= 0 or equity <= 0:
            return 0
        return int(math.floor((equity * risk_fraction) / per_share_risk))

    def generate_exit_conditions(self, signal: Signal, row) -> dict:
        return {
            "stop_loss": signal.stop_ref,
            "take_profit": signal.target_ref,
            "max_holding_bars": signal.expected_holding_bars,
            "trailing_stop": None,
        }

    def get_strategy_status(self) -> dict:
        return {
            "strategy_id": self.strategy_id,
            "model_version": self.model_version,
            "enabled": self.enabled,
            "config": dict(self.config),
        }

    # ---- helpers for subclasses ----
    def _signal_with_estimates(
        self,
        *,
        symbol,
        timestamp,
        direction,
        entry,
        stop,
        target,
        expected_holding_bars,
        confidence,
        regime="UNKNOWN",
        bar_index=None,
        model_version=None,
    ) -> Signal:
        sig = Signal(
            strategy_id=self.strategy_id,
            symbol=symbol,
            timestamp=timestamp,
            direction=direction,
            entry_ref=float(entry),
            stop_ref=float(stop),
            target_ref=float(target),
            expected_holding_bars=int(expected_holding_bars),
            estimated_risk_pct=0.0,
            expected_return_pct=0.0,
            confidence=float(confidence),
            model_version=model_version or self.model_version,
            regime=regime,
            bar_index=bar_index,
        )
        object.__setattr__(sig, "estimated_risk_pct", self.estimate_risk(sig, None))
        object.__setattr__(sig, "expected_return_pct", self.estimate_expected_return(sig, None))
        return sig
