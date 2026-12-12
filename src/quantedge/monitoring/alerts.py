"""Alert evaluation over health-check results (Phase 13)."""

from __future__ import annotations


def evaluate_alerts(health_report: dict) -> list[dict]:
    alerts: list[dict] = []
    for check in health_report.get("checks", []):
        if check["status"] == "fail":
            alerts.append(
                {"severity": "critical", "check": check["name"], "message": check["detail"]}
            )
        elif check["status"] == "warn":
            alerts.append(
                {"severity": "warning", "check": check["name"], "message": check["detail"]}
            )
    if health_report.get("status") == "fail":
        alerts.append(
            {
                "severity": "critical",
                "check": "overall",
                "message": "system health is failing; investigate before any session",
            }
        )
    return alerts
