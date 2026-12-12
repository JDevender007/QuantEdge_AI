"""Structured logging setup (stdlib only in Phase 1).

Format: timestamp(level=UTC, ISO-8601) level logger message.
Never log secrets, tokens, or credentials.
"""

from __future__ import annotations

import logging as stdlib_logging
import sys
from datetime import UTC, datetime

_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def setup_logging(level: str = "INFO") -> stdlib_logging.Logger:
    """Configure root logging once and return the quantedge logger."""
    resolved = getattr(stdlib_logging, level.upper(), stdlib_logging.INFO)
    handler = stdlib_logging.StreamHandler(sys.stderr)
    handler.setFormatter(stdlib_logging.Formatter(_FORMAT))
    root = stdlib_logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(resolved)
    return stdlib_logging.getLogger("quantedge")


def get_logger(name: str) -> stdlib_logging.Logger:
    """Return a namespaced logger, e.g. get_logger(__name__)."""
    return stdlib_logging.getLogger(name)


def utc_now_iso() -> str:
    """Timezone-aware UTC timestamp in ISO-8601 (canonical storage form)."""
    return datetime.now(UTC).isoformat()
