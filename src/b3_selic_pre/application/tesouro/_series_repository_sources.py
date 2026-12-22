"""Seleção de fontes, janelas e construção de snapshots do repositório."""

from __future__ import annotations

from collections.abc import Sequence

from b3_selic_pre.application.tesouro._estoque_overlay import merge_estoque
from b3_selic_pre.application.tesouro._series_batch import (
    build_demanda_snapshot,
    build_estoque_snapshot,
    build_fluxo_snapshot,
)
from b3_selic_pre.application.tesouro._series_snapshot import (
    SeriesSourceSnapshot,
    cutoff,
)

ALL_SERIES = ("estoque", "demanda", "fluxo")
SOURCE_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    "estoque": ("estoque", "estoque-btd"),
    "demanda": ("vendas",),
    "fluxo": ("vendas", "recompra"),
}


def metadata_rows(repository: object) -> list[object]:
    """Return metadata rows when the repository supports them."""
    metadata_all = getattr(repository, "metadata_all", None)
    if not callable(metadata_all):
        return []
    return list(metadata_all())


def source_maps(
    rows: list[object],
) -> tuple[dict[str, object], dict[str, object]]:
    """Index metadata rows by source key for hashes and dates."""
    hashes: dict[str, object] = {}
    metadata: dict[str, object] = {}
    for row in rows:
        key = getattr(row, "source_key", None)
        if isinstance(key, str):
            hashes[key] = getattr(row, "import_sha256", None)
            metadata[key] = row
    return hashes, metadata


def extracted_from(rows: list[object]) -> str | None:
    """Build the extraction timestamp summary from metadata rows."""
    stamps: list[str] = []
    for metadata in rows:
        for name in ("checked_at", "downloaded_at", "imported_at"):
            value = getattr(metadata, name, None)
            if isinstance(value, str) and value:
                stamps.append(value)
                break
    return max(stamps) if stamps else None


def window_start(
    metadata: dict[str, object],
    keys: tuple[str, ...],
    *,
    daily: bool,
) -> str | None:
    """Return a 3-year window start when every source date is known."""
    latest_values: list[str] = []
    expected_length = 10 if daily else 7
    for key in keys:
        row = metadata.get(key)
        value = getattr(row, "last_data_date", None) if row else None
        if not isinstance(value, str) or len(value) != expected_length:
            return None
        latest_values.append(value)
    if not latest_values:
        return None
    start = cutoff(max(latest_values))
    return start[:10] if daily else start[:7]


def combined_start(starts: Sequence[str | None]) -> str | None:
    """Take the earliest start only when every requested start is known."""
    if not starts or any(item is None for item in starts):
        return None
    return min(item for item in starts if item is not None)


def snapshot_signature(
    name: str, hashes: dict[str, object]
) -> tuple[tuple[str, object], ...]:
    """Return the dependency hashes that identify a snapshot version."""
    return tuple((key, hashes.get(key)) for key in SOURCE_DEPENDENCIES[name])


def sales_start(
    metadata: dict[str, object], names: Sequence[str]
) -> str | None:
    """Return the earliest sales window start needed by ``names``."""
    starts: list[str | None] = []
    if "demanda" in names:
        starts.append(window_start(metadata, ("vendas",), daily=True))
    if "fluxo" in names:
        starts.append(
            window_start(metadata, ("vendas", "recompra"), daily=True)
        )
    return combined_start(starts)


def redemptions_start(metadata: dict[str, object]) -> str | None:
    """Return the redemption window start needed for net flow."""
    return window_start(metadata, ("vendas", "recompra"), daily=True)


def inventory_start(metadata: dict[str, object]) -> str | None:
    """Return the monthly inventory window start."""
    return window_start(metadata, ("estoque", "estoque-btd"), daily=False)


def read_sales_window(
    repository: object, inicio: str | None
) -> list[object]:
    """Read sales, applying the window filter when available."""
    if inicio is not None:
        return list(repository.read_sales(inicio=inicio))  # type: ignore[attr-defined]
    return list(repository.read_sales())  # type: ignore[attr-defined]


class SalesWindowCache:
    """Cache raw sales records for one provider session."""

    def __init__(self: SalesWindowCache) -> None:
        """Start with no cached sales window."""
        self._entry: tuple[object, str | None, list[object]] | None = None

    def read(
        self: SalesWindowCache,
        repository: object,
        metadata: dict[str, object],
        hashes: dict[str, object],
        names: list[str],
    ) -> list[object] | None:
        """Return sales for ``names``, reusing a covering cached window."""
        if not names:
            return None
        inicio = sales_start(metadata, names)
        source_hash = hashes.get("vendas")
        entry = self._entry
        if entry is not None and entry[0] == source_hash:
            cached_start = entry[1]
            if cached_start is None or (
                inicio is not None and cached_start <= inicio
            ):
                return entry[2]
        sales = read_sales_window(repository, inicio)
        self._entry = (source_hash, inicio, sales)
        return sales


def read_redemptions_window(
    repository: object, inicio: str | None
) -> list[object]:
    """Read early redemptions, applying the window filter when available."""
    if hasattr(repository, "read_redemptions"):
        if inicio is not None:
            return list(repository.read_redemptions(inicio=inicio))  # type: ignore[attr-defined]
        return list(repository.read_redemptions())  # type: ignore[attr-defined]
    if inicio is not None:
        return list(repository.read_resgates(inicio=inicio))  # type: ignore[attr-defined]
    return list(repository.read_resgates())  # type: ignore[attr-defined]


def read_inventory_window(
    repository: object, inicio: str | None
) -> list[object]:
    """Read and merge CKAN/BTD inventory within the monthly window."""
    if inicio is not None:
        ckan = repository.read_inventory_ckan(inicio=inicio)  # type: ignore[attr-defined]
        btd = repository.read_inventory_btd(inicio=inicio)  # type: ignore[attr-defined]
    else:
        ckan = repository.read_inventory_ckan()  # type: ignore[attr-defined]
        btd = repository.read_inventory_btd()  # type: ignore[attr-defined]
    return list(merge_estoque(list(ckan), list(btd)))


def build_snapshot(
    name: str,
    sales: list[object] | None,
    redemptions: list[object] | None,
    inventory: list[object] | None,
) -> SeriesSourceSnapshot | None:
    """Build one snapshot from the already loaded source records."""
    if name == "estoque":
        return build_estoque_snapshot(inventory or ())
    if name == "demanda":
        return build_demanda_snapshot(sales or ())
    return build_fluxo_snapshot(sales or (), redemptions or ())


__all__ = [
    "ALL_SERIES",
    "SOURCE_DEPENDENCIES",
    "SalesWindowCache",
    "build_snapshot",
    "combined_start",
    "extracted_from",
    "inventory_start",
    "metadata_rows",
    "read_inventory_window",
    "read_redemptions_window",
    "read_sales_window",
    "redemptions_start",
    "sales_start",
    "snapshot_signature",
    "source_maps",
    "window_start",
]
