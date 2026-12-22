"""Contratos do histórico local de taxas SELIC Pré."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol

from b3_selic_pre.domain.models import RateRecord


@dataclass(frozen=True)
class RateCurveSnapshot:
    """Curva persistida de uma data com metadados de origem e recência."""

    reference_date: str
    records: list[RateRecord] = field(default_factory=list)
    source: str = "GetList"
    fetched_at: str = ""
    ttl_minutes: int | None = None

    @property
    def date(self: RateCurveSnapshot) -> str:
        """Alias for the reference date."""
        return self.reference_date


@dataclass(frozen=True)
class RateHistoryEntry:
    """Resumo de uma data disponível no histórico local."""

    date: str
    count: int
    cached_at: str | None
    source: str | None

    @property
    def fetched_at(self: RateHistoryEntry) -> str | None:
        """Alias for the extraction timestamp."""
        return self.cached_at


@dataclass(frozen=True)
class RateMaturityPoint:
    """Taxa de um prazo específico em uma data."""

    reference_date: str
    day_252: int
    day_360: int
    rate: str
    source: str

    @property
    def date(self: RateMaturityPoint) -> str:
        """Alias for the reference date."""
        return self.reference_date


class RateHistoryRepository(Protocol):
    """Porta de persistência e consulta do histórico de taxas."""

    def read_curve(
        self: RateHistoryRepository, reference_date: str
    ) -> RateCurveSnapshot | None:
        """Read one persisted curve ordered by ``day_252``."""

    def read_curves(
        self: RateHistoryRepository, dates: Iterable[str]
    ) -> dict[str, RateCurveSnapshot]:
        """Read the persisted curves for the requested dates."""

    def read_dates(
        self: RateHistoryRepository,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[str]:
        """Return sorted available dates, optionally in an inclusive range."""

    def read_entries(
        self: RateHistoryRepository,
    ) -> list[RateHistoryEntry]:
        """Return metadata for every available date."""

    def read_by_day_252(
        self: RateHistoryRepository,
        day_252: int,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[RateMaturityPoint]:
        """Return points matching ``day_252`` in an optional date range."""

    def read_by_day_360(
        self: RateHistoryRepository,
        day_360: int,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[RateMaturityPoint]:
        """Return points matching ``day_360`` in an optional date range."""

    def latest_date(self: RateHistoryRepository) -> str | None:
        """Return the newest persisted date or ``None``."""

    def replace_curve(
        self: RateHistoryRepository,
        reference_date: str | RateCurveSnapshot,
        records: Iterable[RateRecord] | None = None,
        *,
        source: str | None = None,
        fetched_at: str | None = None,
        ttl_minutes: int | None = None,
    ) -> RateCurveSnapshot:
        """Atomically replace the full curve for one date."""


__all__ = [
    "RateCurveSnapshot",
    "RateHistoryEntry",
    "RateHistoryRepository",
    "RateMaturityPoint",
]
