"""Leitura das séries analíticas do Tesouro Direto via repositório."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from b3_selic_pre.application.tesouro import (
    RepositoryTesouroSeriesProvider,
    SeriesPoint,
)
from b3_selic_pre.presentation.tesouro_analise_data import AnaliseData
from b3_selic_pre.presentation.tesouro_chart_data import (
    KIND_APETITE,
    KIND_ESTOQUE,
    KIND_VISAO_GERAL,
)

_KIND_SOURCES = {
    KIND_ESTOQUE: ("estoque",),
    KIND_APETITE: ("demanda", "fluxo"),
    KIND_VISAO_GERAL: ("estoque", "demanda"),
}


class StoredSeriesLike(Protocol):
    """Snapshot shape consumed by the loader."""

    points: Sequence[SeriesPoint]
    latest_data_date: str
    source: str
    extracted_at: str | None
    titles: Sequence[str]


class SeriesCache(Protocol):
    """Compatibility protocol for injected series providers."""

    def expected_hashes(
        self: SeriesCache, name: str
    ) -> dict[str, str] | None:
        """Return the current hashes of a snapshot's raw sources."""
        return None

    def read(
        self: SeriesCache,
        name: str,
        expected_hashes: dict[str, str] | None = None,
    ) -> StoredSeriesLike | None:
        """Read a snapshot."""
        return None

    def has(self: SeriesCache, name: str) -> bool:
        """Return whether a snapshot exists."""
        return False


def _normalize_source(
    series_cache: object | None,
    series_provider: object | None,
    repository: object | None,
) -> tuple[object | None, object | None]:
    if series_provider is None and series_cache is not None:
        if hasattr(series_cache, "load"):
            series_provider = series_cache
        elif hasattr(series_cache, "read_sales"):
            repository = series_cache
    return series_provider, repository


def _load_provider(
    series_provider: object, names: tuple[str, ...]
) -> object:
    load_for = getattr(series_provider, "load_for", None)
    if callable(load_for):
        return load_for(names)
    return series_provider.load()  # type: ignore[attr-defined]


def _provider_available(
    series_provider: object, names: tuple[str, ...]
) -> bool:
    available = getattr(series_provider, "available", None)
    if callable(available):
        return bool(available(names))
    loaded = series_provider.load()  # type: ignore[attr-defined]
    return all(name in loaded.snapshots for name in names)


def _repository_data(
    kind: str,
    series_provider: object | None,
    repository: object | None,
) -> AnaliseData | None:
    if series_provider is None and repository is not None:
        series_provider = RepositoryTesouroSeriesProvider(repository)
    if series_provider is None:
        return None
    names = _KIND_SOURCES[kind]
    loaded = _load_provider(series_provider, names)
    if not all(name in loaded.snapshots for name in names):  # type: ignore[attr-defined]
        return None
    reference = loaded.snapshots[names[0]]  # type: ignore[attr-defined]
    fluxo = loaded.snapshots.get("fluxo")  # type: ignore[attr-defined]
    return AnaliseData(
        provider=loaded.provider,  # type: ignore[attr-defined]
        titles=loaded.titles(names),  # type: ignore[attr-defined]
        latest_data_date=reference.latest_data_date,
        source="Cache",
        extracted_at=loaded.extracted_at,  # type: ignore[attr-defined]
        fluxo_latest_data_date=(
            fluxo.latest_data_date if fluxo is not None else None
        ),
    )


def series_data(
    series_cache: SeriesCache | None,
    kind: str,
    *,
    series_provider: object | None = None,
    repository: object | None = None,
) -> AnaliseData | None:
    """Build sub-tab data from the repository, ignoring legacy snapshots."""
    series_provider, repository = _normalize_source(
        series_cache, series_provider, repository
    )
    return _repository_data(kind, series_provider, repository)


def series_available(
    series_cache: SeriesCache | None,
    kind: str,
    *,
    series_provider: object | None = None,
    repository: object | None = None,
) -> bool:
    """Return whether every series needed by a sub-tab exists."""
    series_provider, repository = _normalize_source(
        series_cache, series_provider, repository
    )
    if series_provider is None and repository is not None:
        series_provider = RepositoryTesouroSeriesProvider(repository)
    if series_provider is None:
        return False
    return _provider_available(series_provider, _KIND_SOURCES[kind])


__all__ = [
    "SeriesCache",
    "StoredSeriesLike",
    "series_available",
    "series_data",
]
