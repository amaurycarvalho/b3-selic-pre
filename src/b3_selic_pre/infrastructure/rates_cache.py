"""Leitura repository-first do histórico de taxas para consumidores MCP."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.application.selic_pre.ports import (
    RateCurveSnapshot,
    RateHistoryEntry,
)
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.rates_bridge import (
    RateHistoryBridge,
)

logger = logging.getLogger(__name__)


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def curve_expired(
    date_str: str,
    fetched_at: object,
    stored_ttl: int | None,
    requested_ttl: int | None,
    *,
    today: str,
    now: datetime,
) -> bool:
    """Apply TTL only to the current date using stored and requested TTLs."""
    if date_str != today:
        return False
    timestamp = _parse_timestamp(fetched_at)
    if timestamp is None:
        return True
    age = now - timestamp
    for ttl in (stored_ttl, requested_ttl):
        if ttl is None:
            continue
        if isinstance(ttl, bool) or not isinstance(ttl, int) or ttl <= 0:
            continue
        if age >= timedelta(minutes=ttl):
            return True
    return False


class RateHistoryCacheReader:
    """Repository-first ``CacheReader`` adapter with raw cache fallback."""

    def __init__(
        self: RateHistoryCacheReader,
        repository: object | None = None,
        *,
        bridge: RateHistoryBridge | None = None,
        raw: DiskCache | None = None,
        cache_dir: str | None = None,
        ttl_minutes: int = 360,
    ) -> None:
        """Store repository, bridge and raw fallback dependencies."""
        self.repository = (
            repository
            if repository is not None
            else getattr(bridge, "repository", None)
        )
        self.raw = raw or DiskCache(cache_dir)
        if bridge is not None:
            self.bridge = bridge
        elif self.repository is not None:
            self.bridge = RateHistoryBridge(
                self.repository, self.raw, cache_dir=cache_dir
            )
        else:
            self.bridge = None
        self.ttl_minutes = ttl_minutes

    def _ensure_ready(self: RateHistoryCacheReader) -> None:
        if self.bridge is None:
            return
        try:
            self.bridge.ensure_ready(self.repository)
        except PersistenceError as exc:
            logger.warning(
                "Falha de persistência ao reconstruir histórico de taxas: %s",
                exc,
            )

    def _repo_snapshot(
        self: RateHistoryCacheReader,
        date_str: str,
        requested_ttl: int | None,
        *,
        allow_expired: bool = False,
    ) -> RateCurveSnapshot | None:
        if self.repository is None:
            return None
        try:
            snapshot = self.repository.read_curve(  # type: ignore[attr-defined]
                date_str
            )
        except PersistenceError as exc:
            logger.warning(
                "Falha de persistência ao ler histórico de taxas: %s", exc
            )
            return None
        if snapshot is None:
            return None
        if allow_expired:
            return snapshot
        now = datetime.now(UTC)
        today = now.date().isoformat()
        if curve_expired(
            date_str,
            snapshot.fetched_at,
            snapshot.ttl_minutes,
            requested_ttl,
            today=today,
            now=now,
        ):
            return None
        return snapshot

    def get_snapshot(
        self: RateHistoryCacheReader,
        date_str: str,
        *,
        allow_expired: bool = False,
    ) -> RateCurveSnapshot | None:
        """Read one date repository-first with optional expired fallback."""
        snapshot = self._repo_snapshot(
            date_str, self.ttl_minutes, allow_expired=allow_expired
        )
        if snapshot is not None and snapshot.records:
            return snapshot
        entry = self.raw.get_entry(
            date_str,
            ttl_minutes=self.ttl_minutes,
            allow_expired=allow_expired,
            read_only=True,
        )
        if entry is None:
            return None
        return RateCurveSnapshot(
            reference_date=date_str,
            records=entry.records,
            source=entry.source or "GetList",
            fetched_at=entry.cached_at or "",
            ttl_minutes=None,
        )

    def get(
        self: RateHistoryCacheReader,
        date_str: str,
        ttl_minutes: int | None = None,
        read_only: bool = False,
    ) -> list[RateRecord] | None:
        """Return records from the repository or valid raw cache fallback."""
        snapshot = self._repo_snapshot(date_str, ttl_minutes)
        if snapshot is not None and snapshot.records:
            return snapshot.records
        return self.raw.get(
            date_str, ttl_minutes=ttl_minutes, read_only=read_only
        )

    def _repo_entries(self: RateHistoryCacheReader) -> list[RateHistoryEntry]:
        if self.repository is None:
            return []
        try:
            return list(
                self.repository.read_entries()  # type: ignore[attr-defined]
            )
        except PersistenceError as exc:
            logger.warning(
                "Falha de persistência ao listar datas de taxas: %s", exc
            )
            return []

    def list_entries(self: RateHistoryCacheReader) -> list[RateHistoryEntry]:
        """Return repository metadata with raw cache entries as fallback."""
        merged: dict[str, RateHistoryEntry] = {}
        for entry in self._repo_entries():
            merged[entry.date] = entry
        for entry in self.raw.list_entries():
            if entry.date not in merged:
                merged[entry.date] = RateHistoryEntry(
                    date=entry.date,
                    count=entry.count,
                    cached_at=entry.cached_at,
                    source=entry.source,
                )
        return [merged[key] for key in sorted(merged)]

    def last_cached_date(self: RateHistoryCacheReader) -> str | None:
        """Return the newest valid date from repository or raw cache."""
        entries = self.list_entries()
        if not entries:
            return None
        return max(entry.date for entry in entries)

    def previous_cached_date(
        self: RateHistoryCacheReader, reference_date: str
    ) -> str | None:
        """Return the newest cached date strictly before ``reference_date``."""
        dates = [
            entry.date
            for entry in self.list_entries()
            if entry.date < reference_date
        ]
        return max(dates) if dates else None

    def read_curve(
        self: RateHistoryCacheReader, date_str: str
    ) -> list[RateRecord] | None:
        """Expose the repository-first read used by client-like consumers."""
        return self.get(date_str, read_only=True)

    def cached_rate_dates(self: RateHistoryCacheReader) -> list[str]:
        """Return available dates for evolution consumers."""
        return [entry.date for entry in self.list_entries()]

    def read_cached_rates(
        self: RateHistoryCacheReader,
        dates: Iterable[str] | None = None,
    ) -> dict[str, list[RateRecord]]:
        """Return repository-first curves for evolution consumers."""
        selected = (
            self.cached_rate_dates() if dates is None else list(dates)
        )
        result: dict[str, list[RateRecord]] = {}
        for date_str in selected:
            records = self.get(date_str, read_only=True)
            if records:
                result[date_str] = records
        return result


RatesCacheReader = RateHistoryCacheReader
CacheReader = RateHistoryCacheReader


def build_rate_cache_reader(
    repository: object | None = None,
    *,
    bridge: RateHistoryBridge | None = None,
    raw: DiskCache | None = None,
    cache_dir: str | None = None,
    ttl_minutes: int = 360,
) -> RateHistoryCacheReader:
    """Create a repository-first cache reader with an optional raw fallback."""
    return RateHistoryCacheReader(
        repository,
        bridge=bridge,
        raw=raw,
        cache_dir=cache_dir,
        ttl_minutes=ttl_minutes,
    )


__all__ = [
    "CacheReader",
    "RateHistoryCacheReader",
    "RatesCacheReader",
    "build_rate_cache_reader",
    "curve_expired",
]
