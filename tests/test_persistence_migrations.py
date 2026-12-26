"""Testes das migrações versionadas e concorrência de inicialização."""

from __future__ import annotations

import concurrent.futures
from pathlib import Path

import pytest

from b3_selic_pre.application.errors import PersistenceMigrationError
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
    pending_migrations,
    validate_migrations,
)


def _version(database: Database) -> int:
    with database.connection() as connection:
        return connection.execute("PRAGMA user_version").fetchone()[0]


def test_sequential_migrations_and_idempotency(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    migrations = (
        Migration(1, ("CREATE TABLE first (id INTEGER)",)),
        Migration(2, ("CREATE TABLE second (id INTEGER)",)),
    )
    assert apply_migrations(database, migrations) == 2
    assert _version(database) == 2
    assert apply_migrations(database, migrations) == 2
    assert pending_migrations(1, migrations) == [migrations[1]]


def test_only_pending_migrations_are_applied(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    first = Migration(1, ("CREATE TABLE first (id INTEGER)",))
    apply_migrations(database, (first,))
    applied: list[int] = []
    original = Migration

    def tracked(version: int, statements: tuple[str, ...]):
        applied.append(version)
        return original(version, statements)

    second = tracked(2, ("CREATE TABLE second (id INTEGER)",))
    assert apply_migrations(database, (first, second)) == 2
    assert applied == [2]


def test_failed_migration_rolls_back_and_preserves_version(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    apply_migrations(
        database,
        (Migration(1, ("CREATE TABLE stable (id INTEGER)",)),),
    )
    broken = (
        Migration(1, ("CREATE TABLE stable (id INTEGER)",)),
        Migration(
            2,
            (
                "CREATE TABLE partial (id INTEGER)",
                "NOT VALID SQL",
            ),
        ),
    )
    with pytest.raises(PersistenceMigrationError):
        apply_migrations(database, broken)
    assert _version(database) == 1
    with database.connection() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert "partial" not in tables
    assert "stable" in tables


def test_destructive_migration_is_not_applied_automatically(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    migrations = (
        Migration(1, ("CREATE TABLE keep_me (id INTEGER)",)),
        Migration(2, ("DROP TABLE keep_me",), destructive=True),
    )
    assert apply_migrations(database, migrations) == 1
    assert _version(database) == 1
    with database.connection() as connection:
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name='keep_me'"
        ).fetchone() is not None


def test_migration_registry_must_be_sequential():
    with pytest.raises(PersistenceMigrationError):
        validate_migrations((Migration(2, ()),))
    with pytest.raises(PersistenceMigrationError):
        validate_migrations((Migration(1, ()), Migration(3, ())))


def test_unknown_newer_database_version_is_rejected(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    apply_migrations(
        database,
        (
            Migration(1, ()),
            Migration(2, ()),
        ),
    )
    with pytest.raises(PersistenceMigrationError):
        apply_migrations(database, (Migration(1, ()),))


def test_default_migrations_create_holiday_schema(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    assert database.initialize() == 5
    with database.connection() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            )
        }
        connection.execute(
            "INSERT INTO holiday_years "
            "(year, source, source_url, fetched_at, ttl_seconds, published) "
            "VALUES (2026, 'ANBIMA', 'url', '2026-01-01T00:00:00+00:00', "
            "86400, 1)"
        )
        connection.execute(
            "INSERT INTO holidays (date, year, name, category) "
            "VALUES ('2026-12-24', 2026, 'Vespera de Natal', 'B3')"
        )
        row = connection.execute(
            "SELECT date, year, name, category FROM holidays"
        ).fetchone()
    assert {
        "holiday_years",
        "holidays",
        "raw_cache_state",
        "cache_migration_audit",
        "derived_payload_cache",
    } <= tables
    assert "idx_holidays_year" in indexes
    assert tuple(row) == (
        "2026-12-24",
        2026,
        "Vespera de Natal",
        "B3",
    )


def test_holiday_category_constraint_rejects_unknown(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    database.initialize()
    with pytest.raises(Exception):
        with database.connection() as connection:
            connection.execute(
                "INSERT INTO holiday_years "
                "(year, source, published) VALUES (2026, 'ANBIMA', 1)"
            )
            connection.execute(
                "INSERT INTO holidays (date, year, name, category) "
                "VALUES ('2026-01-01', 2026, 'X', 'OUTRO')"
            )


def test_concurrent_initializers_are_idempotent(tmp_path):
    path = tmp_path / "db.sqlite"
    migrations = (
        Migration(1, ("CREATE TABLE IF NOT EXISTS events (id INTEGER)",)),
        Migration(
            2,
            (
                "CREATE TABLE IF NOT EXISTS extra (id INTEGER)",
                "INSERT INTO events VALUES (1)",
            ),
        ),
    )

    def initialize() -> int:
        return apply_migrations(Database(path), migrations)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: initialize(), range(2)))
    assert results == [2, 2]
    database = Database(path)
    assert _version(database) == 2
    with database.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1


def test_migration_5_preserves_rows_and_allows_legacy_source(tmp_path):
    from b3_selic_pre.infrastructure.persistence.migrations import (
        DEFAULT_MIGRATIONS,
    )

    database = Database(tmp_path / "db.sqlite")
    apply_migrations(database, DEFAULT_MIGRATIONS[:4])
    with database.connection() as connection:
        connection.execute(
            "INSERT INTO b3_selic_rates ("
            "reference_date, day_252, day_360, rate_scaled, rate_original, "
            "source, fetched_at, ttl_minutes"
            ") VALUES ('2026-10-30', 1, 3, 1365, '13,65', 'GetList', "
            "'2026-10-30T12:00:00+00:00', 360)"
        )

    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 5
    with database.connection() as connection:
        rows = connection.execute(
            "SELECT reference_date, day_252, day_360, rate_scaled, "
            "rate_original, source, fetched_at, ttl_minutes "
            "FROM b3_selic_rates"
        ).fetchall()
        connection.execute(
            "INSERT INTO b3_selic_rates ("
            "reference_date, day_252, day_360, rate_scaled, rate_original, "
            "source, fetched_at, ttl_minutes"
            ") VALUES ('2026-10-29', 1, 3, 1365, '13,65', 'LegacyCache', "
            "'2026-10-29T12:00:00+00:00', NULL)"
        )
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert rows == [
        (
            "2026-10-30",
            1,
            3,
            1365,
            "13,65",
            "GetList",
            "2026-10-30T12:00:00+00:00",
            360,
        )
    ]
    assert {"cache_migration_audit", "derived_payload_cache"} <= tables


def test_migration_5_rollback_preserves_previous_version_and_rows(tmp_path):
    from b3_selic_pre.infrastructure.persistence.migrations import (
        DEFAULT_MIGRATIONS,
    )

    database = Database(tmp_path / "db.sqlite")
    apply_migrations(database, DEFAULT_MIGRATIONS[:4])
    with database.connection() as connection:
        connection.execute(
            "INSERT INTO b3_selic_rates ("
            "reference_date, day_252, day_360, rate_scaled, rate_original, "
            "source, fetched_at, ttl_minutes"
            ") VALUES ('2026-10-30', 1, 3, 1365, '13,65', 'GetList', "
            "'2026-10-30T12:00:00+00:00', NULL)"
        )
    broken = (
        *DEFAULT_MIGRATIONS[:4],
        Migration(5, ("CREATE TABLE partial (id INTEGER)", "BAD SQL")),
    )
    with pytest.raises(PersistenceMigrationError):
        apply_migrations(database, broken)
    assert _version(database) == 4
    with database.connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM b3_selic_rates"
        ).fetchone()
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE name = 'partial'"
        ).fetchone()
    assert row[0] == 1
    assert table is None
