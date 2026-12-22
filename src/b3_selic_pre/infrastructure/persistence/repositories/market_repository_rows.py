"""Validação, hashing e conversão de linhas do repositório de mercado."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.catalog import (
    SOURCE_BCB_FOCUS,
    CatalogError,
    MarketSeriesDefinition,
    validate_series,
    validate_series_source,
    validate_source,
)
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketImportState,
    MarketObservation,
)
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    DecimalCodecError,
    from_scaled,
    from_text,
    to_scaled,
    to_text,
)

STATISTICS = frozenset({"mediana", "minimo", "maximo"})


@dataclass(frozen=True)
class ScaledObservation:
    """Observation with its exact scaled int64 value."""

    series_id: str
    reference_date: str
    source_key: str
    value_scaled: int
    unit: str
    method: str
    fetched_at: str


def now_iso() -> str:
    """Return the current UTC timestamp."""
    return datetime.now(UTC).isoformat()


def require_text(value: object, field: str) -> str:
    """Require a string field."""
    if not isinstance(value, str):
        raise PersistenceValidationError(f"Campo {field} deve ser texto.")
    return value


def require_nonempty(value: object, field: str) -> str:
    """Require a non-empty string field."""
    text = require_text(value, field)
    if not text.strip():
        raise PersistenceValidationError(f"Campo {field} está vazio.")
    return text


def require_iso_date(value: object, field: str) -> str:
    """Require an exact ISO calendar date."""
    text = require_nonempty(value, field)
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise PersistenceValidationError(
            f"Data inválida em {field}: {text!r}."
        ) from exc
    if parsed.isoformat() != text:
        raise PersistenceValidationError(
            f"Data inválida em {field}: {text!r}."
        )
    return text


def series_definition(series_id: str) -> MarketSeriesDefinition:
    """Resolve and validate a catalog series definition."""
    try:
        return validate_series(series_id)
    except CatalogError as exc:
        raise PersistenceValidationError(str(exc)) from exc


def validate_observation(obs: MarketObservation) -> ScaledObservation:
    """Validate one observation against catalog and decimal scale."""
    definition = series_definition(obs.series_id)
    try:
        validate_series_source(obs.series_id, obs.source_key)
    except CatalogError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    reference_date = require_iso_date(obs.reference_date, "reference_date")
    fetched_at = require_text(obs.fetched_at, "fetched_at")
    unit = require_text(obs.unit, "unit") or definition.unit
    method = require_text(obs.method, "method") or definition.method
    try:
        scaled = to_scaled(obs.value, definition.scale)
    except DecimalCodecError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if scaled is None:
        raise PersistenceValidationError("Valor de observação ausente.")
    return ScaledObservation(
        definition.series_id,
        reference_date,
        obs.source_key,
        scaled,
        unit,
        method,
        fetched_at,
    )


def validate_focus(
    item: FocusExpectationRecord,
) -> tuple[str, int, str, str, str, str, str]:
    """Validate one Focus expectation and encode its decimal as text."""
    indicator = require_nonempty(item.indicator, "indicator")
    if isinstance(item.reference_year, bool) or not isinstance(
        item.reference_year, int
    ):
        raise PersistenceValidationError("reference_year deve ser inteiro.")
    publication = require_text(item.publication_date, "publication_date")
    if publication:
        publication = require_iso_date(publication, "publication_date")
    statistic = require_nonempty(item.statistic, "statistic")
    if statistic not in STATISTICS:
        raise PersistenceValidationError(
            f"Estatística Focus inválida: {statistic!r}."
        )
    try:
        validate_source(item.source_key)
    except CatalogError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if item.source_key != SOURCE_BCB_FOCUS:
        raise PersistenceValidationError(
            f"Fonte Focus inválida: {item.source_key!r}."
        )
    fetched_at = require_text(item.fetched_at, "fetched_at")
    try:
        value_text = to_text(item.value)
    except DecimalCodecError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if value_text is None:
        raise PersistenceValidationError("Valor Focus ausente.")
    return (
        indicator,
        item.reference_year,
        publication,
        statistic,
        item.source_key,
        value_text,
        fetched_at,
    )


def hash_text(lines: Iterable[str]) -> str:
    """Return a stable SHA-256 over sorted canonical lines."""
    content = "\n".join(lines)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def observation_hash(rows: list[ScaledObservation]) -> str:
    """Hash observations by semantic content and provenance."""
    return hash_text(
        sorted(
            f"{row.series_id}|{row.reference_date}|{row.source_key}|"
            f"{row.value_scaled}|{row.unit}|{row.method}|{row.fetched_at}"
            for row in rows
        )
    )


def focus_hash(rows: list[tuple[str, int, str, str, str, str, str]]) -> str:
    """Hash Focus expectations by canonical content."""
    return hash_text(
        sorted(
            f"{row[0]}|{row[1]}|{row[2]}|{row[3]}|{row[4]}|{row[5]}|{row[6]}"
            for row in rows
        )
    )


def last_observation_date(rows: list[ScaledObservation]) -> str | None:
    """Return the newest reference date among observations."""
    if not rows:
        return None
    return max(row.reference_date for row in rows)


def last_focus_date(
    rows: list[tuple[str, int, str, str, str, str, str]],
) -> str | None:
    """Return the newest publication or reference year for Focus rows."""
    publications = [row[2] for row in rows if row[2]]
    if publications:
        return max(publications)
    if not rows:
        return None
    return str(max(row[1] for row in rows))


def definition_from_row(
    row: tuple[object, ...],
) -> MarketSeriesDefinition:
    """Decode one market_series row."""
    return MarketSeriesDefinition(
        series_id=str(row[0]),
        name=str(row[1]),
        description=str(row[2] or ""),
        unit=str(row[3]),
        primary_source=row[4] if isinstance(row[4], str) else None,
        alternative_source=row[5] if isinstance(row[5], str) else None,
        periodicity=str(row[6]),
        interpretation_rules=str(row[7] or ""),
        method=str(row[8]),
        scale=int(row[9]),
    )


def observation_from_row(
    row: tuple[object, ...], scale: int
) -> MarketObservation:
    """Decode one market_observations row with its catalog scale."""
    value = from_scaled(int(row[3]), scale)
    return MarketObservation(
        series_id=str(row[0]),
        reference_date=str(row[1]),
        source_key=str(row[2]),
        value=value if value is not None else Decimal(0),
        unit=str(row[4]),
        method=str(row[5]),
        fetched_at=str(row[6]),
    )


def focus_from_row(row: tuple[object, ...]) -> FocusExpectationRecord:
    """Decode one focus_expectations row."""
    parsed = from_text(str(row[5]))
    return FocusExpectationRecord(
        indicator=str(row[0]),
        reference_year=int(row[1]),
        publication_date=str(row[2]),
        statistic=str(row[3]),
        source_key=str(row[4]),
        value=parsed if parsed is not None else Decimal(0),
        fetched_at=str(row[6]),
    )


def state_from_row(row: tuple[object, ...]) -> MarketImportState:
    """Decode one market_import_state row."""
    return MarketImportState(
        source_key=str(row[0]),
        content_hash=str(row[1]),
        imported_at=str(row[2]),
        last_reference_date=(
            str(row[3]) if row[3] is not None else None
        ),
    )


def focus_candidate_key(
    record: FocusExpectationRecord,
) -> tuple[str, str, str]:
    """Ordering key choosing the newest Focus publication."""
    return (
        record.publication_date,
        record.fetched_at,
        record.source_key,
    )


__all__ = [
    "STATISTICS",
    "ScaledObservation",
    "definition_from_row",
    "focus_candidate_key",
    "focus_from_row",
    "focus_hash",
    "hash_text",
    "last_focus_date",
    "last_observation_date",
    "now_iso",
    "observation_from_row",
    "observation_hash",
    "require_iso_date",
    "require_nonempty",
    "require_text",
    "series_definition",
    "state_from_row",
    "validate_focus",
    "validate_observation",
]
