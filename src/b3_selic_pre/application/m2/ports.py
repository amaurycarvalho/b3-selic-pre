"""Portas e modelos de persistência do agregado monetário M2."""

from __future__ import annotations

from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    M2Repository,
    MarketImportState,
    MarketObservation,
    MarketRepository,
)

__all__ = [
    "FocusExpectationRecord",
    "M2Repository",
    "MarketImportState",
    "MarketObservation",
]

_MARKET_REPOSITORY = MarketRepository
