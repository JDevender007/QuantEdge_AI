"""Typed exceptions for QuantEdge AI.

Never swallow these silently: callers must either handle them explicitly
or let them abort the current operation with a non-zero exit / failed test.
Later phases add data/broker/risk subclasses as those modules are built.
"""


class QuantEdgeError(Exception):
    """Base class for all QuantEdge AI errors."""


class ConfigError(QuantEdgeError):
    """Configuration is missing, malformed, or unsafe."""


class DataError(QuantEdgeError):
    """Market-data problem (placeholder base for Phase 2+)."""


class DataQualityError(DataError):
    """Critical data-quality check failed; training/execution must stop."""


class ProviderError(DataError):
    """Market-data provider request/parse failure (never silently ignored)."""


class RiskError(QuantEdgeError):
    """Risk-engine rejection or unsafe risk configuration (Phase 10+)."""


class BrokerError(QuantEdgeError):
    """Broker adapter failure (Phase 11+). Paper broker only in Phase 1 plan."""


class ModelError(QuantEdgeError):
    """Model training/inference/registry failure (Phase 5+)."""
