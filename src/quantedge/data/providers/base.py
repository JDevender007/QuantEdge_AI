"""Provider-independent market-data interface (Phase 2).

Every adapter must return standardized Bar/Instrument/CorporateAction
records (schemas.py) and raise ProviderError on failure — never return
empty/partial data silently as if it were complete.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date

from quantedge.core.exceptions import ProviderError
from quantedge.data.schemas import Bar, CorporateAction, Instrument, Quote


@dataclass(frozen=True)
class ProviderCapabilities:
    name: str
    frequencies: tuple[str, ...]
    historical: bool = True
    latest_quote: bool = False
    corporate_actions: bool = False
    market_depth: bool = False
    notes: str = ""


class BaseProvider(ABC):
    """Common interface required by the QuantEdge data pipeline."""

    name: str = "base"

    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """What this provider can and cannot supply."""

    @abstractmethod
    def get_instruments(self, symbols: list[str] | None = None) -> list[Instrument]:
        """Instruments for the provider, optionally filtered to symbols."""

    @abstractmethod
    def get_historical_data(
        self,
        symbol: str,
        frequency: str = "1d",
        start: date | None = None,
        end: date | None = None,
        period: str | None = None,
    ) -> list[Bar]:
        """Historical bars for one symbol, oldest first."""

    def get_latest_quote(self, symbol: str) -> Quote:
        raise ProviderError(f"{self.name}: latest quote not supported")

    def get_market_status(self) -> str:
        raise ProviderError(f"{self.name}: market status not supported")

    def get_corporate_actions(
        self, symbol: str, start: date | None = None, end: date | None = None
    ) -> list[CorporateAction]:
        return []

    def get_market_depth(self, symbol: str) -> dict:
        raise ProviderError(f"{self.name}: market depth not supported")
