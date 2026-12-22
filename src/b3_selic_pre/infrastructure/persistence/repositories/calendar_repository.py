"""Repositório SQLite dos feriados por ano com lock e migração legada."""

from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.application.calendar.config import CalendarConfig
from b3_selic_pre.application.calendar.ports import YearHolidays
from b3_selic_pre.domain.calendar import Holiday
from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.repositories.base import (
    SqliteRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.calendar_repository_legacy import (
    RAW_CACHE_DOMAIN,
    HolidayLegacyMixin,
)
from b3_selic_pre.infrastructure.xdg import cache_base

logger = logging.getLogger(__name__)


def calendar_legacy_dir() -> Path:
    """Return the default legacy holidays JSON directory."""
    return cache_base() / "b3-selic-pre" / "calendar" / "holidays"


def default_calendar_repository_lock_path() -> Path:
    """Return the default lock path for the holiday repository."""
    return (
        cache_base()
        / "b3-selic-pre"
        / "calendar"
        / "locks"
        / "calendar.lock"
    )


def _parse_datetime(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


class SqliteHolidayRepository(HolidayLegacyMixin, SqliteRepository):
    """SQLite implementation of ``HolidayRepository`` with legacy import."""

    def __init__(
        self: SqliteHolidayRepository,
        database: object,
        config: CalendarConfig | None = None,
        *,
        legacy_dir: str | Path | None = None,
        lock_path: str | Path | None = None,
    ) -> None:
        """Store database, config, legacy directory and lock path."""
        super().__init__(database)  # type: ignore[arg-type]
        self.config = config or CalendarConfig()
        self.legacy_dir = (
            Path(legacy_dir) if legacy_dir else calendar_legacy_dir()
        )
        self.lock_path = (
            Path(lock_path)
            if lock_path
            else default_calendar_repository_lock_path()
        )
        self._schema_ready = False

    def _storage_missing(self: SqliteHolidayRepository) -> bool:
        path = getattr(self.database, "path", None)
        if path is None:
            return False
        text = str(path)
        if text == ":memory:":
            return False
        return not path.exists()

    def _ensure_schema(self: SqliteHolidayRepository) -> None:
        if self._schema_ready:
            return
        self.database.initialize()
        self._schema_ready = True

    @staticmethod
    def _has_table(
        connection: sqlite3.Connection, name: str
    ) -> bool:
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (name,),
        ).fetchone()
        return row is not None

    def _read_data(
        self: SqliteHolidayRepository, year: int
    ) -> YearHolidays | None:
        if self._storage_missing():
            return None
        with translate_errors(
            "ler feriados"
        ), self.connection() as connection:
            if not self._has_table(connection, "holiday_years"):
                return None
            row = connection.execute(
                "SELECT source, source_url, fetched_at, ttl_seconds, "
                "published FROM holiday_years WHERE year = ?",
                (year,),
            ).fetchone()
            if row is None:
                return None
            rows = connection.execute(
                "SELECT date, name, category FROM holidays "
                "WHERE year = ? ORDER BY date ASC",
                (year,),
            ).fetchall()
        holidays = tuple(
            Holiday(
                date=datetime.fromisoformat(str(item[0])).date(),
                name=str(item[1]),
                category=str(item[2]),
            )
            for item in rows
        )
        ttl = row[3]
        return YearHolidays(
            year=year,
            holidays=holidays,
            source=str(row[0]),
            source_url=str(row[1] or ""),
            fetched_at=str(row[2] or ""),
            ttl_seconds=int(ttl) if ttl is not None else None,
            published=bool(row[4]),
        )

    def read(
        self: SqliteHolidayRepository, year: int
    ) -> YearHolidays | None:
        """Read one year without modifying the database or files."""
        return self._read_data(year)

    def years(self: SqliteHolidayRepository) -> list[int]:
        """Return published years that have at least one holiday row."""
        if self._storage_missing():
            return []
        with translate_errors(
            "listar anos de feriados"
        ), self.connection() as connection:
            if not self._has_table(connection, "holiday_years"):
                return []
            rows = connection.execute(
                "SELECT DISTINCT y.year FROM holiday_years y "
                "JOIN holidays h ON h.year = y.year "
                "WHERE y.published = 1 ORDER BY y.year ASC"
            ).fetchall()
        return [int(row[0]) for row in rows]

    def _ttl_for(
        self: SqliteHolidayRepository,
        year: int,
        published: bool,
        now: datetime,
    ) -> int:
        if not published:
            return self.config.ttl_negativo_segundos
        if year > now.year:
            return self.config.ttl_futuro_segundos
        return self.config.ttl_corrente_segundos

    def is_fresh(
        self: SqliteHolidayRepository,
        year: int,
        now: datetime | None = None,
    ) -> bool:
        """Return whether the persisted year is inside its recency TTL."""
        data = self._read_data(year)
        if data is None:
            return False
        current = now or datetime.now(UTC)
        if data.published and year < current.year:
            return True
        fetched = _parse_datetime(data.fetched_at)
        if fetched is None:
            return False
        ttl = (
            data.ttl_seconds
            if data.ttl_seconds is not None
            else self._ttl_for(year, data.published, current)
        )
        return (current - fetched).total_seconds() < ttl

    def _write_locked(
        self: SqliteHolidayRepository, data: YearHolidays
    ) -> None:
        self._ensure_schema()
        now = datetime.now(UTC)
        ttl = (
            data.ttl_seconds
            if data.ttl_seconds is not None
            else self._ttl_for(data.year, data.published, now)
        )
        with translate_errors(
            "gravar feriados"
        ), self.transaction() as connection:
            connection.execute(
                "INSERT INTO holiday_years ("
                "year, source, source_url, fetched_at, ttl_seconds, published"
                ") VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(year) DO UPDATE SET "
                "source = excluded.source, "
                "source_url = excluded.source_url, "
                "fetched_at = excluded.fetched_at, "
                "ttl_seconds = excluded.ttl_seconds, "
                "published = excluded.published",
                (
                    data.year,
                    data.source,
                    data.source_url,
                    data.fetched_at,
                    ttl,
                    1 if data.published else 0,
                ),
            )
            connection.execute(
                "DELETE FROM holidays WHERE year = ?", (data.year,)
            )
            connection.executemany(
                "INSERT INTO holidays (date, year, name, category) "
                "VALUES (?, ?, ?, ?)",
                [
                    (
                        holiday.date.isoformat(),
                        data.year,
                        holiday.name,
                        holiday.category,
                    )
                    for holiday in data.holidays
                ],
            )

    def write(
        self: SqliteHolidayRepository, data: YearHolidays
    ) -> None:
        """Write one year atomically under the dedicated calendar lock."""
        with action_lock(path=self.lock_path):
            self._write_locked(data)

    def housekeeping(
        self: SqliteHolidayRepository, reference_year: int
    ) -> None:
        """Remove years outside the retention window under the lock."""
        with action_lock(path=self.lock_path):
            self._housekeeping_locked(reference_year)

    def _housekeeping_locked(
        self: SqliteHolidayRepository, reference_year: int
    ) -> None:
        if self._storage_missing():
            return
        self._ensure_schema()
        self._cleanup_legacy_locked()
        with translate_errors(
            "aplicar retenção de feriados"
        ), self.connection() as connection:
            years = [
                int(row[0])
                for row in connection.execute(
                    "SELECT year FROM holiday_years"
                ).fetchall()
            ]
        for year in years:
            if (
                year == reference_year
                or reference_year - self.config.retencao_anos
                <= year
                <= reference_year + 1
            ):
                continue
            try:
                with translate_errors(
                    "remover ano de feriados"
                ), self.transaction() as connection:
                    connection.execute(
                        "DELETE FROM holiday_years WHERE year = ?",
                        (year,),
                    )
            except Exception:
                logger.warning("Falha ao remover ano de feriados %s.", year)


__all__ = [
    "RAW_CACHE_DOMAIN",
    "SqliteHolidayRepository",
    "calendar_legacy_dir",
    "default_calendar_repository_lock_path",
]
