"""Read-only access to cached rate dates and records."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from b3_selic_pre.domain.models import RateRecord


class CachedReadOnlyMixin:
    """Expose repository-first read-only access with raw cache fallback."""

    _cache: Any

    def _prepare_rate_repository(self: CachedReadOnlyMixin) -> None:
        """Call the hook once before repository-first reads."""
        return

    def _rate_repository_dates(self: CachedReadOnlyMixin) -> list[str]:
        """Return dates available in the repository hook."""
        return []

    def _read_rate_repository(
        self: CachedReadOnlyMixin, date_str: str
    ) -> list[RateRecord] | None:
        """Return records from the repository hook for one date."""
        return None

    def cached_rate_dates(self: CachedReadOnlyMixin) -> list[str]:
        """Return sorted dates of valid local entries without modifying them."""
        self._prepare_rate_repository()
        dates = set(self._rate_repository_dates())
        dates.update(entry.date for entry in self._cache.list_entries())
        return sorted(dates)

    def read_cached_rates(
        self: CachedReadOnlyMixin, dates: Iterable[str] | None = None
    ) -> dict[str, list[RateRecord]]:
        """Return local records for ``dates`` using read-only access only."""
        self._prepare_rate_repository()
        selected_dates = self.cached_rate_dates() if dates is None else dates
        result: dict[str, list[RateRecord]] = {}
        for date_str in selected_dates:
            records = self._read_rate_repository(date_str)
            if not records:
                records = self._cache.get(
                    date_str, ttl_minutes=None, read_only=True
                )
            if records:
                result[date_str] = records
        return result
