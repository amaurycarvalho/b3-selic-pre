"""Apoio puro da importação de taxas e classificação de falhas."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from b3_selic_pre.infrastructure.cache_payload import load_payload
from b3_selic_pre.infrastructure.persistence.rate_codec import (
    encode_rate_literal,
)
from b3_selic_pre.infrastructure.persistence.rates_legacy_adapter import (
    looks_like_legacy_v1,
)


def invalid_reason(path: Path) -> str:
    """Return a human-readable reason for rejecting one raw file."""
    data = load_payload(path, read_only=True)
    if data is None:
        return "arquivo ausente ou JSON inválido"
    if data.get("schema_version") == 2:
        return "entrada v2 inválida ou incompleta"
    if looks_like_legacy_v1(data):
        return "entrada legada v1 inválida"
    return "schema ou formato de cache desconhecido"


def canonical_records(
    records: Iterable[object],
) -> list[tuple[int, int, int]]:
    """Normalize records to comparable canonical scaled tuples."""
    rows: list[tuple[int, int, int]] = []
    for record in records:
        scaled, _original = encode_rate_literal(
            getattr(record, "rate", None)
        )
        rows.append(
            (
                int(record.day252),  # type: ignore[attr-defined]
                int(record.day360),  # type: ignore[attr-defined]
                scaled,
            )
        )
    rows.sort()
    return rows


def records_match(existing: object | None, entry: object) -> bool:
    """Return whether an existing persisted curve matches an entry."""
    if existing is None:
        return False
    existing_records = getattr(existing, "records", None)
    if existing_records is None:
        return False
    try:
        return canonical_records(
            existing_records
        ) == canonical_records(entry.records)  # type: ignore[attr-defined]
    except Exception:
        return False


def has_reader(repository: object) -> bool:
    """Return whether the repository exposes a curve reader."""
    return callable(getattr(repository, "read_curve", None))


__all__ = [
    "canonical_records",
    "has_reader",
    "invalid_reason",
    "records_match",
]
