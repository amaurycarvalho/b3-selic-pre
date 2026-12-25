"""Leitura e validação das entradas brutas de taxas do cache em disco."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.cache_payload import (
    is_valid_entry,
    load_payload,
)
from b3_selic_pre.infrastructure.persistence.rate_codec import RATE_SOURCES
from b3_selic_pre.infrastructure.persistence.rate_validation import (
    validate_curve,
)


@dataclass(frozen=True)
class RateCacheEntry:
    """Valid raw rate curve read from one dated JSON file."""

    date: str
    records: list[RateRecord]
    source: str
    cached_at: str
    ttl_minutes: int | None
    legacy: bool = False


def rate_cache_files(cache_dir: Path) -> list[Path]:
    """Return dated JSON files in deterministic order."""
    if not cache_dir.exists():
        return []
    files: list[Path] = []
    for path in sorted(cache_dir.glob("*.json")):
        try:
            parsed = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if parsed.isoformat() == path.stem:
            files.append(path)
    return files


def _valid_cached_at(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return None
    return text


def _valid_ttl(value: object) -> int | None | bool:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return True
    return value


def _parse_records(data: dict) -> list[RateRecord] | None:
    raw_records = data.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        return None
    records: list[RateRecord] = []
    for raw in raw_records:
        if not isinstance(raw, dict):
            return None
        day252 = raw.get("day252")
        day360 = raw.get("day360")
        rate = raw.get("rate")
        if isinstance(day252, bool) or not isinstance(day252, int):
            return None
        if isinstance(day360, bool) or not isinstance(day360, int):
            return None
        if not isinstance(rate, str):
            return None
        records.append(RateRecord(day252=day252, day360=day360, rate=rate))
    return records


def load_entry(path: Path) -> RateCacheEntry | None:
    """Read one raw file as a valid v2 entry without modifying it."""
    data = load_payload(path, read_only=True)
    if data is None or not is_valid_entry(data):
        return None
    cached_at = _valid_cached_at(data.get("cached_at"))
    source = data.get("source")
    if cached_at is None:
        return None
    if not isinstance(source, str) or source not in RATE_SOURCES:
        return None
    ttl_raw = data.get("ttl_minutes")
    ttl = _valid_ttl(ttl_raw)
    if ttl is True:
        return None
    records = _parse_records(data)
    if records is None:
        return None
    try:
        validate_curve(
            path.stem,
            records,
            source=source,
            fetched_at=cached_at,
            ttl_minutes=ttl,
        )
    except PersistenceValidationError:
        return None
    return RateCacheEntry(
        date=path.stem,
        records=records,
        source=source,
        cached_at=cached_at,
        ttl_minutes=ttl,
    )


__all__ = ["RateCacheEntry", "load_entry", "rate_cache_files"]
