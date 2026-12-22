"""Consultas por prazo (day_252 e day_360) do repositório de taxas."""

from __future__ import annotations

import sqlite3

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.selic_pre.ports import RateMaturityPoint
from b3_selic_pre.infrastructure.persistence.database import translate_errors


class RateMaturityMixin:
    """Queries filtered by business days or calendar days."""

    def _storage_missing(self: RateMaturityMixin) -> bool:
        raise NotImplementedError

    def _ensure_schema(self: RateMaturityMixin) -> None:
        raise NotImplementedError

    def _query_252_rows(
        self: RateMaturityMixin,
        connection: sqlite3.Connection,
        day_252: int,
        inicio: str | None,
        fim: str | None,
    ) -> list[tuple[object, ...]]:
        if inicio is not None and fim is not None:
            return connection.execute(
                "SELECT reference_date, day_252, day_360, "
                "rate_original, source FROM b3_selic_rates "
                "WHERE day_252 = ? AND reference_date >= ? "
                "AND reference_date <= ? ORDER BY reference_date ASC, "
                "day_252 ASC",
                (day_252, inicio, fim),
            ).fetchall()
        if inicio is not None:
            return connection.execute(
                "SELECT reference_date, day_252, day_360, "
                "rate_original, source FROM b3_selic_rates "
                "WHERE day_252 = ? AND reference_date >= ? "
                "ORDER BY reference_date ASC, day_252 ASC",
                (day_252, inicio),
            ).fetchall()
        if fim is not None:
            return connection.execute(
                "SELECT reference_date, day_252, day_360, "
                "rate_original, source FROM b3_selic_rates "
                "WHERE day_252 = ? AND reference_date <= ? "
                "ORDER BY reference_date ASC, day_252 ASC",
                (day_252, fim),
            ).fetchall()
        return connection.execute(
            "SELECT reference_date, day_252, day_360, "
            "rate_original, source FROM b3_selic_rates "
            "WHERE day_252 = ? ORDER BY reference_date ASC, day_252 ASC",
            (day_252,),
        ).fetchall()

    def _query_360_rows(
        self: RateMaturityMixin,
        connection: sqlite3.Connection,
        day_360: int,
        inicio: str | None,
        fim: str | None,
    ) -> list[tuple[object, ...]]:
        if inicio is not None and fim is not None:
            return connection.execute(
                "SELECT reference_date, day_252, day_360, "
                "rate_original, source FROM b3_selic_rates "
                "WHERE day_360 = ? AND reference_date >= ? "
                "AND reference_date <= ? ORDER BY reference_date ASC, "
                "day_252 ASC",
                (day_360, inicio, fim),
            ).fetchall()
        if inicio is not None:
            return connection.execute(
                "SELECT reference_date, day_252, day_360, "
                "rate_original, source FROM b3_selic_rates "
                "WHERE day_360 = ? AND reference_date >= ? "
                "ORDER BY reference_date ASC, day_252 ASC",
                (day_360, inicio),
            ).fetchall()
        if fim is not None:
            return connection.execute(
                "SELECT reference_date, day_252, day_360, "
                "rate_original, source FROM b3_selic_rates "
                "WHERE day_360 = ? AND reference_date <= ? "
                "ORDER BY reference_date ASC, day_252 ASC",
                (day_360, fim),
            ).fetchall()
        return connection.execute(
            "SELECT reference_date, day_252, day_360, "
            "rate_original, source FROM b3_selic_rates "
            "WHERE day_360 = ? ORDER BY reference_date ASC, day_252 ASC",
            (day_360,),
        ).fetchall()

    def _read_maturity(
        self: RateMaturityMixin,
        column: str,
        day: int,
        inicio: str | None,
        fim: str | None,
    ) -> list[RateMaturityPoint]:
        start, end = self._validate_bounds(inicio, fim)
        if self._storage_missing():
            return []
        self._ensure_schema()
        with translate_errors(
            "consultar taxas por prazo"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            if column == "252":
                rows = self._query_252_rows(connection, day, start, end)
            else:
                rows = self._query_360_rows(connection, day, start, end)
        return [
            RateMaturityPoint(
                reference_date=str(row[0]),
                day_252=int(row[1]),
                day_360=int(row[2]),
                rate=str(row[3]),
                source=str(row[4]),
            )
            for row in rows
        ]

    def read_by_day_252(
        self: RateMaturityMixin,
        day_252: int,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[RateMaturityPoint]:
        """Return points matching ``day_252`` in an optional range."""
        if isinstance(day_252, bool) or not isinstance(day_252, int) or day_252 < 0:
            raise PersistenceValidationError(
                "day_252 deve ser inteiro não negativo."
            )
        return self._read_maturity("252", day_252, inicio, fim)

    def read_by_day_360(
        self: RateMaturityMixin,
        day_360: int,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[RateMaturityPoint]:
        """Return points matching ``day_360`` in an optional range."""
        if isinstance(day_360, bool) or not isinstance(day_360, int) or day_360 < 0:
            raise PersistenceValidationError(
                "day_360 deve ser inteiro não negativo."
            )
        return self._read_maturity("360", day_360, inicio, fim)


__all__ = ["RateMaturityMixin"]
