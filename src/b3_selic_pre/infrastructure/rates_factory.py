"""Fábrica de serviços repository-first do histórico SELIC Pré."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from b3_selic_pre.infrastructure.cached_client import CachedB3Client
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.rates_bridge import (
    RateHistoryBridge,
)
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    RateHistoryImporter,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRateRepository,
)
from b3_selic_pre.infrastructure.rates_cache import RateHistoryCacheReader


@dataclass
class RatesServices:
    """Banco lazy, repositório, ponte, cache bruto, cliente e leitor MCP."""

    repository: object
    cache: DiskCache
    importer: RateHistoryImporter | None
    bridge: RateHistoryBridge | None
    client: CachedB3Client
    cache_reader: RateHistoryCacheReader
    database: object | None = None
    calendar: object | None = None


def _isolated_database(selected_dir: Path | None) -> Database:
    if selected_dir is None:
        return Database()
    return Database(
        selected_dir.parent / f".{selected_dir.name}-b3-selic-pre.db"
    )


def _isolated_lock(selected_dir: Path | None) -> Path | None:
    if selected_dir is None:
        return None
    return selected_dir.parent / f".{selected_dir.name}-rates.lock"


def _resolve_cache(
    cache: DiskCache | None,
    cache_dir: str | Path | None,
) -> tuple[DiskCache, Path | None]:
    if cache is not None:
        cache_root = getattr(cache, "cache_dir", None)
        directory = (
            Path(cache_dir)
            if cache_dir is not None
            else Path(cache_root)
            if cache_root is not None
            else None
        )
        return cache, directory
    text = str(cache_dir) if cache_dir is not None else None
    selected = DiskCache(text)
    return selected, Path(cache_dir) if cache_dir is not None else None


def _resolve_repository(
    repository: object | None,
    database: Database | None,
    selected_dir: Path | None,
) -> tuple[object, Database | None]:
    if repository is not None:
        return repository, database
    selected_database = database or _isolated_database(selected_dir)
    return SqliteRateRepository(selected_database), selected_database


def _resolve_bridge(
    repository: object,
    selected_cache: DiskCache,
    selected_dir: Path | None,
    bridge: RateHistoryBridge | None,
    importer: RateHistoryImporter | None,
    lock_path: str | Path | None,
) -> RateHistoryBridge | None:
    if bridge is not None:
        return bridge
    if repository is None:
        return None
    return RateHistoryBridge(
        repository,
        selected_cache,
        importer=importer,
        lock_path=(
            Path(lock_path)
            if lock_path is not None
            else _isolated_lock(selected_dir)
        ),
    )


def _resolve_client(
    client: CachedB3Client | None,
    client_factory: Callable[..., CachedB3Client] | None,
    selected_cache: DiskCache,
    repository: object,
    bridge: RateHistoryBridge | None,
    calendar: object | None,
    ttl_minutes: int,
    max_age_days: int,
) -> CachedB3Client:
    if client is not None:
        return client
    factory = client_factory or CachedB3Client
    return factory(
        cache=selected_cache,
        repository=repository,
        bridge=bridge,
        calendar=calendar,
        ttl_minutes=ttl_minutes,
        max_age_days=max_age_days,
    )


def build_rates_services(
    cache_dir: str | Path | None = None,
    *,
    repository: object | None = None,
    database: Database | None = None,
    cache: DiskCache | None = None,
    bridge: RateHistoryBridge | None = None,
    importer: RateHistoryImporter | None = None,
    client: CachedB3Client | None = None,
    client_factory: Callable[..., CachedB3Client] | None = None,
    calendar: object | None = None,
    ttl_minutes: int = 360,
    max_age_days: int = 365,
    lock_path: str | Path | None = None,
) -> RatesServices:
    """Build rate services allowing injected adapters for tests."""
    selected_cache, selected_dir = _resolve_cache(cache, cache_dir)
    selected_repository, selected_database = _resolve_repository(
        repository, database, selected_dir
    )
    selected_bridge = _resolve_bridge(
        selected_repository,
        selected_cache,
        selected_dir,
        bridge,
        importer,
        lock_path,
    )
    selected_importer = importer or (
        selected_bridge.importer if selected_bridge is not None else None
    )
    selected_client = _resolve_client(
        client,
        client_factory,
        selected_cache,
        selected_repository,
        selected_bridge,
        calendar,
        ttl_minutes,
        max_age_days,
    )
    reader = RateHistoryCacheReader(
        selected_repository,
        bridge=selected_bridge,
        raw=selected_cache,
        ttl_minutes=ttl_minutes,
    )
    return RatesServices(
        repository=selected_repository,
        cache=selected_cache,
        importer=selected_importer,
        bridge=selected_bridge,
        client=selected_client,
        cache_reader=reader,
        database=selected_database,
        calendar=calendar,
    )

__all__ = ["RatesServices", "build_rates_services"]
