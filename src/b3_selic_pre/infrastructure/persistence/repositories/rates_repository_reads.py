"""Consultas de curvas, datas e metadados do repositório de taxas."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from b3_selic_pre.application.selic_pre.ports import (
    RateCurveSnapshot,
    RateHistoryEntry,
)
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.rate_codec import (
    decode_rate_literal,
    require_iso_date,
)


class RateReadMixin:
    """Read-only queries over the ``b3_selic_rates`` table."""

    def _storage_missing(self: RateReadMixin) -> bool:
        raise NotImplementedError

    def _ensure_schema(self: RateReadMixin) -> None:
        raise NotImplementedError

    def _snapshot_from_rows(
        self: RateReadMixin,
        reference_date: str,
        rows: list[tuple[object, ...]],
    ) -> RateCurveSnapshot | None:
        if not rows:
            return None
        records: list[RateRecord] = []
        for row in rows:
            original = decode_rate_literal(int(row[3]), str(row[4]))
            records.append(
                RateRecord(
                    day252=int(row[1]),
                    day360=int(row[2]),
                    rate=original,
                )
            )
        first = rows[0]
        ttl_raw = first[7]
        return RateCurveSnapshot(
            reference_date=reference_date,
            records=records,
            source=str(first[5]),
            fetched_at=str(first[6]),
            ttl_minutes=int(ttl_raw) if ttl_raw is not None else None,
        )

    def _query_curve_rows(
        self: RateReadMixin,
        connection: sqlite3.Connection,
        reference_date: str,
    ) -> list[tuple[object, ...]]:
        return connection.execute(
            "SELECT reference_date, day_252, day_360, rate_scaled, "
            "rate_original, source, fetched_at, ttl_minutes "
            "FROM b3_selic_rates WHERE reference_date = ? "
            "ORDER BY day_252 ASC, day_360 ASC",
            (reference_date,),
        ).fetchall()

    def read_curve(
        self: RateReadMixin, reference_date: str
    ) -> RateCurveSnapshot | None:
        """Read one curve ordered by ``day_252``."""
        normalized = require_iso_date(reference_date, "reference_date")
        if self._storage_missing():
            return None
        self._ensure_schema()
        with translate_errors(
            "ler curva de taxas SELIC Pré"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            rows = self._query_curve_rows(connection, normalized)
        return self._snapshot_from_rows(normalized, rows)

    def read_curves(
        self: RateReadMixin, dates: Iterable[str]
    ) -> dict[str, RateCurveSnapshot]:
        """Read persisted curves for ``dates``, omitting missing ones."""
        normalized_dates = [
            require_iso_date(item, "reference_date") for item in dates
        ]
        if self._storage_missing():
            return {}
        self._ensure_schema()
        result: dict[str, RateCurveSnapshot] = {}
        with translate_errors(
            "ler curvas de taxas SELIC Pré"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            for reference_date in sorted(set(normalized_dates)):
                rows = self._query_curve_rows(connection, reference_date)
                snapshot = self._snapshot_from_rows(reference_date, rows)
                if snapshot is not None:
                    result[reference_date] = snapshot
        return result

    def _validate_bounds(
        self: RateReadMixin,
        inicio: str | None,
        fim: str | None,
    ) -> tuple[str | None, str | None]:
        start = (
            require_iso_date(inicio, "inicio") if inicio is not None else None
        )
        end = require_iso_date(fim, "fim") if fim is not None else None
        return start, end

    def _date_rows(
        self: RateReadMixin,
        connection: sqlite3.Connection,
        inicio: str | None,
        fim: str | None,
    ) -> list[tuple[object, ...]]:
        if inicio is not None and fim is not None:
            return connection.execute(
                "SELECT DISTINCT reference_date FROM b3_selic_rates "
                "WHERE reference_date >= ? AND reference_date <= ? "
                "ORDER BY reference_date ASC",
                (inicio, fim),
            ).fetchall()
        if inicio is not None:
            return connection.execute(
                "SELECT DISTINCT reference_date FROM b3_selic_rates "
                "WHERE reference_date >= ? ORDER BY reference_date ASC",
                (inicio,),
            ).fetchall()
        if fim is not None:
            return connection.execute(
                "SELECT DISTINCT reference_date FROM b3_selic_rates "
                "WHERE reference_date <= ? ORDER BY reference_date ASC",
                (fim,),
            ).fetchall()
        return connection.execute(
            "SELECT DISTINCT reference_date FROM b3_selic_rates "
            "ORDER BY reference_date ASC"
        ).fetchall()

    def read_dates(
        self: RateReadMixin,
        inicio: str | None = None,
        fim: str | None = None,
    ) -> list[str]:
        """Return sorted dates optionally within an inclusive range."""
        start, end = self._validate_bounds(inicio, fim)
        if self._storage_missing():
            return []
        self._ensure_schema()
        with translate_errors(
            "listar datas de taxas SELIC Pré"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            rows = self._date_rows(connection, start, end)
        return [str(row[0]) for row in rows]

    def read_entries(self: RateReadMixin) -> list[RateHistoryEntry]:
        """Return count and provenance metadata per persisted date."""
        if self._storage_missing():
            return []
        self._ensure_schema()
        with translate_errors(
            "listar metadados de taxas SELIC Pré"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            rows = connection.execute(
                "SELECT reference_date, COUNT(*), MIN(fetched_at), "
                "MIN(source) FROM b3_selic_rates "
                "GROUP BY reference_date ORDER BY reference_date ASC"
            ).fetchall()
        return [
            RateHistoryEntry(
                date=str(row[0]),
                count=int(row[1]),
                cached_at=str(row[2]),
                source=str(row[3]),
            )
            for row in rows
        ]

    def latest_date(self: RateReadMixin) -> str | None:
        """Return the newest persisted date or ``None``."""
        if self._storage_missing():
            return None
        self._ensure_schema()
        with translate_errors(
            "consultar última data de taxas SELIC Pré"
        ), self.connection() as connection:  # type: ignore[attr-defined]
            row = connection.execute(
                "SELECT MAX(reference_date) FROM b3_selic_rates"
            ).fetchone()
        if row is None or row[0] is None:
            return None
        return str(row[0])


__all__ = ["RateReadMixin"]
