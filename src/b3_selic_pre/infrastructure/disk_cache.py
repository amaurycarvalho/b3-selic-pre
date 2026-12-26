"""Disk-backed JSON cache for historical B3 rate records."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.cache_payload import (
    SCHEMA_VERSION,
    CacheEntry,
    is_valid_entry,
    load_payload,
    parse_records,
    read_entry,
    write_atomic,
)
from b3_selic_pre.infrastructure.disk_cache_retention import (
    housekeeping as run_housekeeping,
)
from b3_selic_pre.infrastructure.disk_cache_retention import (
    record_verified as record_file_verified,
)
from b3_selic_pre.infrastructure.xdg import cache_base


def _xdg_cache_dir() -> Path:
    return cache_base() / "b3-selic-pre" / "rates"


class DiskCache:
    """Stores and retrieves rate records as JSON files keyed by date."""

    def __init__(self: DiskCache, cache_dir: str | Path | None = None) -> None:
        """Initialize the cache, defaulting to the platform cache directory."""
        self.cache_dir = Path(cache_dir) if cache_dir else _xdg_cache_dir()

    def _cache_path(self: DiskCache, date_str: str) -> Path:
        return self.cache_dir / f"{date_str}.json"

    def _delete_current_only(
        self: DiskCache, path: Path, data: dict, read_only: bool
    ) -> None:
        if read_only:
            return
        if data.get("schema_version") != SCHEMA_VERSION:
            return
        path.unlink(missing_ok=True)

    def _read_payload(
        self: DiskCache,
        date_str: str,
        ttl_minutes: int | None,
        *,
        read_only: bool,
        allow_expired: bool,
    ) -> tuple[dict, list[RateRecord]] | None:
        path = self._cache_path(date_str)
        data = load_payload(path, read_only=True)
        if data is None:
            return None
        if not is_valid_entry(data):
            self._delete_current_only(path, data, read_only)
            return None
        if not allow_expired and self._is_expired(data, ttl_minutes):
            if not read_only:
                path.unlink(missing_ok=True)
            return None
        try:
            return data, parse_records(data)
        except (KeyError, TypeError, ValueError):
            self._delete_current_only(path, data, read_only)
            return None

    def get(
        self: DiskCache,
        date_str: str,
        ttl_minutes: int | None = None,
        read_only: bool = False,
    ) -> list[RateRecord] | None:
        """Return cached records for ``date_str`` or ``None`` when missing/expired."""
        loaded = self._read_payload(
            date_str,
            ttl_minutes,
            read_only=read_only,
            allow_expired=False,
        )
        return None if loaded is None else loaded[1]

    def get_entry(
        self: DiskCache,
        date_str: str,
        ttl_minutes: int | None = None,
        *,
        allow_expired: bool = False,
        read_only: bool = True,
    ) -> CacheEntry | None:
        """Return one cache entry with metadata, optionally ignoring TTL."""
        loaded = self._read_payload(
            date_str,
            ttl_minutes,
            read_only=read_only,
            allow_expired=allow_expired,
        )
        if loaded is None:
            return None
        data, records = loaded
        return CacheEntry(
            date=date_str,
            count=len(records),
            cached_at=data.get("cached_at"),
            source=data.get("source"),
            records=records,
        )

    def put(
        self: DiskCache,
        date_str: str,
        records: list[RateRecord],
        ttl_minutes: int | None = None,
        *,
        complete: bool = True,
        expected_count: int | None = None,
        source: str | None = None,
    ) -> None:
        """Write ``records`` for ``date_str`` to the cache directory."""
        if not complete or not records:
            return
        expected = len(records) if expected_count is None else expected_count
        if expected != len(records):
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "schema_version": SCHEMA_VERSION,
            "cached_at": datetime.now(UTC).isoformat(),
            "ttl_minutes": ttl_minutes,
            "complete": True,
            "expected_count": expected,
            "source": source,
            "records": [
                {"day252": r.day252, "day360": r.day360, "rate": r.rate}
                for r in records
            ],
        }
        write_atomic(
            self._cache_path(date_str),
            json.dumps(data, ensure_ascii=False),
        )

    def list_entries(self: DiskCache) -> list[CacheEntry]:
        """Return all valid cache entries without modifying the cache."""
        entries: list[CacheEntry] = []
        if not self.cache_dir.exists():
            return entries
        for path in sorted(self.cache_dir.glob("*.json")):
            try:
                date.fromisoformat(path.stem)
            except ValueError:
                continue
            entry = read_entry(path)
            if entry is not None:
                entries.append(entry)
        return entries

    def last_cached_date(self: DiskCache) -> str | None:
        """Return the most recent valid cache date, or ``None`` when empty."""
        entries = self.list_entries()
        if not entries:
            return None
        return max(entry.date for entry in entries)

    def previous_cached_date(
        self: DiskCache, reference_date: str
    ) -> str | None:
        """Return the newest valid cache date strictly before ``reference_date``."""
        dates = [
            entry.date
            for entry in self.list_entries()
            if entry.date < reference_date
        ]
        return max(dates) if dates else None

    def _is_valid(self: DiskCache, cached_at: str, ttl_minutes: int | None) -> bool:
        if ttl_minutes is None or ttl_minutes <= 0:
            return True
        try:
            cached_dt = datetime.fromisoformat(cached_at)
        except (ValueError, TypeError):
            return False
        age = datetime.now(UTC) - cached_dt
        return age < timedelta(minutes=ttl_minutes)

    def _is_expired(self: DiskCache, data: dict, ttl_minutes: int | None) -> bool:
        """Return ``True`` when the payload is stale according to TTL settings."""
        cached_at = data.get("cached_at")
        stored_ttl = data.get("ttl_minutes")
        if (
            stored_ttl is not None
            and cached_at is not None
            and not self._is_valid(cached_at, stored_ttl)
        ):
            return True
        return ttl_minutes is not None and not self._is_valid(
            cached_at, ttl_minutes
        )

    def record_verified(
        self: DiskCache, date_str: str, repository: object | None
    ) -> None:
        """Record verification of one persisted raw file, when possible."""
        record_file_verified(
            self._cache_path(date_str), date_str, repository
        )

    def housekeeping(
        self: DiskCache,
        max_age_days: int | None = None,
        *,
        repository: object | None = None,
        bridge: object | None = None,
        lock_path: str | Path | None = None,
        now: datetime | None = None,
    ) -> list[str]:
        """Backfill pending rates and remove verified raw files past TTL."""
        return run_housekeeping(
            self.cache_dir,
            max_age_days,
            repository=repository,
            bridge=bridge,
            lock_path=lock_path,
            now=now,
        )
