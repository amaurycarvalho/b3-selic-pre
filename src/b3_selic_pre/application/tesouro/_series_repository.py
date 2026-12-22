"""Séries analíticas do Tesouro Direto alimentadas pelo repositório."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from b3_selic_pre.application.tesouro._series_cached import (
    CachedTesouroSeriesProvider,
)
from b3_selic_pre.application.tesouro._series_contract import (
    SeriesKey,
    SeriesPoint,
    SeriesProvider,
)
from b3_selic_pre.application.tesouro._series_repository_sources import (
    ALL_SERIES,
    SOURCE_DEPENDENCIES,
    SalesWindowCache,
    build_snapshot,
    extracted_from,
    inventory_start,
    metadata_rows,
    read_inventory_window,
    read_redemptions_window,
    redemptions_start,
    snapshot_signature,
    source_maps,
)
from b3_selic_pre.application.tesouro._series_snapshot import (
    SeriesSourceSnapshot,
)


@dataclass(frozen=True)
class RepositorySeriesData:
    """Snapshots e provider prontos produzidos a partir do repositório."""

    snapshots: dict[str, SeriesSourceSnapshot]
    provider: CachedTesouroSeriesProvider
    extracted_at: str | None = None

    def titles(
        self: RepositorySeriesData, names: Iterable[str]
    ) -> tuple[str, ...]:
        """Return the union of titles of the requested snapshots."""
        titles: set[str] = set()
        for name in names:
            snapshot = self.snapshots.get(name)
            if snapshot is not None:
                titles.update(snapshot.titles)
        return tuple(sorted(titles))

    def latest_data_date(
        self: RepositorySeriesData, names: Iterable[str]
    ) -> str | None:
        """Return the newest latest_data_date among requested snapshots."""
        dates = [
            self.snapshots[name].latest_data_date
            for name in names
            if name in self.snapshots
        ]
        return max(dates) if dates else None

    def source(self: RepositorySeriesData, names: Iterable[str]) -> str:
        """Return the source label for persisted repository data."""
        return "Cache"

    def any(
        self: RepositorySeriesData, names: Iterable[str]
    ) -> bool:
        """Return whether any requested snapshot exists."""
        return any(name in self.snapshots for name in names)


def _points(
    snapshots: dict[str, SeriesSourceSnapshot], name: str
) -> tuple[SeriesPoint, ...]:
    snapshot = snapshots.get(name)
    return snapshot.points if snapshot is not None else ()


class RepositoryTesouroSeriesProvider:
    """Produces normalised series from repository queries only."""

    def __init__(
        self: RepositoryTesouroSeriesProvider, repository: object
    ) -> None:
        """Store the Tesouro repository port."""
        self._repository: object = repository
        self._snapshots: dict[str, SeriesSourceSnapshot] = {}
        self._signatures: dict[str, tuple[tuple[str, object], ...]] = {}
        self._extracted_at: str | None = None
        self._sales_cache = SalesWindowCache()

    def _stale(
        self: RepositoryTesouroSeriesProvider,
        name: str,
        hashes: dict[str, object],
    ) -> bool:
        return self._signatures.get(name) != snapshot_signature(name, hashes)

    def _store(
        self: RepositoryTesouroSeriesProvider,
        name: str,
        snapshot: SeriesSourceSnapshot | None,
        hashes: dict[str, object],
    ) -> None:
        if snapshot is None:
            self._snapshots.pop(name, None)
        else:
            self._snapshots[name] = snapshot
        self._signatures[name] = snapshot_signature(name, hashes)

    def _build_stale(
        self: RepositoryTesouroSeriesProvider,
        stale: list[str],
        metadata: dict[str, object],
        hashes: dict[str, object],
    ) -> None:
        needs_sales = [
            name for name in stale if name in ("demanda", "fluxo")
        ]
        sales = self._sales_cache.read(
            self._repository, metadata, hashes, needs_sales
        )
        redemptions = (
            read_redemptions_window(
                self._repository, redemptions_start(metadata)
            )
            if "fluxo" in stale
            else None
        )
        inventory = (
            read_inventory_window(
                self._repository, inventory_start(metadata)
            )
            if "estoque" in stale
            else None
        )
        for name in stale:
            snapshot = build_snapshot(
                name, sales, redemptions, inventory
            )
            self._store(name, snapshot, hashes)

    def _data(
        self: RepositoryTesouroSeriesProvider, names: tuple[str, ...]
    ) -> RepositorySeriesData:
        snapshots = {
            name: self._snapshots[name]
            for name in names
            if name in self._snapshots
        }
        provider = CachedTesouroSeriesProvider(
            estoque=_points(snapshots, "estoque"),
            demanda=_points(snapshots, "demanda"),
            fluxo=_points(snapshots, "fluxo"),
        )
        return RepositorySeriesData(
            snapshots, provider, self._extracted_at
        )

    def load_for(
        self: RepositoryTesouroSeriesProvider, names: Iterable[str]
    ) -> RepositorySeriesData:
        """Load only the requested snapshots, reusing cached ones."""
        requested = set(names)
        selected = tuple(
            name for name in ALL_SERIES if name in requested
        )
        rows = metadata_rows(self._repository)
        hashes, metadata = source_maps(rows)
        self._extracted_at = extracted_from(rows)
        stale = [name for name in selected if self._stale(name, hashes)]
        if stale:
            self._build_stale(stale, metadata, hashes)
        return self._data(selected)

    def load(
        self: RepositoryTesouroSeriesProvider,
    ) -> RepositorySeriesData:
        """Load normalised records and rebuild when origins change."""
        return self.load_for(ALL_SERIES)

    def available(
        self: RepositoryTesouroSeriesProvider, names: Iterable[str]
    ) -> bool:
        """Return whether every requested series has a source in storage."""
        rows = metadata_rows(self._repository)
        _hashes, metadata = source_maps(rows)
        for name in names:
            dependencies = SOURCE_DEPENDENCIES.get(name)
            if dependencies is None:
                continue
            if not any(key in metadata for key in dependencies):
                return False
        return True

    @property
    def provider(self: RepositoryTesouroSeriesProvider) -> SeriesProvider:
        """Return a provider-compatible view backed by the repository."""
        return _ProviderView(self)

    def fetch(
        self: RepositoryTesouroSeriesProvider,
        key: SeriesKey,
        start: str,
        end: str,
        bucket: str,
    ) -> list[SeriesPoint]:
        """Return series points from repository-backed snapshots."""
        return self.load().provider.fetch(key, start, end, bucket)

    def snapshots(
        self: RepositoryTesouroSeriesProvider,
    ) -> dict[str, SeriesSourceSnapshot]:
        """Return the built snapshots keyed by series name."""
        return dict(self.load().snapshots)


class _ProviderView:
    def __init__(
        self: _ProviderView, source: RepositoryTesouroSeriesProvider
    ) -> None:
        self._source = source

    def fetch(
        self: _ProviderView,
        key: SeriesKey,
        start: str,
        end: str,
        bucket: str,
    ) -> list[SeriesPoint]:
        return self._source.fetch(key, start, end, bucket)


def build_repository_series(
    repository: object,
) -> RepositoryTesouroSeriesProvider:
    """Create a repository-backed series provider."""
    return RepositoryTesouroSeriesProvider(repository)


TesouroRepositorySeriesProvider = RepositoryTesouroSeriesProvider

__all__ = [
    "RepositorySeriesData",
    "RepositoryTesouroSeriesProvider",
    "TesouroRepositorySeriesProvider",
    "build_repository_series",
]
