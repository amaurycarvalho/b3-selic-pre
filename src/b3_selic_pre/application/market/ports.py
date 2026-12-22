"""Portas e modelos de persistência de mercado, reservas e M2."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from b3_selic_pre.application.market.catalog import MarketSeriesDefinition


@dataclass(frozen=True)
class MarketObservation:
    """Uma observação exata de série de mercado identificada por fonte."""

    series_id: str
    reference_date: str
    source_key: str
    value: Decimal
    unit: str
    method: str
    fetched_at: str


@dataclass(frozen=True)
class FocusExpectationRecord:
    """Uma expectativa Focus com publicação distinta da data de referência."""

    indicator: str
    reference_year: int
    publication_date: str
    statistic: str
    source_key: str
    value: Decimal
    fetched_at: str

    @property
    def value_text(self: FocusExpectationRecord) -> str:
        """Return a plain fixed-point text representation of the value."""
        text = format(self.value, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"


@dataclass(frozen=True)
class MarketImportState:
    """Estado incremental da última importação de uma fonte bruta."""

    source_key: str
    content_hash: str
    imported_at: str
    last_reference_date: str | None = None


class MarketRepository(Protocol):
    """Contrato de persistência normalizada e consultas de mercado."""

    def ensure_catalog(self: MarketRepository) -> None:
        """Ensure the market catalog is present in the repository."""

    def catalog(self: MarketRepository) -> list[MarketSeriesDefinition]:
        """Return the persisted market series catalog."""

    def series_definition(
        self: MarketRepository, series_id: str
    ) -> MarketSeriesDefinition | None:
        """Return one catalog definition by logical series id."""

    def read_observations(
        self: MarketRepository,
        series_id: str,
        *,
        source_key: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
        reference_date: str | None = None,
    ) -> list[MarketObservation]:
        """Read observations filtered by series, source, window or date."""

    def read_series(
        self: MarketRepository,
        series_id: str,
        *,
        source_key: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
        reference_date: str | None = None,
    ) -> list[MarketObservation]:
        """Alias for :meth:`read_observations`."""

    def read_observation(
        self: MarketRepository,
        series_id: str,
        reference_date: str,
        *,
        source_key: str | None = None,
    ) -> MarketObservation | None:
        """Read one observation for a series and reference date."""

    def latest_observation(
        self: MarketRepository,
        series_id: str,
        *,
        source_key: str | None = None,
        fim: str | None = None,
    ) -> MarketObservation | None:
        """Read the newest observation for a series, optionally bounded."""

    def write_observations(
        self: MarketRepository,
        observations: Iterable[MarketObservation],
        *,
        imported_at: str | None = None,
    ) -> int:
        """Upsert observations atomically and return how many were written."""

    def import_observations(
        self: MarketRepository,
        source_key: str,
        observations: Iterable[MarketObservation],
        *,
        content_hash: str | None = None,
        imported_at: str | None = None,
        last_reference_date: str | None = None,
    ) -> bool:
        """Atomically import observations and update incremental state."""

    def import_state(
        self: MarketRepository, source_key: str
    ) -> MarketImportState | None:
        """Return the stored incremental import state for a source."""

    def import_states(self: MarketRepository) -> list[MarketImportState]:
        """Return every stored incremental import state."""

    def set_import_state(self: MarketRepository, state: MarketImportState) -> None:
        """Store or update one incremental import state."""

    def has_source(self: MarketRepository, source_key: str) -> bool:
        """Return whether observations or focus rows exist for a source."""

    def upsert_focus_expectations(
        self: MarketRepository,
        expectations: Iterable[FocusExpectationRecord],
        *,
        content_hash: str | None = None,
        imported_at: str | None = None,
        last_reference_date: str | None = None,
    ) -> bool:
        """Atomically upsert Focus expectations and incremental state."""

    def write_focus_expectations(
        self: MarketRepository,
        expectations: Iterable[FocusExpectationRecord],
        *,
        imported_at: str | None = None,
    ) -> int:
        """Upsert Focus expectations without changing import state."""

    def read_focus_expectations(
        self: MarketRepository,
        *,
        indicator: str | None = None,
        reference_year: int | None = None,
        statistic: str | None = None,
        source_key: str | None = None,
    ) -> list[FocusExpectationRecord]:
        """Read Focus expectations preserving every publication."""

    def latest_focus_expectations(
        self: MarketRepository, indicator: str = "Câmbio"
    ) -> list[FocusExpectationRecord]:
        """Return the newest publication per reference year and statistic."""


class ReservesRepository(MarketRepository, Protocol):
    """Contrato de persistência das reservas internacionais."""

    def read_reserves(
        self: ReservesRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[MarketObservation]:
        """Read persisted reserves observations in an optional window."""


class M2Repository(MarketRepository, Protocol):
    """Contrato de persistência do agregado monetário M2."""

    def read_m2(
        self: M2Repository,
        *,
        source_key: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[MarketObservation]:
        """Read persisted M2 observations preserving both sources."""


__all__ = [
    "FocusExpectationRecord",
    "M2Repository",
    "MarketImportState",
    "MarketObservation",
    "MarketRepository",
    "ReservesRepository",
]
