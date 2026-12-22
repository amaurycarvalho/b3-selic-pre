"""Validação integral de curvas de taxas antes da persistência."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.rate_codec import (
    RATE_SOURCES,
    encode_rate_literal,
    require_fetched_at,
    require_iso_date,
)


@dataclass(frozen=True)
class ValidatedRateRow:
    """Linha validada pronta para persistência."""

    reference_date: str
    day_252: int
    day_360: int
    rate_scaled: int
    rate_original: str
    source: str
    fetched_at: str
    ttl_minutes: int | None


@dataclass(frozen=True)
class ValidatedRateCurve:
    """Curva completa validada antes de abrir a transação."""

    reference_date: str
    rows: tuple[ValidatedRateRow, ...]
    source: str
    fetched_at: str
    ttl_minutes: int | None


def _require_day(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PersistenceValidationError(
            f"Campo {field} deve ser inteiro não negativo."
        )
    return value


def _require_ttl(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PersistenceValidationError(
            "ttl_minutes deve ser inteiro positivo ou nulo."
        )
    return value


def validate_curve(
    reference_date: object,
    records: Iterable[RateRecord],
    *,
    source: object,
    fetched_at: object,
    ttl_minutes: object = None,
) -> ValidatedRateCurve:
    """Validate a complete curve before opening any write transaction."""
    normalized_date = require_iso_date(reference_date, "reference_date")
    if not isinstance(source, str) or source not in RATE_SOURCES:
        raise PersistenceValidationError(
            f"Origem inválida para taxas SELIC Pré: {source!r}."
        )
    normalized_fetched = require_fetched_at(fetched_at)
    normalized_ttl = _require_ttl(ttl_minutes)
    if isinstance(records, (str, bytes)) or records is None:
        raise PersistenceValidationError("Curva de taxas inválida.")
    items = list(records)
    if not items:
        raise PersistenceValidationError(
            "Curva de taxas vazia não pode ser persistida."
        )
    rows: list[ValidatedRateRow] = []
    seen: set[tuple[int, int]] = set()
    for item in items:
        if not isinstance(item, RateRecord):
            raise PersistenceValidationError("Registro de taxa inválido.")
        day_252 = _require_day(item.day252, "day_252")
        day_360 = _require_day(item.day360, "day_360")
        key = (day_252, day_360)
        if key in seen:
            raise PersistenceValidationError(
                f"Prazo duplicado na curva: {key!r}."
            )
        seen.add(key)
        scaled, original = encode_rate_literal(item.rate)
        rows.append(
            ValidatedRateRow(
                reference_date=normalized_date,
                day_252=day_252,
                day_360=day_360,
                rate_scaled=scaled,
                rate_original=original,
                source=source,
                fetched_at=normalized_fetched,
                ttl_minutes=normalized_ttl,
            )
        )
    rows.sort(key=lambda row: (row.day_252, row.day_360))
    return ValidatedRateCurve(
        reference_date=normalized_date,
        rows=tuple(rows),
        source=source,
        fetched_at=normalized_fetched,
        ttl_minutes=normalized_ttl,
    )


__all__ = [
    "ValidatedRateCurve",
    "ValidatedRateRow",
    "validate_curve",
]
