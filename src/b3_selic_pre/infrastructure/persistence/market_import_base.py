"""Primitivas de validação dos documentos brutos de mercado."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from b3_selic_pre.application.errors import PersistenceValidationError


def load_json(path: Path) -> object:
    """Read a raw JSON file preserving decimal literals."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PersistenceValidationError(
            f"Não foi possível ler o cache bruto {path}: {exc}"
        ) from exc
    try:
        return json.loads(text, parse_float=Decimal)
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
        raise PersistenceValidationError(
            f"JSON inválido no cache bruto {path}."
        ) from exc


def parse_date(value: str) -> str:
    """Validate an exact ISO date from raw cache."""
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise PersistenceValidationError(
            f"Data inválida no cache bruto: {value!r}."
        ) from exc
    if parsed.isoformat() != value:
        raise PersistenceValidationError(
            f"Data inválida no cache bruto: {value!r}."
        )
    return value


def _as_decimal(value: object, field: str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, str):
        try:
            return Decimal(value.strip().replace(",", "."))
        except (InvalidOperation, ValueError) as exc:
            raise PersistenceValidationError(
                f"Valor decimal inválido em {field}: {value!r}."
            ) from exc
    raise PersistenceValidationError(
        f"Valor decimal inválido em {field}: {value!r}."
    )


def parse_decimal(value: object, field: str) -> Decimal:
    """Parse an exact decimal and reject floats/non-finite values."""
    if isinstance(value, bool) or value is None:
        raise PersistenceValidationError(
            f"Valor decimal inválido em {field}: {value!r}."
        )
    decimal_value = _as_decimal(value, field)
    if not decimal_value.is_finite():
        raise PersistenceValidationError(
            f"Valor decimal não finito em {field}."
        )
    return decimal_value


def parse_publication(value: object) -> str:
    """Normalize an optional Focus publication date."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise PersistenceValidationError(
            f"Data de publicação inválida: {value!r}."
        )
    text = value.strip()
    if not text:
        return ""
    if len(text) >= 10:
        try:
            return date.fromisoformat(text[:10]).isoformat()
        except ValueError:
            pass
    try:
        return datetime.strptime(text, "%d/%m/%Y").date().isoformat()
    except ValueError as exc:
        raise PersistenceValidationError(
            f"Data de publicação inválida: {value!r}."
        ) from exc


def require_dict(value: object, context: str) -> dict[str, Any]:
    """Require a JSON object."""
    if not isinstance(value, dict):
        raise PersistenceValidationError(f"{context} não é um objeto JSON.")
    return value


def require_list(value: object, context: str) -> list[object]:
    """Require a JSON list."""
    if not isinstance(value, list):
        raise PersistenceValidationError(f"{context} não é uma lista JSON.")
    return value


def validate_wrapper(payload: dict[str, Any], context: str) -> None:
    """Validate optional raw wrapper schema version."""
    version = payload.get("schema_version")
    if version is not None and version not in (1, 2):
        raise PersistenceValidationError(
            f"Versão de schema inválida em {context}: {version!r}."
        )


def fetched_at(payload: dict[str, Any]) -> str:
    """Extract extraction timestamp from a raw payload."""
    for key in ("extraido_em", "extracted_at", "fetched_at", "cached_at"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


__all__ = [
    "fetched_at",
    "load_json",
    "parse_date",
    "parse_decimal",
    "parse_publication",
    "require_dict",
    "require_list",
    "validate_wrapper",
]
