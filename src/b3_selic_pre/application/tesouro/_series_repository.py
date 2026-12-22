"""Séries analíticas do Tesouro Direto alimentadas pelo repositório."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from b3_selic_pre.application.tesouro._estoque_overlay import merge_estoque
from b3_selic_pre.application.tesouro._series_batch import (
    build_series_snapshots,
)
from b3_selic_pre.application.tesouro._series_cached import (
    CachedTesouroSeriesProvider,
)
from b3_selic_pre.application.tesouro._series_contract import (
    SeriesKey,
    SeriesPoint,
    SeriesProvider,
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


class RepositoryTesouroSeriesProvider:
    """Produces normalised series from repository queries only."""

    def __init__(
        self: RepositoryTesouroSeriesProvider, repository: object
    ) -> None:
        """Store the Tesouro repository port."""
        self._repository: object = repository
        self._data: RepositorySeriesData | None = None
        self._signature: tuple[object, ...] | None = None

    def load(self: RepositoryTesouroSeriesProvider) -> RepositorySeriesData:
        """Load normalised records and rebuild when origins change."""
        rows = _metadata_rows(self._repository)
        signature = _signature(rows)
        if self._data is not None and self._signature == signature:
            return self._data
        repo = self._repository
        vendas = list(repo.read_sales())  # type: ignore[attr-defined]
        resgates = list(repo.read_resgates())  # type: ignore[attr-defined]
        ckan = list(repo.read_inventory_ckan())  # type: ignore[attr-defined]
        btd = list(repo.read_inventory_btd())  # type: ignore[attr-defined]
        snapshots = build_series_snapshots(
            vendas, resgates, merge_estoque(ckan, btd)
        )
        provider = CachedTesouroSeriesProvider(
            estoque=_points(snapshots, "estoque"),
            demanda=_points(snapshots, "demanda"),
            fluxo=_points(snapshots, "fluxo"),
        )
        self._signature = signature
        self._data = RepositorySeriesData(
            snapshots, provider, _extracted_from(rows)
        )
        return self._data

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


def _points(
    snapshots: dict[str, SeriesSourceSnapshot], name: str
) -> tuple[SeriesPoint, ...]:
    snapshot = snapshots.get(name)
    return snapshot.points if snapshot is not None else ()


def _metadata_rows(repository: object) -> list[object]:
    metadata_all = getattr(repository, "metadata_all", None)
    if not callable(metadata_all):
        return []
    return list(metadata_all())


def _signature(rows: list[object]) -> tuple[object, ...] | None:
    if not rows:
        return None
    return tuple(
        (
            getattr(row, "source_key", None),
            getattr(row, "import_sha256", None),
        )
        for row in rows
    )


def _extracted_from(rows: list[object]) -> str | None:
    stamps: list[str] = []
    for metadata in rows:
        for name in ("checked_at", "downloaded_at", "imported_at"):
            value = getattr(metadata, name, None)
            if isinstance(value, str) and value:
                stamps.append(value)
                break
    return max(stamps) if stamps else None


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
