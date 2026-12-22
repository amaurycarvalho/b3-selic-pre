"""Portas e modelos de persistência de mercado."""

from __future__ import annotations

from typing import Protocol


class MarketRepository(Protocol):
    """Contrato-base para armazenar séries de mercado."""

    def read_series(self: MarketRepository, series: str) -> object | None:
        """Read one persisted market series."""

    def write_series(
        self: MarketRepository, series: str, snapshot: object
    ) -> None:
        """Persist one market series snapshot."""


__all__ = ["MarketRepository"]
