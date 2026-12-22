"""Fábrica de adaptadores e serviços do Tesouro Direto."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from b3_selic_pre.application.tesouro import (
    RepositoryTesouroSeriesProvider,
    TesouroSeriesProvider,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.tesouro_btd import TesouroBtdClient
from b3_selic_pre.infrastructure.tesouro_btd_cache import TesouroBtdCache
from b3_selic_pre.infrastructure.tesouro_cache import (
    TesouroCache,
    tesouro_cache_dir,
)
from b3_selic_pre.infrastructure.tesouro_cached_client import (
    TesouroDiretoClient,
)
from b3_selic_pre.infrastructure.tesouro_importer import (
    TesouroImporter,
    TesouroRepositoryPrecompute,
)


@dataclass
class TesouroServices:
    """Repositório, clientes e serviços do Tesouro compartilhados."""

    repository: object
    client: TesouroDiretoClient
    btd_client: TesouroBtdClient
    importer: TesouroImporter
    provider: RepositoryTesouroSeriesProvider
    provider_factory: object
    precompute: TesouroRepositoryPrecompute
    calendar: object | None = None

    @property
    def series_provider(
        self: TesouroServices,
    ) -> RepositoryTesouroSeriesProvider:
        """Alias for the repository-backed series provider."""
        return self.provider

    @property
    def series_service(
        self: TesouroServices,
    ) -> RepositoryTesouroSeriesProvider:
        """Alias for the repository-backed series provider."""
        return self.provider


def _cache_directory(
    cache_dir: str | Path | None,
    cache: TesouroCache | None,
    btd_cache: TesouroBtdCache | None,
) -> Path | None:
    if cache_dir is not None:
        return Path(cache_dir)
    if cache is not None:
        return Path(cache.cache_dir)
    if btd_cache is not None:
        return Path(btd_cache.cache_dir)
    return tesouro_cache_dir()


def build_tesouro_services(
    cache_dir: str | Path | None = None,
    *,
    repository: object | None = None,
    database: Database | None = None,
    cache: TesouroCache | None = None,
    source: object | None = None,
    btd_cache: TesouroBtdCache | None = None,
    btd_source: object | None = None,
    calendar: object | None = None,
    provider: RepositoryTesouroSeriesProvider | None = None,
) -> TesouroServices:
    """Build the Tesouro services, allowing injected adapters."""
    selected_dir = _cache_directory(cache_dir, cache, btd_cache)
    repo = (
        repository
        if repository is not None
        else SqliteTesouroRepository(database or Database())
    )
    selected_cache = cache or TesouroCache(
        selected_dir, calendar=calendar
    )
    selected_btd_cache = btd_cache or TesouroBtdCache(selected_dir)
    client = TesouroDiretoClient(
        cache=selected_cache,
        source=source,  # type: ignore[arg-type]
        repository=repo,
    )
    btd_client = TesouroBtdClient(
        cache=selected_btd_cache,
        source=btd_source,  # type: ignore[arg-type]
        repository=repo,
    )
    importer = TesouroImporter(repo, str(selected_dir))
    series_provider = provider or RepositoryTesouroSeriesProvider(repo)
    return TesouroServices(
        repository=repo,
        client=client,
        btd_client=btd_client,
        importer=importer,
        provider=series_provider,
        provider_factory=TesouroSeriesProvider,
        precompute=TesouroRepositoryPrecompute(importer),
        calendar=calendar,
    )


__all__ = ["TesouroServices", "build_tesouro_services"]
