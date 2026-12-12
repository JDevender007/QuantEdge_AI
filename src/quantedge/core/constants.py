"""Project constants. Configuration files remain the source of truth for
runtime values; these constants only pin identities and hard safety defaults."""

PROJECT_NAME = "QuantEdge AI"
PROJECT_VERSION = "0.1.0"

EXCHANGE_TIMEZONE = "Asia/Kolkata"
CANONICAL_TIMEZONE = "UTC"
BASE_CURRENCY = "INR"

SUPPORTED_ENVIRONMENTS = ("dev", "research", "paper", "live")

# Conservative initial research capital bounds (INR).
MIN_INITIAL_EQUITY_INR = 1_000
MAX_INITIAL_EQUITY_INR = 25_000
DEFAULT_INITIAL_EQUITY_INR = 20_000

# Hard safety defaults. Code must never silently flip these to True.
LIVE_TRADING_DEFAULT = False
SCALPING_DEFAULT = False
