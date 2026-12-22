"""Importação incremental do cache bruto de mercado para o SQLite."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.catalog import (
    LEGACY_GOLD_SOURCE,
    SOURCE_B3_BDI,
    SOURCE_BCB_FOCUS,
    SOURCE_BCB_SGS_1,
    SOURCE_BCB_SGS_13621,
    SOURCE_BCB_SGS_27810,
    SOURCE_BCB_SGS_27842,
    SOURCE_DOL_FRONT,
    SOURCE_YAHOO_GC_F,
    CatalogError,
    validate_source,
)
from b3_selic_pre.infrastructure.persistence.market_import_base import (
    load_json,
    require_dict,
    require_list,
    validate_wrapper,
)
from b3_selic_pre.infrastructure.persistence.market_import_observations import (
    date_files,
    date_observation,
    snapshot_label,
    snapshot_observation,
)
from b3_selic_pre.infrastructure.persistence.market_import_parsing import (
    focus_fetched_at,
    focus_records,
    legacy_or_direct_payload,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_FOCUS,
    RawRetentionStore,
    database_of,
    market_domain_for_source,
)

if TYPE_CHECKING:
    from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache

DATE_SOURCES: tuple[str, ...] = (
    SOURCE_BCB_SGS_1,
    SOURCE_B3_BDI,
    SOURCE_DOL_FRONT,
    SOURCE_YAHOO_GC_F,
)
SNAPSHOT_SOURCES: tuple[str, ...] = (
    SOURCE_BCB_SGS_13621,
    SOURCE_BCB_SGS_27810,
    SOURCE_BCB_SGS_27842,
)
IMPORT_SOURCES: tuple[str, ...] = (*DATE_SOURCES, *SNAPSHOT_SOURCES)
ALL_SOURCES: tuple[str, ...] = (*IMPORT_SOURCES, SOURCE_BCB_FOCUS)


class MarketImporter:
    """Import raw market cache into a ``SqliteMarketRepository``."""

    def __init__(
        self: MarketImporter,
        repository: object,
        cache_dir: str | Path | None = None,
        raw: MarketRawCache | None = None,
    ) -> None:
        """Store the repository and raw cache location."""
        self._repository = repository
        if raw is not None:
            self._cache_dir = Path(raw.cache_dir)
        elif cache_dir is not None:
            self._cache_dir = Path(cache_dir)
        else:
            from b3_selic_pre.infrastructure.market.raw_cache import (
                market_cache_root,
            )

            self._cache_dir = market_cache_root()
        self._raw_dir = self._cache_dir / "raw"

    def _retention_store(self: MarketImporter) -> RawRetentionStore | None:
        database = database_of(self._repository)
        if database is None:
            return None
        return RawRetentionStore(database)

    def _record_file(
        self: MarketImporter,
        source_key: str,
        path: Path,
        domain: str | None = None,
    ) -> None:
        store = self._retention_store()
        if store is None:
            return
        key = path.relative_to(self._raw_dir).as_posix()
        store.record_file(
            domain or market_domain_for_source(source_key), key, path
        )

    def _import_date_source(self: MarketImporter, source_key: str) -> bool:
        files = date_files(self._raw_dir / source_key)
        if not files:
            return False
        observations = []
        for path in files:
            payload = require_dict(
                load_json(path), f"cache bruto {path}"
            )
            observations.append(date_observation(source_key, path, payload))
        imported = bool(
            self._repository.import_observations(  # type: ignore[attr-defined]
                source_key, observations
            )
        )
        for path in files:
            self._record_file(source_key, path)
        return imported

    def _import_snapshot_source(
        self: MarketImporter, source_key: str
    ) -> bool:
        path = self._raw_dir / source_key / "snapshot.json"
        if not path.exists():
            return False
        payload = require_dict(
            load_json(path), f"snapshot {source_key}"
        )
        validate_wrapper(payload, str(path))
        declared = payload.get("fonte")
        if isinstance(declared, str) and declared != source_key:
            raise PersistenceValidationError(
                f"Fonte {declared!r} não coincide com {source_key!r} "
                f"em {path}."
            )
        points = require_list(
            payload.get("points"), f"points de {source_key}"
        )
        if not points:
            return False
        label = snapshot_label(source_key, payload)
        observations = [
            snapshot_observation(source_key, payload, point, label)
            for point in points
        ]
        imported = bool(
            self._repository.import_observations(  # type: ignore[attr-defined]
                source_key, observations
            )
        )
        self._record_file(source_key, path)
        return imported

    def _import_focus(self: MarketImporter) -> bool:
        path = self._raw_dir / SOURCE_BCB_FOCUS / "focus.json"
        if not path.exists():
            return False
        document = require_dict(
            load_json(path), "documento Focus bruto"
        )
        payload = legacy_or_direct_payload(document)
        fetched = focus_fetched_at(document, payload)
        records = focus_records(payload, fetched)
        if not records:
            return False
        imported = bool(
            self._repository.upsert_focus_expectations(  # type: ignore[attr-defined]
                records
            )
        )
        self._record_file(SOURCE_BCB_FOCUS, path, DOMAIN_FOCUS)
        return imported

    def import_source(self: MarketImporter, source_key: str) -> bool:
        """Import a single known source from its raw cache."""
        if source_key == LEGACY_GOLD_SOURCE:
            raise PersistenceValidationError(
                "A série ouro_derivado não é persistida; derive na leitura."
            )
        try:
            validate_source(source_key)
        except CatalogError as exc:
            raise PersistenceValidationError(str(exc)) from exc
        handlers: dict[str, Callable[[str], bool]] = {
            SOURCE_BCB_FOCUS: lambda _key: self._import_focus(),
            **{
                key: self._import_date_source for key in DATE_SOURCES
            },
            **{
                key: self._import_snapshot_source
                for key in SNAPSHOT_SOURCES
            },
        }
        handler = handlers.get(source_key)
        if handler is None:
            raise PersistenceValidationError(
                f"Fonte de mercado sem importador: {source_key!r}."
            )
        return handler(source_key)

    def import_all(self: MarketImporter) -> dict[str, bool]:
        """Import every available raw source without network."""
        return {
            source_key: self.import_source(source_key)
            for source_key in ALL_SOURCES
        }

    def ensure_source(self: MarketImporter, source_key: str) -> bool:
        """Ensure one source is imported from the raw cache."""
        return self.import_source(source_key)

    def reconstruct(self: MarketImporter) -> dict[str, bool]:
        """Rebuild all available series from raw cache."""
        return self.import_all()


__all__ = [
    "ALL_SOURCES",
    "DATE_SOURCES",
    "IMPORT_SOURCES",
    "SNAPSHOT_SOURCES",
    "MarketImporter",
]
