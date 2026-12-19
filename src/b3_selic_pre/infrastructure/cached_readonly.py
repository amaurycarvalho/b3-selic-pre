"""Read-only access to cached rate dates and records."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from b3_selic_pre.domain.models import RateRecord


class CachedReadOnlyMixin:
    """Expose read-only cache access for clients backed by DiskCache."""

    _cache: Any

    def cached_rate_dates(self: CachedReadOnlyMixin) -> list[str]:
        """Return sorted dates of valid cache entries without modifying them."""
        return sorted({entry.date for entry in self._cache.list_entries()})

    def read_cached_rates(
        self: CachedReadOnlyMixin, dates: Iterable[str] | None = None
    ) -> dict[str, list[RateRecord]]:
        """Return cached records for ``dates`` using read-only access only."""
        selected_dates = self.cached_rate_dates() if dates is None else dates
        result: dict[str, list[RateRecord]] = {}
        for date_str in selected_dates:
            records = self._cache.get(
                date_str, ttl_minutes=None, read_only=True
            )
            if records:
                result[date_str] = records
        return result
