"""Read-only access to cached rate dates and records."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.application.selic_pre.ports import RateCurveSnapshot
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.rates_cache import curve_expired

logger = logging.getLogger(__name__)


class CachedReadOnlyMixin:
    """Expose repository-first read-only access with raw cache fallback."""

    _cache: Any

    def _current_time(self: CachedReadOnlyMixin) -> datetime:
        clock = getattr(self, "_now", None)
        if callable(clock):
            try:
                return clock()
            except NotImplementedError:
                pass
        return datetime.now(UTC)

    def _readonly_repository_snapshot(
        self: CachedReadOnlyMixin,
        date_str: str,
        requested_ttl: int | None,
        *,
        allow_expired: bool,
    ) -> RateCurveSnapshot | None:
        repository = getattr(self, "_repository", None)
        if repository is None:
            return None
        try:
            snapshot = repository.read_curve(date_str)
        except PersistenceError as exc:
            logger.warning(
                "Falha de persistência ao ler a curva de taxas: %s", exc
            )
            return None
        if snapshot is None or not snapshot.records:
            return None
        if allow_expired:
            return snapshot
        now = self._current_time()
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

    def local_curve_snapshot(
        self: CachedReadOnlyMixin,
        date_str: str,
        *,
        allow_expired: bool = False,
    ) -> RateCurveSnapshot | None:
        """Read one date repository-first from raw cache without mutation."""
        requested_ttl = getattr(self, "_ttl_minutes", None)
        snapshot = self._readonly_repository_snapshot(
            date_str, requested_ttl, allow_expired=allow_expired
        )
        if snapshot is not None:
            return snapshot
        entry = self._cache.get_entry(
            date_str,
            ttl_minutes=requested_ttl,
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

    def _readonly_repository_dates(self: CachedReadOnlyMixin) -> list[str]:
        repository = getattr(self, "_repository", None)
        if repository is None:
            return []
        try:
            return list(repository.read_dates())
        except PersistenceError as exc:
            logger.warning(
                "Falha de persistência ao listar datas de taxas: %s", exc
            )
            return []

    def cached_rate_dates(self: CachedReadOnlyMixin) -> list[str]:
        """Return sorted dates of valid local entries without modification."""
        dates = set(self._readonly_repository_dates())
        dates.update(entry.date for entry in self._cache.list_entries())
        return sorted(dates)

    def previous_cached_date(
        self: CachedReadOnlyMixin, reference_date: str
    ) -> str | None:
        """Return the newest cached date strictly before ``reference_date``."""
        dates = [
            date_str
            for date_str in self.cached_rate_dates()
            if date_str < reference_date
        ]
        return max(dates) if dates else None

    def read_cached_rates(
        self: CachedReadOnlyMixin, dates: Iterable[str] | None = None
    ) -> dict[str, list[RateRecord]]:
        """Return local records for ``dates`` using read-only access only."""
        selected_dates = self.cached_rate_dates() if dates is None else dates
        requested_ttl = getattr(self, "_ttl_minutes", None)
        result: dict[str, list[RateRecord]] = {}
        for date_str in selected_dates:
            snapshot = self._readonly_repository_snapshot(
                date_str, requested_ttl, allow_expired=False
            )
            records = None if snapshot is None else snapshot.records
            if not records:
                records = self._cache.get(
                    date_str, ttl_minutes=None, read_only=True
                )
            if records:
                result[date_str] = records
        return result
