"""Portas e modelos de persistência das reservas internacionais."""

from __future__ import annotations

from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketImportState,
    MarketObservation,
    MarketRepository,
    ReservesRepository,
)

__all__ = [
    "FocusExpectationRecord",
    "MarketImportState",
    "MarketObservation",
    "ReservesRepository",
]

# Keep the base protocol importable for documentation/tooling.
_MARKET_REPOSITORY = MarketRepository
