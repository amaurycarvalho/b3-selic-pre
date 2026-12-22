"""Cliente com cache por recurso para os datasets do Tesouro Direto."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from b3_selic_pre.application.errors import CommunicationError
from b3_selic_pre.application.tesouro import (
    RESGATE_KEYS,
    TesouroDataError,
    combine_metadata,
    parse_resgates,
    parse_vendas,
)
from b3_selic_pre.domain.models import (
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.tesouro_cache import (
    SCHEMA_VERSION,
    TesouroCache,
)
from b3_selic_pre.infrastructure.tesouro_cached_helpers import (
    cached_value,
    from_cache,
)
from b3_selic_pre.infrastructure.tesouro_calendar_hook import ensure_calendar
from b3_selic_pre.infrastructure.tesouro_client import (
    TesouroDownload,
    TesouroResource,
    TesouroSourceClient,
)
from b3_selic_pre.infrastructure.tesouro_importer import TesouroImporter
from b3_selic_pre.infrastructure.tesouro_repository_bridge import (
    TesouroRepositoryBridge,
)
from b3_selic_pre.infrastructure.tesouro_retention import (
    cleanup_tesouro_raw,
)

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


class TesouroDiretoClient(TesouroRepositoryBridge):
    """Fetches Tesouro datasets through the conditional cached source."""

    def __init__(
        self: TesouroDiretoClient,
        cache: TesouroCache | None = None,
        source: TesouroSourceClient | None = None,
        repository: object | None = None,
    ) -> None:
        """Initialize the cached client and optional repository."""
        self._cache = cache or TesouroCache()
        self._source = source or TesouroSourceClient()
        self._repository = repository
        self._importer = (
            TesouroImporter(repository, str(self._cache.cache_dir))
            if repository is not None
            else None
        )

    @property
    def cache_dir(self: TesouroDiretoClient) -> object:
        """Expose the base cache directory for resource caches."""
        return self._cache.cache_dir

    @property
    def repository(self: TesouroDiretoClient) -> object | None:
        """Expose the injected repository, when present."""
        return self._repository

    def _cleanup_raw(self: TesouroDiretoClient) -> None:
        try:
            cleanup_tesouro_raw(
                self._cache.cache_dir, self._repository
            )
        except Exception as exc:
            logger.warning(
                "Falha no housekeeping do bruto do Tesouro: %s", exc
            )

    def _resource_cache(self: TesouroDiretoClient, key: str) -> TesouroCache:
        return TesouroCache(
            self._cache.cache_dir,
            resource=key,
            calendar=getattr(self._cache, "calendar", None),
        )

    def fetch_vendas(
        self: TesouroDiretoClient,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
    ) -> tuple[list[VendaTesouroDireto], dict[str, object], str]:
        """Return sales, metadata and origin, using the cache when valid."""
        ensure_calendar(self._cache)
        cached = self._cache.read()
        if cached is not None and not force and self._cache.is_fresh(cached[1]):
            result = self._cached_sales_result(cached, source_callback)
            self._cleanup_raw()
            return result
        resource = self._source.discover()
        download = self._source.download(
            resource,
            etag=cached_value(cached, "etag"),
            last_modified=cached_value(cached, "last_modified"),
        )
        if download.status == 304:
            if cached is None:
                raise CommunicationError(
                    "Tesouro respondeu 304 sem cache local disponível."
                )
            metadata = self._cache.update_checked_at(cached[1], _now())
            result = self._cached_sales_result(
                (cached[0], metadata), source_callback
            )
            self._cleanup_raw()
            return result
        if download.data is None:
            raise CommunicationError("Download do Tesouro sem conteúdo.")
        sales = parse_vendas(download.data)
        metadata = self._metadata(resource, download, sales)
        self._cache.save(download.data, metadata)
        records = self._resolved(
            "vendas", list(sales), download.data, metadata
        )
        if source_callback:
            source_callback("Tesouro Transparente")
        self._cleanup_raw()
        return records, metadata, "Tesouro Transparente"

    def _cached_sales_result(
        self: TesouroDiretoClient,
        cached: tuple[bytes, dict[str, object]],
        source_callback: Callable[[str], None] | None,
    ) -> tuple[list[VendaTesouroDireto], dict[str, object], str]:
        if self._repository is None:
            return from_cache(cached, source_callback)
        if self._repo_matches("vendas", cached[0]):
            if source_callback:
                source_callback("Cache")
            return (
                self._repo_records("vendas"),
                cached[1],
                "cache",
            )
        sales = parse_vendas(cached[0])
        records = self._resolved(
            "vendas", list(sales), cached[0], cached[1]
        )
        if source_callback:
            source_callback("Cache")
        return records, cached[1], "cache"

    def fetch_resgates(
        self: TesouroDiretoClient,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
    ) -> tuple[list[ResgateTesouroDireto], dict[str, object], str]:
        """Return all redemption resources, isolating per-resource failures."""
        ensure_calendar(self._cache)
        resources = self._source.discover_resgates()
        records: list[ResgateTesouroDireto] = []
        metadata: dict[str, dict[str, object]] = {}
        errors: list[Exception] = []
        downloaded = False
        for key in RESGATE_KEYS:
            cache = self._resource_cache(key)
            try:
                parsed, meta, origin = self._fetch_one(
                    cache,
                    resources[key],
                    lambda data, key=key: parse_resgates(data, key),
                    lambda items: _redemption_dates(items),
                    force,
                )
                records.extend(parsed)
                metadata[key] = meta
                downloaded = downloaded or origin != "cache"
            except (CommunicationError, TesouroDataError) as exc:
                errors.append(exc)
                previous = self._redemption_fallback(
                    cache, key, exc
                )
                if previous is not None:
                    records.extend(previous[0])
                    metadata[key] = previous[1]
        if not metadata:
            raise errors[0] if errors else CommunicationError(
                "Nenhum recurso de resgate disponível."
            )
        if source_callback:
            source_callback(
                "Tesouro Transparente" if downloaded else "Cache"
            )
        self._cleanup_raw()
        return records, combine_metadata(metadata), (
            "Tesouro Transparente" if downloaded else "cache"
        )

    def fetch_estoque(
        self: TesouroDiretoClient,
        force: bool = False,
        source_callback: Callable[[str], None] | None = None,
    ) -> tuple[list[EstoqueTesouroDireto], dict[str, object], str]:
        """Return the monthly stock resource, preserving a valid cache."""
        ensure_calendar(self._cache)
        cache = self._resource_cache("estoque")
        resource = self._source.discover_estoque()
        records, metadata, origem = self._fetch_one(
            cache,
            resource,
            _parse_estoque,
            _stock_month_range,
            force,
        )
        if source_callback:
            source_callback(
                "Tesouro Transparente" if origem != "cache" else "Cache"
            )
        self._cleanup_raw()
        return records, metadata, origem

    def _fetch_one(
        self: TesouroDiretoClient,
        cache: TesouroCache,
        resource: TesouroResource,
        parser: Callable[[bytes], list[object]],
        date_range: Callable[[list[object]], tuple[str, str]],
        force: bool,
    ) -> tuple[list[object], dict[str, object], str]:
        key = cache.spec.key
        cached = cache.read()
        if cached is not None and not force and cache.is_fresh(cached[1]):
            if self._repo_matches(key, cached[0]):
                return (
                    self._repo_records(key),
                    cached[1],
                    "cache",
                )
            parsed = parser(cached[0])
            records = self._resolved(
                key, parsed, cached[0], cached[1]
            )
            return records, cached[1], "cache"
        download = self._source.download(
            resource,
            etag=cached_value(cached, "etag"),
            last_modified=cached_value(cached, "last_modified"),
        )
        if download.status == 304:
            if cached is None:
                raise CommunicationError(
                    "Tesouro respondeu 304 sem cache local disponível."
                )
            metadata = cache.update_checked_at(cached[1], _now())
            if self._repo_matches(key, cached[0]):
                return (
                    self._repo_records(key),
                    metadata,
                    "cache",
                )
            parsed = parser(cached[0])
            records = self._resolved(
                key, parsed, cached[0], metadata
            )
            return records, metadata, "cache"
        if download.data is None:
            raise CommunicationError("Download do Tesouro sem conteúdo.")
        records = parser(download.data)
        metadata = self._resource_metadata(
            resource, download, records, date_range(records)
        )
        cache.save(download.data, metadata)
        resolved = self._resolved(
            key, records, download.data, metadata
        )
        return resolved, metadata, "Tesouro Transparente"

    @staticmethod
    def _resource_metadata(
        resource: TesouroResource,
        download: TesouroDownload,
        records: list[object],
        date_range: tuple[str, str],
    ) -> dict[str, object]:
        now = _now()
        data = download.data or b""
        return {
            "schema_version": SCHEMA_VERSION,
            "dataset_name": resource.dataset_name,
            "dataset_id": resource.dataset_id,
            "resource_id": resource.resource_id,
            "resource_url": resource.resource_url,
            "etag": download.etag,
            "last_modified": download.last_modified or resource.last_modified,
            "downloaded_at": now,
            "checked_at": now,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "row_count": len(records),
            "first_data_date": date_range[0],
            "last_data_date": date_range[1],
        }

    @staticmethod
    def _metadata(
        resource: TesouroResource,
        download: TesouroDownload,
        sales: list[VendaTesouroDireto],
    ) -> dict[str, object]:
        dates = [sale.data_liquidacao for sale in sales]
        return TesouroDiretoClient._resource_metadata(
            resource, download, list(sales), (min(dates), max(dates))
        )


def _parse_estoque(data: bytes) -> list[object]:
    from b3_selic_pre.application.tesouro import parse_estoque

    return list(parse_estoque(data))


def _redemption_dates(records: list[object]) -> tuple[str, str]:
    dates = [item.data_resgate for item in records]  # type: ignore[attr-defined]
    return min(dates), max(dates)


def _stock_month_range(records: list[object]) -> tuple[str, str]:
    months = [item.mes for item in records]  # type: ignore[attr-defined]
    return min(months), max(months)
