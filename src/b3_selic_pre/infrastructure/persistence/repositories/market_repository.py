"""Repositório SQLite normalizado das séries de mercado e expectativas Focus."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.catalog import (
    SOURCE_BCB_FOCUS,
    CatalogError,
    MarketSeriesDefinition,
    catalog_rows,
    validate_series,
    validate_source,
)
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketImportState,
    MarketObservation,
)
from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.repositories.base import (
    SqliteRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.market_repository_queries import (
    MarketQueryMixin,
)
from b3_selic_pre.infrastructure.persistence.repositories.market_repository_rows import (
    definition_from_row,
    focus_hash,
    last_focus_date,
    last_observation_date,
    now_iso,
    observation_hash,
    require_nonempty,
    require_text,
    validate_focus,
    validate_observation,
)

_UPSERT_SERIES_SQL = (
    "INSERT INTO market_series ("
    "series_id, name, description, unit, primary_source, "
    "alternative_source, periodicity, interpretation_rules, method, scale"
    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT(series_id) DO UPDATE SET "
    "name = excluded.name, description = excluded.description, "
    "unit = excluded.unit, primary_source = excluded.primary_source, "
    "alternative_source = excluded.alternative_source, "
    "periodicity = excluded.periodicity, "
    "interpretation_rules = excluded.interpretation_rules, "
    "method = excluded.method, scale = excluded.scale"
)

_UPSERT_OBSERVATION_SQL = (
    "INSERT INTO market_observations ("
    "series_id, reference_date, source_key, value_scaled, unit, "
    "method, fetched_at, imported_at"
    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT(series_id, reference_date, source_key) DO UPDATE SET "
    "value_scaled = excluded.value_scaled, unit = excluded.unit, "
    "method = excluded.method, fetched_at = excluded.fetched_at, "
    "imported_at = excluded.imported_at"
)

_UPSERT_FOCUS_SQL = (
    "INSERT INTO focus_expectations ("
    "indicator, reference_year, publication_date, statistic, source_key, "
    "value_text, fetched_at, imported_at"
    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT(indicator, reference_year, statistic, source_key, "
    "publication_date) DO UPDATE SET "
    "value_text = excluded.value_text, fetched_at = excluded.fetched_at, "
    "imported_at = excluded.imported_at"
)


def _catalog_definition(series_id: str) -> MarketSeriesDefinition:
    try:
        return validate_series(series_id)
    except CatalogError as exc:
        raise PersistenceValidationError(str(exc)) from exc


class SqliteMarketRepository(MarketQueryMixin, SqliteRepository):
    """SQLite adapter with static SQL and exact scaled decimals."""

    def __init__(self: SqliteMarketRepository, database: object) -> None:
        """Store the database and reset lazy initialization state."""
        super().__init__(database)  # type: ignore[arg-type]
        self._schema_ready = False

    def _ensure_schema(self: SqliteMarketRepository) -> None:
        if self._schema_ready:
            return
        self.database.initialize()
        with SqliteRepository.transaction(self) as connection:
            connection.executemany(
                _UPSERT_SERIES_SQL,
                [
                    (
                        item.series_id,
                        item.name,
                        item.description,
                        item.unit,
                        item.primary_source,
                        item.alternative_source,
                        item.periodicity,
                        item.interpretation_rules,
                        item.method,
                        item.scale,
                    )
                    for item in catalog_rows()
                ],
            )
        self._schema_ready = True

    @contextmanager
    def connection(
        self: SqliteMarketRepository,
    ) -> Iterator[sqlite3.Connection]:
        """Yield a connection after ensuring schema and catalog exist."""
        self._ensure_schema()
        with super().connection() as connection:
            yield connection

    @contextmanager
    def transaction(
        self: SqliteMarketRepository,
    ) -> Iterator[sqlite3.Connection]:
        """Yield a write transaction after ensuring schema exists."""
        self._ensure_schema()
        with super().transaction() as connection:
            yield connection

    def ensure_catalog(self: SqliteMarketRepository) -> None:
        """Ensure schema and the catalog rows are available."""
        self._ensure_schema()

    def catalog(self: SqliteMarketRepository) -> list[MarketSeriesDefinition]:
        """Return persisted catalog definitions in series-id order."""
        with translate_errors(
            "ler catálogo de mercado"
        ), self.connection() as connection:
            rows = connection.execute(
                "SELECT series_id, name, description, unit, "
                "primary_source, alternative_source, periodicity, "
                "interpretation_rules, method, scale "
                "FROM market_series ORDER BY series_id"
            ).fetchall()
        return [definition_from_row(tuple(row)) for row in rows]

    def series_definition(
        self: SqliteMarketRepository, series_id: str
    ) -> MarketSeriesDefinition | None:
        """Return one catalog definition by its series id."""
        try:
            validate_series(series_id)
        except CatalogError:
            return None
        with translate_errors(
            "ler série do catálogo de mercado"
        ), self.connection() as connection:
            row = connection.execute(
                "SELECT series_id, name, description, unit, "
                "primary_source, alternative_source, periodicity, "
                "interpretation_rules, method, scale "
                "FROM market_series WHERE series_id = ?",
                (series_id,),
            ).fetchone()
        return definition_from_row(tuple(row)) if row is not None else None

    def _upsert_state(
        self: SqliteMarketRepository,
        connection: sqlite3.Connection,
        state: MarketImportState,
    ) -> None:
        connection.execute(
            "INSERT INTO market_import_state ("
            "source_key, content_hash, imported_at, last_reference_date"
            ") VALUES (?, ?, ?, ?) "
            "ON CONFLICT(source_key) DO UPDATE SET "
            "content_hash = excluded.content_hash, "
            "imported_at = excluded.imported_at, "
            "last_reference_date = excluded.last_reference_date",
            (
                state.source_key,
                state.content_hash,
                state.imported_at,
                state.last_reference_date,
            ),
        )

    def _unchanged(
        self: SqliteMarketRepository,
        connection: sqlite3.Connection,
        source_key: str,
        digest: str,
    ) -> bool:
        state = self._stored_state(connection, source_key)
        if state is None or state.content_hash != digest:
            return False
        return self._source_has_rows(connection, source_key)

    def write_observations(
        self: SqliteMarketRepository,
        observations: Iterable[MarketObservation],
        *,
        imported_at: str | None = None,
    ) -> int:
        """Upsert observations atomically and return the number written."""
        rows = [validate_observation(item) for item in observations]
        stamp = imported_at or now_iso()
        with translate_errors(
            "gravar observações de mercado"
        ), self.transaction() as connection:
            connection.executemany(
                _UPSERT_OBSERVATION_SQL,
                [
                    (
                        row.series_id,
                        row.reference_date,
                        row.source_key,
                        row.value_scaled,
                        row.unit,
                        row.method,
                        row.fetched_at,
                        stamp,
                    )
                    for row in rows
                ],
            )
        return len(rows)

    def upsert_observations(
        self: SqliteMarketRepository,
        observations: Iterable[MarketObservation],
        *,
        imported_at: str | None = None,
    ) -> int:
        """Alias for :meth:`write_observations`."""
        return self.write_observations(
            observations, imported_at=imported_at
        )

    def import_observations(
        self: SqliteMarketRepository,
        source_key: str,
        observations: Iterable[MarketObservation],
        *,
        content_hash: str | None = None,
        imported_at: str | None = None,
        last_reference_date: str | None = None,
    ) -> bool:
        """Atomically upsert observations and incremental import state."""
        try:
            validate_source(source_key)
        except CatalogError as exc:
            raise PersistenceValidationError(str(exc)) from exc
        rows = [validate_observation(item) for item in observations]
        for row in rows:
            if row.source_key != source_key:
                raise PersistenceValidationError(
                    f"Observação com fonte {row.source_key!r} em "
                    f"importação de {source_key!r}."
                )
        digest = content_hash or observation_hash(rows)
        stamp = imported_at or now_iso()
        last = last_reference_date or last_observation_date(rows)
        state = MarketImportState(source_key, digest, stamp, last)
        with translate_errors(
            "importar observações de mercado"
        ), self.transaction() as connection:
            if self._unchanged(connection, source_key, digest):
                return False
            connection.executemany(
                _UPSERT_OBSERVATION_SQL,
                [
                    (
                        row.series_id,
                        row.reference_date,
                        row.source_key,
                        row.value_scaled,
                        row.unit,
                        row.method,
                        row.fetched_at,
                        stamp,
                    )
                    for row in rows
                ],
            )
            self._upsert_state(connection, state)
        return True

    def set_import_state(
        self: SqliteMarketRepository, state: MarketImportState
    ) -> None:
        """Store or update one incremental import state."""
        source = require_nonempty(state.source_key, "source_key")
        digest = require_nonempty(state.content_hash, "content_hash")
        imported_at = require_text(state.imported_at, "imported_at")
        normalized = MarketImportState(
            source,
            digest,
            imported_at or now_iso(),
            state.last_reference_date,
        )
        with translate_errors(
            "gravar estado de importação de mercado"
        ), self.transaction() as connection:
            self._upsert_state(connection, normalized)

    def write_focus_expectations(
        self: SqliteMarketRepository,
        expectations: Iterable[FocusExpectationRecord],
        *,
        imported_at: str | None = None,
    ) -> int:
        """Upsert Focus expectations without changing import state."""
        rows = [validate_focus(item) for item in expectations]
        stamp = imported_at or now_iso()
        with translate_errors(
            "gravar expectativas Focus"
        ), self.transaction() as connection:
            connection.executemany(
                _UPSERT_FOCUS_SQL,
                [(*row, stamp) for row in rows],
            )
        return len(rows)

    def upsert_focus_expectations(
        self: SqliteMarketRepository,
        expectations: Iterable[FocusExpectationRecord],
        *,
        content_hash: str | None = None,
        imported_at: str | None = None,
        last_reference_date: str | None = None,
    ) -> bool:
        """Atomically upsert Focus rows and incremental import state."""
        rows = [validate_focus(item) for item in expectations]
        source_key = SOURCE_BCB_FOCUS
        digest = content_hash or focus_hash(rows)
        stamp = imported_at or now_iso()
        last = last_reference_date or last_focus_date(rows)
        state = MarketImportState(source_key, digest, stamp, last)
        with translate_errors(
            "importar expectativas Focus"
        ), self.transaction() as connection:
            if self._unchanged(connection, source_key, digest):
                return False
            connection.executemany(
                _UPSERT_FOCUS_SQL,
                [(*row, stamp) for row in rows],
            )
            self._upsert_state(connection, state)
        return True


__all__ = ["SqliteMarketRepository"]
