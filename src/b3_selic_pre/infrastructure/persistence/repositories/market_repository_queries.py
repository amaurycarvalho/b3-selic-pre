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

_MAX_TEXT = "\U0010ffff"
_MIN_YEAR = -9223372036854775807
_MAX_YEAR = 9223372036854775807


def _text_bounds(value: str | None) -> tuple[str, str]:
    if value is None:
        return "", _MAX_TEXT
    return value, value


def _year_bounds(value: int | None) -> tuple[int, int]:
    if value is None:
        return _MIN_YEAR, _MAX_YEAR
    return value, value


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

    @staticmethod
    def _date_bounds(
        inicio: str | None,
        fim: str | None,
        reference_date: str | None,
    ) -> tuple[str, str] | None:
        start = inicio if inicio is not None else ""
        end = fim if fim is not None else "9999-12-31"
        if reference_date is not None:
            if reference_date < start or reference_date > end:
                return None
            return reference_date, reference_date
        return start, end

    def _observation_rows(
        self: MarketQueryMixin,
        connection: sqlite3.Connection,
        series_id: str,
        source_key: str | None,
        inicio: str | None,
        fim: str | None,
        reference_date: str | None,
    ) -> list[tuple[object, ...]]:
        bounds = self._date_bounds(inicio, fim, reference_date)
        if bounds is None:
            return []
        start, end = bounds
        source_start, source_end = _text_bounds(source_key)
        return connection.execute(
            "SELECT series_id, reference_date, source_key, value_scaled, "
            "unit, method, fetched_at FROM market_observations "
            "WHERE series_id = ? "
            "AND reference_date >= ? AND reference_date <= ? "
            "AND source_key >= ? AND source_key <= ? "
            "ORDER BY reference_date ASC, source_key ASC",
            (
                series_id,
                start,
                end,
                source_start,
                source_end,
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
        """Read the newest observation with ``LIMIT 1`` in the database."""
        scale = self._validate_read_filters(
            series_id, source_key, None, fim, None
        )
        end = fim if fim is not None else "9999-12-31"
        source_start, source_end = _text_bounds(source_key)
        with translate_errors(
            "ler última observação de mercado"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            row = connection.execute(
                "SELECT series_id, reference_date, source_key, "
                "value_scaled, unit, method, fetched_at "
                "FROM market_observations "
                "WHERE series_id = ? "
                "AND reference_date >= ? AND reference_date <= ? "
                "AND source_key >= ? AND source_key <= ? "
                "ORDER BY reference_date DESC, source_key DESC LIMIT 1",
                (series_id, "", end, source_start, source_end),
            ).fetchone()
        return observation_from_row(tuple(row), scale) if row else None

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
        indicator_start, indicator_end = _text_bounds(indicator)
        year_start, year_end = _year_bounds(reference_year)
        statistic_start, statistic_end = _text_bounds(statistic)
        source_start, source_end = _text_bounds(source_key)
        return connection.execute(
            "SELECT indicator, reference_year, publication_date, "
            "statistic, source_key, value_text, fetched_at "
            "FROM focus_expectations "
            "WHERE indicator >= ? AND indicator <= ? "
            "AND reference_year >= ? AND reference_year <= ? "
            "AND statistic >= ? AND statistic <= ? "
            "AND source_key >= ? AND source_key <= ? "
            "ORDER BY indicator ASC, reference_year ASC, "
            "statistic ASC, publication_date ASC, source_key ASC",
            (
                indicator_start,
                indicator_end,
                year_start,
                year_end,
                statistic_start,
                statistic_end,
                source_start,
                source_end,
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
