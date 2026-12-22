"""Cached facade over the B3 client with disk-backed rate caching."""

from __future__ import annotations

import concurrent.futures
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from b3_selic_pre.application.errors import CommunicationError
from b3_selic_pre.application.use_cases import evolution_dates
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure import b3_client
from b3_selic_pre.infrastructure.cached_client_repository import (
    RepositoryRateMixin,
)
from b3_selic_pre.infrastructure.cached_client_support import (
    notify_source,
    wrap_communication_errors,
)
from b3_selic_pre.infrastructure.cached_readonly import CachedReadOnlyMixin
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.rates_bridge import (
    RateHistoryBridge,
)

_PER_DATE_COMMUNICATION_ERRORS = (
    CommunicationError,
    *b3_client.COMMUNICATION_EXCEPTIONS,
)


class CachedB3Client(RepositoryRateMixin, CachedReadOnlyMixin):
    """B3 client that caches fetched rates on disk to avoid re-fetching."""

    def __init__(
        self: CachedB3Client,
        cache_dir: str | None = None,
        ttl_minutes: int = 360,
        max_age_days: int = 30,
        calendar: object | None = None,
        repository: object | None = None,
        bridge: RateHistoryBridge | None = None,
        cache: DiskCache | None = None,
    ) -> None:
        """Initialize the client with the given cache settings."""
        self._cache = cache if cache is not None else DiskCache(cache_dir)
        self._ttl_minutes = ttl_minutes
        self._max_age_days = max_age_days
        self.calendar = calendar
        self._repository = (
            repository
            if repository is not None
            else getattr(bridge, "repository", None)
        )
        if bridge is not None:
            self._bridge = bridge
        elif self._repository is not None:
            self._bridge = RateHistoryBridge(self._repository, self._cache)
        else:
            self._bridge = None
        self._fetch_source = threading.local()

    def _now(self: CachedB3Client) -> datetime:
        """Return the current UTC timestamp through the patchable clock."""
        return datetime.now(UTC)

    @wrap_communication_errors
    def fetch_reference_rates(
        self: CachedB3Client,
        date_str: str,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
        **kwargs: object,
    ) -> list[RateRecord]:
        """Return reference rates for ``date_str``, using local data unless ``force``."""
        if not force:
            cached = self._read_local(date_str, None)
            if cached is not None:
                if source_callback:
                    source_callback(f"Cache ({date_str})")
                return cached
        records = b3_client.fetch_reference_rates(date_str, **kwargs)
        today = datetime.now(UTC).date().isoformat()
        ttl = self._ttl_minutes if date_str == today else None
        if self._store_curve(date_str, records, "GetList", ttl):
            self._cache.housekeeping(
                max_age_days=self._max_age_days,
                repository=self._repository,
                bridge=self._bridge,
                lock_path=getattr(self._bridge, "lock_path", None),
            )
        if source_callback:
            source_callback("API B3")
        return records

    @wrap_communication_errors
    def fetch_rates_download(
        self: CachedB3Client,
        date_str: str,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
    ) -> list[RateRecord]:
        """Return download rates for ``date_str``, using local data unless ``force``."""
        if not force:
            cached = self._read_local(date_str, None)
            if cached is not None:
                if source_callback:
                    source_callback(f"Cache ({date_str})")
                return cached
        records = b3_client.fetch_rates_download(date_str)
        if self._store_curve(date_str, records, "GetDownloadFile", None):
            self._cache.housekeeping(
                max_age_days=self._max_age_days,
                repository=self._repository,
                bridge=self._bridge,
                lock_path=getattr(self._bridge, "lock_path", None),
            )
        if source_callback:
            source_callback("Arquivo oficial B3")
        return records

    @wrap_communication_errors
    def fetch_rates_for_date(
        self: CachedB3Client,
        date_str: str,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
        **kwargs: object,
    ) -> list[RateRecord]:
        """Return rates for ``date_str`` using the correct source and cache."""
        today = datetime.now(UTC).date().isoformat()
        ttl = self._ttl_minutes if date_str == today else None
        if not force:
            cached = self._read_local(date_str, ttl)
            if cached is not None:
                if source_callback:
                    source_callback(f"Cache ({date_str})")
                return cached
        records, source = b3_client.fetch_rates_for_date(
            date_str, today=today, **kwargs
        )
        if self._store_curve(date_str, records, source, ttl):
            self._cache.housekeeping(
                max_age_days=self._max_age_days,
                repository=self._repository,
                bridge=self._bridge,
                lock_path=getattr(self._bridge, "lock_path", None),
            )
        if source_callback:
            source_callback(
                "API B3" if source == "GetList" else "Arquivo oficial B3"
            )
        return records

    @wrap_communication_errors
    def fetch_historical_rates(
        self: CachedB3Client,
        base_date: str,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
        **kwargs: object,
    ) -> dict[str, list[RateRecord]]:
        """Return historical rates for the evolution window ending at ``base_date``."""
        today = datetime.now(UTC).date().isoformat()
        dates = evolution_dates(base_date, self.calendar)
        results: dict[str, list[RateRecord]] = {}
        cached_count = 0
        progress_callback: Callable[[int, int], None] | None = kwargs.get(
            "progress_callback"
        )
        self._prepare_rate_repository()
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = {
                executor.submit(self._fetch_one, d, force, today): d for d in dates
            }
            for i, future in enumerate(concurrent.futures.as_completed(futures)):
                date_str, records, from_cache = future.result()
                results[date_str] = records
                if from_cache:
                    cached_count += 1
                if progress_callback:
                    progress_callback(i + 1, len(dates))

        self._cache.housekeeping(
            max_age_days=self._max_age_days,
            repository=self._repository,
            bridge=self._bridge,
            lock_path=getattr(self._bridge, "lock_path", None),
        )
        self._notify_source(source_callback, cached_count, len(dates))
        return results

    def _fetch_one(
        self: CachedB3Client,
        date_str: str,
        force: bool,
        today: str,
    ) -> tuple[str, list[RateRecord], bool]:
        """Fetch a single date from local data when possible, otherwise from the API."""
        ttl = self._ttl_minutes if date_str == today else None
        if not force:
            cached = self._read_local(date_str, ttl)
            if cached is not None:
                return date_str, cached, True
        try:
            records = self._fetch_from_api(date_str, today)
        except _PER_DATE_COMMUNICATION_ERRORS:
            return date_str, [], False
        source = getattr(self._fetch_source, "value", None)
        if source is None:
            source = "GetList" if date_str == today else "GetDownloadFile"
        self._store_curve(date_str, records, source, ttl)
        return date_str, records, False

    def _fetch_from_api(self: CachedB3Client, date_str: str, today: str) -> list[RateRecord]:
        """Fetch a date's rates from B3 using the source selected for that date."""
        try:
            del self._fetch_source.value
        except AttributeError:
            pass
        records, source = b3_client.fetch_rates_for_date(
            date_str, today=today, page_size=100
        )
        self._fetch_source.value = source
        return records

    _notify_source = staticmethod(notify_source)
