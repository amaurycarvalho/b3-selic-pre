"""Horário de extração disponível nos payloads de mercado."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any


def _as_dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _timestamp_candidates(payload: Mapping[str, object]) -> list[tuple[datetime, str]]:
    candidates: list[tuple[datetime, str]] = []
    for series in _as_dict(payload.get("series")).values():
        data = _as_dict(series)
        values = [data.get("extraido_em")]
        items = data.get("itens")
        values.extend(
            _as_dict(item).get("extraido_em")
            for item in (items if isinstance(items, list) else [])
        )
        for value in values:
            parsed = _parse_timestamp(value)
            if parsed is not None:
                candidates.append((parsed, str(value)))
    return candidates


def extraction_time(payload: Mapping[str, object]) -> str:
    """Return the newest extraction time available in a market payload."""
    direct = payload.get("extraido_em")
    if isinstance(direct, str) and direct:
        return direct
    candidates = _timestamp_candidates(payload)
    if candidates:
        return max(candidates, key=lambda candidate: candidate[0])[1]
    generated = payload.get("gerado_em")
    if isinstance(generated, str) and generated:
        return generated
    return "-"


__all__ = ["extraction_time"]
