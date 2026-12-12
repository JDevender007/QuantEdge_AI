"""Kill switch (Phase 10): fail-closed halt with explicit reactivation."""

from __future__ import annotations

from datetime import UTC, datetime


class KillSwitch:
    def __init__(self):
        self.active: bool = False
        self.trigger_reason: str | None = None
        self.triggered_at: str | None = None

    def trip(self, reason: str) -> None:
        if not self.active:
            self.active = True
            self.trigger_reason = reason
            self.triggered_at = datetime.now(UTC).isoformat()

    def reset(self, authorization: str) -> bool:
        """Explicit reactivation only. Empty authorization is refused."""
        if not authorization or not authorization.strip():
            return False
        self.active = False
        self.trigger_reason = None
        self.triggered_at = None
        return True

    def status(self) -> dict:
        return {
            "active": self.active,
            "reason": self.trigger_reason,
            "triggered_at": self.triggered_at,
        }
