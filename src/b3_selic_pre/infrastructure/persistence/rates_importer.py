"""Importação do cache bruto de taxas para o repositório SQLite."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from b3_selic_pre.application.errors import (
    PersistenceError,
    PersistenceValidationError,
)
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.cache_payload import (
    is_valid_entry,
    load_payload,
)
from b3_selic_pre.infrastructure.persistence.rate_codec import (
    RATE_SOURCES,
    require_iso_date,
)
from b3_selic_pre.infrastructure.persistence.rate_validation import (
    validate_curve,
)

if TYPE_CHECKING:
    from b3_selic_pre.infrastructure.disk_cache import DiskCache


@dataclass(frozen=True)
class _RateCacheEntry:
    date: str
    records: list[RateRecord]
    source: str
    cached_at: str
    ttl_minutes: int | None


def _cache_directory(
    cache_dir: str | Path | None, raw: DiskCache | None
) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    if raw is not None:
        return Path(raw.cache_dir)
    from b3_selic_pre.infrastructure.disk_cache import DiskCache

    return DiskCache().cache_dir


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


def _load_entry(path: Path) -> _RateCacheEntry | None:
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
    return _RateCacheEntry(
        date=path.stem,
        records=records,
        source=source,
        cached_at=cached_at,
        ttl_minutes=ttl,
    )


class RateHistoryImporter:
    """Import only valid v2 raw cache entries into a rate repository."""

    def __init__(
        self: RateHistoryImporter,
        repository: object,
        cache_dir: str | Path | None = None,
        raw: DiskCache | None = None,
    ) -> None:
        """Store the repository and raw cache directory."""
        self._repository = repository
        self.cache_dir = _cache_directory(cache_dir, raw)

    def files(self: RateHistoryImporter) -> list[Path]:
        """Return candidate raw cache files in deterministic order."""
        return rate_cache_files(self.cache_dir)

    def load_entry(
        self: RateHistoryImporter, path: Path
    ) -> _RateCacheEntry | None:
        """Read one raw file as a valid entry without modifying it."""
        return _load_entry(path)

    def import_file(self: RateHistoryImporter, path: Path) -> bool:
        """Import one raw cache file when it is complete and valid."""
        entry = _load_entry(path)
        if entry is None:
            return False
        self._repository.replace_curve(  # type: ignore[attr-defined]
            entry.date,
            entry.records,
            source=entry.source,
            fetched_at=entry.cached_at,
            ttl_minutes=entry.ttl_minutes,
        )
        return True

    def import_date(
        self: RateHistoryImporter, date_str: str
    ) -> bool:
        """Import one dated raw cache file when valid."""
        normalized = require_iso_date(date_str, "reference_date")
        return self.import_file(self.cache_dir / f"{normalized}.json")

    def import_all(self: RateHistoryImporter) -> dict[str, bool]:
        """Import every valid raw cache entry without touching files."""
        imported: dict[str, bool] = {}
        for path in self.files():
            try:
                if self.import_file(path):
                    imported[path.stem] = True
            except PersistenceError:
                raise
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
        return imported

    def ensure_source(self: RateHistoryImporter, date_str: str) -> bool:
        """Ensure one date is imported from the raw cache."""
        return self.import_date(date_str)

    def reconstruct(self: RateHistoryImporter) -> dict[str, bool]:
        """Rebuild all available dates from the raw cache."""
        return self.import_all()


def iter_valid_entries(
    cache_dir: str | Path,
) -> Iterable[_RateCacheEntry]:
    """Yield valid raw cache entries without modifying files."""
    directory = Path(cache_dir)
    for path in rate_cache_files(directory):
        entry = _load_entry(path)
        if entry is not None:
            yield entry


__all__ = [
    "RateHistoryImporter",
    "iter_valid_entries",
    "rate_cache_files",
]
