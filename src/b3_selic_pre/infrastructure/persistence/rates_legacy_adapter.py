"""Adaptador de migração para o formato legado v1 do cache de taxas."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.cache_payload import load_payload
from b3_selic_pre.infrastructure.persistence.rate_validation import (
    validate_curve,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    RateCacheEntry,
)

LEGACY_SOURCE = "LegacyCache"


def _cached_at(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return None
    return text


def _ttl(value: object) -> int | None | bool:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return True
    return value


def _normalize_rate(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return "".join(value.split())


def _records(data: dict) -> list[RateRecord] | None:
    raw_records = data.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        return None
    records: list[RateRecord] = []
    for raw in raw_records:
        if not isinstance(raw, dict):
            return None
        day252 = raw.get("day252")
        day360 = raw.get("day360")
        rate = _normalize_rate(raw.get("rate"))
        if isinstance(day252, bool) or not isinstance(day252, int):
            return None
        if isinstance(day360, bool) or not isinstance(day360, int):
            return None
        if rate is None:
            return None
        records.append(RateRecord(day252=day252, day360=day360, rate=rate))
    return records


def looks_like_legacy_v1(data: dict) -> bool:
    """Return whether the payload matches the legacy v1 shape."""
    if "schema_version" in data and data.get("schema_version") != 1:
        return False
    if data.get("complete") is not None or "expected_count" in data:
        return False
    return "cached_at" in data and "records" in data


def load_legacy_entry(path: Path) -> RateCacheEntry | None:
    """Read one structurally valid legacy v1 entry without modifying it."""
    data = load_payload(path, read_only=True)
    if data is None or not looks_like_legacy_v1(data):
        return None
    cached_at = _cached_at(data.get("cached_at"))
    ttl = _ttl(data.get("ttl_minutes"))
    if cached_at is None or ttl is True:
        return None
    records = _records(data)
    if records is None:
        return None
    try:
        validate_curve(
            path.stem,
            records,
            source=LEGACY_SOURCE,
            fetched_at=cached_at,
            ttl_minutes=ttl,
        )
    except PersistenceValidationError:
        return None
    return RateCacheEntry(
        date=path.stem,
        records=records,
        source=LEGACY_SOURCE,
        cached_at=cached_at,
        ttl_minutes=ttl,
        legacy=True,
    )


__all__ = [
    "LEGACY_SOURCE",
    "load_legacy_entry",
    "looks_like_legacy_v1",
]
