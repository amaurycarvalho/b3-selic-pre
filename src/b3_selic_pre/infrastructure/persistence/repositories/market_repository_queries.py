"""Consultas e verificações de disponibilidade do repositório de mercado."""

from __future__ import annotations

import sqlite3

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.catalog import (
    SOURCE_BCB_FOCUS,
    CatalogError,
    validate_series_source,
    validate_source,
)
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketImportState,
    MarketObservation,
)
from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.repositories.market_repository_rows import (
    focus_candidate_key,
    focus_from_row,
    observation_from_row,
    require_iso_date,
    series_definition,
    state_from_row,
)


class MarketQueryMixin:
    """Read-only queries and availability checks over market tables."""

    def _stored_state(
        self: MarketQueryMixin,
        connection: sqlite3.Connection,
        source_key: str,
    ) -> MarketImportState | None:
        row = connection.execute(
            "SELECT source_key, content_hash, imported_at, "
            "last_reference_date FROM market_import_state "
            "WHERE source_key = ?",
            (source_key,),
        ).fetchone()
        return state_from_row(tuple(row)) if row is not None else None

    def _source_has_rows(
        self: MarketQueryMixin,
        connection: sqlite3.Connection,
        source_key: str,
    ) -> bool:
        if source_key == SOURCE_BCB_FOCUS:
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM focus_expectations "
                "WHERE source_key = ?)",
                (source_key,),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM market_observations "
                "WHERE source_key = ?)",
                (source_key,),
            ).fetchone()
        return bool(row and row[0])

    def _observation_rows(
        self: MarketQueryMixin,
        connection: sqlite3.Connection,
        series_id: str,
        source_key: str | None,
        inicio: str | None,
        fim: str | None,
        reference_date: str | None,
    ) -> list[tuple[object, ...]]:
        return connection.execute(
            "SELECT series_id, reference_date, source_key, value_scaled, "
            "unit, method, fetched_at FROM market_observations "
            "WHERE series_id = ? "
            "AND (? IS NULL OR source_key = ?) "
            "AND (? IS NULL OR reference_date >= ?) "
            "AND (? IS NULL OR reference_date <= ?) "
            "AND (? IS NULL OR reference_date = ?) "
            "ORDER BY reference_date ASC, source_key ASC",
            (
                series_id,
                source_key,
                source_key,
                inicio,
                inicio,
                fim,
                fim,
                reference_date,
                reference_date,
            ),
        ).fetchall()

    def _validate_read_filters(
        self: MarketQueryMixin,
        series_id: str,
        source_key: str | None,
        inicio: str | None,
        fim: str | None,
        reference_date: str | None,
    ) -> int:
        definition = series_definition(series_id)
        if source_key is not None:
            try:
                validate_series_source(series_id, source_key)
            except CatalogError as exc:
                raise PersistenceValidationError(str(exc)) from exc
        if inicio is not None:
            require_iso_date(inicio, "inicio")
        if fim is not None:
            require_iso_date(fim, "fim")
        if reference_date is not None:
            require_iso_date(reference_date, "reference_date")
        return definition.scale

    def read_observations(
        self: MarketQueryMixin,
        series_id: str,
        *,
        source_key: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
        reference_date: str | None = None,
    ) -> list[MarketObservation]:
        """Read observations filtered by series, source, window or date."""
        scale = self._validate_read_filters(
            series_id, source_key, inicio, fim, reference_date
        )
        with translate_errors(
            "ler observações de mercado"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            rows = self._observation_rows(
                connection,
                series_id,
                source_key,
                inicio,
                fim,
                reference_date,
            )
        return [
            observation_from_row(tuple(row), scale) for row in rows
        ]

    def read_series(
        self: MarketQueryMixin,
        series_id: str,
        *,
        source_key: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
        reference_date: str | None = None,
    ) -> list[MarketObservation]:
        """Alias for :meth:`read_observations`."""
        return self.read_observations(
            series_id,
            source_key=source_key,
            inicio=inicio,
            fim=fim,
            reference_date=reference_date,
        )

    def read_observation(
        self: MarketQueryMixin,
        series_id: str,
        reference_date: str,
        *,
        source_key: str | None = None,
    ) -> MarketObservation | None:
        """Read one observation for a series and date."""
        rows = self.read_observations(
            series_id,
            source_key=source_key,
            reference_date=reference_date,
        )
        return rows[0] if rows else None

    def latest_observation(
        self: MarketQueryMixin,
        series_id: str,
        *,
        source_key: str | None = None,
        fim: str | None = None,
    ) -> MarketObservation | None:
        """Read the newest observation for a series."""
        rows = self.read_observations(
            series_id, source_key=source_key, fim=fim
        )
        return rows[-1] if rows else None

    def read_reserves(
        self: MarketQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[MarketObservation]:
        """Read reserves observations in an optional window."""
        return self.read_observations(
            "reserves_usd", inicio=inicio, fim=fim
        )

    def read_m2(
        self: MarketQueryMixin,
        *,
        source_key: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[MarketObservation]:
        """Read M2 observations preserving both sources."""
        return self.read_observations(
            "m2",
            source_key=source_key,
            inicio=inicio,
            fim=fim,
        )

    def import_state(
        self: MarketQueryMixin, source_key: str
    ) -> MarketImportState | None:
        """Return the stored incremental state for one source."""
        with translate_errors(
            "ler estado de importação de mercado"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            return self._stored_state(connection, source_key)

    def import_states(
        self: MarketQueryMixin,
    ) -> list[MarketImportState]:
        """Return every stored incremental import state."""
        with translate_errors(
            "ler estados de importação de mercado"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            rows = connection.execute(
                "SELECT source_key, content_hash, imported_at, "
                "last_reference_date FROM market_import_state "
                "ORDER BY source_key"
            ).fetchall()
        return [state_from_row(tuple(row)) for row in rows]

    def has_source(
        self: MarketQueryMixin, source_key: str
    ) -> bool:
        """Return whether observations or focus rows exist for a source."""
        try:
            validate_source(source_key)
        except CatalogError:
            return False
        with translate_errors(
            "consultar disponibilidade de fonte de mercado"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            return self._source_has_rows(connection, source_key)

    def _focus_rows(
        self: MarketQueryMixin,
        connection: sqlite3.Connection,
        indicator: str | None,
        reference_year: int | None,
        statistic: str | None,
        source_key: str | None,
    ) -> list[tuple[object, ...]]:
        return connection.execute(
            "SELECT indicator, reference_year, publication_date, "
            "statistic, source_key, value_text, fetched_at "
            "FROM focus_expectations "
            "WHERE (? IS NULL OR indicator = ?) "
            "AND (? IS NULL OR reference_year = ?) "
            "AND (? IS NULL OR statistic = ?) "
            "AND (? IS NULL OR source_key = ?) "
            "ORDER BY indicator ASC, reference_year ASC, "
            "statistic ASC, publication_date ASC, source_key ASC",
            (
                indicator,
                indicator,
                reference_year,
                reference_year,
                statistic,
                statistic,
                source_key,
                source_key,
            ),
        ).fetchall()

    def read_focus_expectations(
        self: MarketQueryMixin,
        *,
        indicator: str | None = None,
        reference_year: int | None = None,
        statistic: str | None = None,
        source_key: str | None = None,
    ) -> list[FocusExpectationRecord]:
        """Read all Focus publications matching the filters."""
        with translate_errors(
            "ler expectativas Focus"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            rows = self._focus_rows(
                connection,
                indicator,
                reference_year,
                statistic,
                source_key,
            )
        return [focus_from_row(tuple(row)) for row in rows]

    def latest_focus_expectations(
        self: MarketQueryMixin, indicator: str = "Câmbio"
    ) -> list[FocusExpectationRecord]:
        """Return the latest publication per reference year/statistic."""
        records = self.read_focus_expectations(indicator=indicator)
        selected: dict[tuple[int, str], FocusExpectationRecord] = {}
        for record in records:
            key = (record.reference_year, record.statistic)
            current = selected.get(key)
            if current is None or (
                focus_candidate_key(record)
                >= focus_candidate_key(current)
            ):
                selected[key] = record
        return sorted(
            selected.values(),
            key=lambda item: (item.reference_year, item.statistic),
        )


__all__ = ["MarketQueryMixin"]
