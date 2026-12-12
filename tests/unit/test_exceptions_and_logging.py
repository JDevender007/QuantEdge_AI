"""Exceptions hierarchy and logging setup."""

import logging

from quantedge.core.exceptions import ConfigError, QuantEdgeError
from quantedge.core.logging import get_logger, setup_logging, utc_now_iso


def test_exception_hierarchy():
    assert issubclass(ConfigError, QuantEdgeError)
    try:
        raise ConfigError("bad config")
    except QuantEdgeError as exc:
        assert "bad config" in str(exc)


def test_setup_logging_returns_quantedge_logger():
    logger = setup_logging("INFO")
    assert logger.name == "quantedge"
    assert logging.getLogger().level == logging.INFO
    assert get_logger("quantedge.core").name == "quantedge.core"


def test_utc_now_iso_is_timezone_aware():
    ts = utc_now_iso()
    assert ts.endswith("+00:00")
