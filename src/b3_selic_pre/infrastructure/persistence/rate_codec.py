"""Validação híbrida e normalização das taxas SELIC Pré persistidas."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.infrastructure.b3_validation import validate_rate_text
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    DecimalCodecError,
    from_scaled,
    from_text,
    scale_for,
    to_scaled,
)

RATE_FIELD = "b3_selic_rates.rate"
RATE_SOURCES = frozenset(
    {"GetList", "GetDownloadFile", "LegacyCache"}
)


def require_iso_date(value: object, field: str) -> str:
    """Validate an exact ISO calendar date."""
    if not isinstance(value, str) or not value.strip():
        raise PersistenceValidationError(f"Data inválida em {field}: {value!r}.")
    text = value.strip()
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


def require_fetched_at(value: object) -> str:
    """Validate a non-empty ISO-8601 timestamp."""
    if not isinstance(value, str) or not value.strip():
        raise PersistenceValidationError("Campo fetched_at está vazio.")
    text = value.strip()
    try:
        datetime.fromisoformat(text)
    except ValueError as exc:
        raise PersistenceValidationError(
            f"Timestamp inválido em fetched_at: {text!r}."
        ) from exc
    return text


def _parse_literal(rate: object) -> tuple[str, Decimal]:
    try:
        text = validate_rate_text(rate, "rate")
    except (TypeError, ValueError) as exc:
        raise PersistenceValidationError(str(exc)) from exc
    try:
        value = from_text(text.replace(",", "."))
    except DecimalCodecError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if value is None:
        raise PersistenceValidationError("Taxa ausente.")
    return text, value


def encode_rate_literal(rate: object) -> tuple[int, str]:
    """Validate a B3 rate literal and return (scaled int, original text)."""
    text, value = _parse_literal(rate)
    scale = scale_for(RATE_FIELD)
    normalized = text.replace(",", ".")
    if "." in normalized:
        places = len(normalized.split(".", 1)[1])
        if places > scale:
            raise PersistenceValidationError(
                "Valor excede a escala definida sem arredondamento."
            )
    try:
        scaled = to_scaled(value, scale)
    except DecimalCodecError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if scaled is None:
        raise PersistenceValidationError("Taxa ausente.")
    return scaled, text


def decode_rate_literal(scaled: object, original: object) -> str:
    """Validate a hybrid pair on read and return the original literal."""
    if isinstance(scaled, bool) or not isinstance(scaled, int):
        raise PersistenceValidationError("Valor escalado inválido.")
    if not isinstance(original, str):
        raise PersistenceValidationError("Literal original inválido.")
    _, value = _parse_literal(original)
    try:
        expected = from_scaled(scaled, scale_for(RATE_FIELD))
    except DecimalCodecError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if expected is None or expected != value:
        raise PersistenceValidationError(
            "Estratégia híbrida inconsistente entre escalado e original."
        )
    return original


def now_iso() -> str:
    """Return the current UTC timestamp."""
    return datetime.now(UTC).isoformat()


__all__ = [
    "RATE_FIELD",
    "RATE_SOURCES",
    "decode_rate_literal",
    "encode_rate_literal",
    "now_iso",
    "require_fetched_at",
    "require_iso_date",
]
