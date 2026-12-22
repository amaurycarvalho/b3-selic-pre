"""Repositório SQLite do histórico de taxas SELIC Pré."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.selic_pre.ports import RateCurveSnapshot
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.rate_codec import now_iso
from b3_selic_pre.infrastructure.persistence.rate_validation import (
    ValidatedRateCurve,
    validate_curve,
)
from b3_selic_pre.infrastructure.persistence.repositories.base import (
    SqliteRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.rates_repository_maturity import (
    RateMaturityMixin,
)
from b3_selic_pre.infrastructure.persistence.repositories.rates_repository_reads import (
    RateReadMixin,
)


class SqliteRateRepository(
    RateReadMixin, RateMaturityMixin, SqliteRepository
):
    """SQLite adapter with static SQL and exact hybrid rate literals."""

    def __init__(self: SqliteRateRepository, database: object) -> None:
        """Store the database and reset lazy initialization state."""
        super().__init__(database)  # type: ignore[arg-type]
        self._schema_ready = False

    def _storage_missing(self: SqliteRateRepository) -> bool:
        path = getattr(self.database, "path", None)
        if path is None:
            return False
        text = str(path)
        if text == ":memory:":
            return False
        return not path.exists()

    def _ensure_schema(self: SqliteRateRepository) -> None:
        if self._schema_ready:
            return
        self.database.initialize()
        self._schema_ready = True

    def _validated_curve(
        self: SqliteRateRepository,
        reference_date: str | RateCurveSnapshot,
        records: Iterable[RateRecord] | None,
        source: str | None,
        fetched_at: str | None,
        ttl_minutes: int | None,
    ) -> ValidatedRateCurve:
        if isinstance(reference_date, RateCurveSnapshot):
            snapshot = reference_date
            return validate_curve(
                snapshot.reference_date,
                snapshot.records,
                source=snapshot.source,
                fetched_at=snapshot.fetched_at or now_iso(),
                ttl_minutes=snapshot.ttl_minutes,
            )
        if records is None:
            raise PersistenceValidationError("Curva de taxas ausente.")
        return validate_curve(
            reference_date,
            records,
            source=source,
            fetched_at=fetched_at or now_iso(),
            ttl_minutes=ttl_minutes,
        )

    def _existing_rows_match(
        self: SqliteRateRepository,
        connection: sqlite3.Connection,
        curve: ValidatedRateCurve,
    ) -> bool:
        rows = self._query_curve_rows(connection, curve.reference_date)
        expected = [
            (
                row.day_252,
                row.day_360,
                row.rate_scaled,
                row.rate_original,
                row.source,
                row.fetched_at,
                row.ttl_minutes,
            )
            for row in curve.rows
        ]
        current = [
            (
                int(row[1]),
                int(row[2]),
                int(row[3]),
                str(row[4]),
                str(row[5]),
                str(row[6]),
                int(row[7]) if row[7] is not None else None,
            )
            for row in rows
        ]
        return current == expected

    def _insert_curve(
        self: SqliteRateRepository,
        connection: sqlite3.Connection,
        curve: ValidatedRateCurve,
    ) -> None:
        connection.execute(
            "DELETE FROM b3_selic_rates WHERE reference_date = ?",
            (curve.reference_date,),
        )
        connection.executemany(
            "INSERT INTO b3_selic_rates ("
            "reference_date, day_252, day_360, rate_scaled, rate_original, "
            "source, fetched_at, ttl_minutes"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    row.reference_date,
                    row.day_252,
                    row.day_360,
                    row.rate_scaled,
                    row.rate_original,
                    row.source,
                    row.fetched_at,
                    row.ttl_minutes,
                )
                for row in curve.rows
            ],
        )

    def replace_curve(
        self: SqliteRateRepository,
        reference_date: str | RateCurveSnapshot,
        records: Iterable[RateRecord] | None = None,
        source: str | None = None,
        fetched_at: str | None = None,
        ttl_minutes: int | None = None,
    ) -> RateCurveSnapshot:
        """Validate then atomically replace the full curve for one date."""
        curve = self._validated_curve(
            reference_date, records, source, fetched_at, ttl_minutes
        )
        self._ensure_schema()
        with translate_errors(
            "gravar curva de taxas SELIC Pré"
        ), self.transaction() as connection:
            if not self._existing_rows_match(connection, curve):
                self._insert_curve(connection, curve)
        return RateCurveSnapshot(
            reference_date=curve.reference_date,
            records=[
                RateRecord(
                    day252=row.day_252,
                    day360=row.day_360,
                    rate=row.rate_original,
                )
                for row in curve.rows
            ],
            source=curve.source,
            fetched_at=curve.fetched_at,
            ttl_minutes=curve.ttl_minutes,
        )


__all__ = ["SqliteRateRepository"]
