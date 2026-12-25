"""Testes de integridade, backup e restauração do banco local."""

from __future__ import annotations

from pathlib import Path

import pytest

from b3_selic_pre.application.errors import (
    PersistenceCorruptionError,
    PersistenceError,
)
from b3_selic_pre.infrastructure.persistence.backup import (
    backup_database,
    backups_directory,
    restore_backup,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.integrity import check_integrity
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.transaction import transaction

_MIGRATIONS = (
    Migration(1, ("CREATE TABLE values_table (value INTEGER NOT NULL)",)),
)


def _database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "b3-selic-pre.db")
    apply_migrations(database, _MIGRATIONS)
    return database


def _values(database: Database) -> list[int]:
    with database.connection() as connection:
        rows = connection.execute(
            "SELECT value FROM values_table ORDER BY value"
        ).fetchall()
    return [row[0] for row in rows]


def test_integrity_check_accepts_valid_database(tmp_path):
    assert check_integrity(_database(tmp_path)) == "ok"


def test_corrupted_database_is_detected_and_not_deleted(tmp_path):
    database = Database(tmp_path / "corrupt.db")
    database.path.parent.mkdir(parents=True, exist_ok=True)
    database.path.write_bytes(b"not a sqlite database at all" * 10)
    original = database.path.read_bytes()
    with pytest.raises(PersistenceCorruptionError):
        check_integrity(database)
    assert database.path.exists()
    assert database.path.read_bytes() == original


def test_backup_with_wal_active_and_restore(tmp_path):
    database = _database(tmp_path)
    with transaction(database) as connection:
        connection.execute("INSERT INTO values_table VALUES (1)")
        connection.execute("INSERT INTO values_table VALUES (2)")
    backup_path = backup_database(database)
    assert backup_path.parent == backups_directory(database.path)
    backup_db = Database(backup_path)
    assert _values(backup_db) == [1, 2]

    with transaction(database) as connection:
        connection.execute("DELETE FROM values_table")
        connection.execute("INSERT INTO values_table VALUES (99)")
    assert _values(database) == [99]

    restored = restore_backup(backup_path, database)
    assert restored == database.path
    assert _values(database) == [1, 2]
    assert check_integrity(database) == "ok"
    assert database.path.with_name(
        f"{database.path.name}.pre-restore"
    ).exists()


def test_restore_rejects_corrupted_backup_without_touching_database(
    tmp_path,
):
    database = _database(tmp_path)
    with transaction(database) as connection:
        connection.execute("INSERT INTO values_table VALUES (7)")
    bad_backup = tmp_path / "bad-backup.db"
    bad_backup.write_bytes(b"garbage" * 20)
    with pytest.raises(PersistenceCorruptionError):
        restore_backup(bad_backup, database)
    assert _values(database) == [7]


def test_restore_rejects_missing_backup(tmp_path):
    database = _database(tmp_path)
    with pytest.raises(PersistenceError):
        restore_backup(tmp_path / "missing.db", database)


def test_backup_uses_configured_auxiliary_connection(tmp_path):
    database = _database(tmp_path)
    from unittest import mock

    from b3_selic_pre.infrastructure.persistence import database as db_module

    original = db_module.configure_connection
    calls = []

    def spy(connection, timeout=5000):
        calls.append(timeout)
        return original(connection, timeout)

    with mock.patch.object(db_module, "configure_connection", side_effect=spy):
        used = backup_database(database, tmp_path / "manual.db")
    assert used.exists()
    assert len(calls) >= 2


def _full_database(tmp_path):
    from tests.persistence_all_domains import seed_all_domains

    database = Database(tmp_path / "b3-selic-pre.db")
    seed_all_domains(database)
    return database


def test_backup_with_wal_and_restore_preserves_all_domains(tmp_path):
    from tests.persistence_all_domains import assert_all_domains

    database = _full_database(tmp_path)
    reader = database.connect()
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM treasury_sales").fetchone()
        backup_path = backup_database(database)
    finally:
        reader.execute("ROLLBACK")
        reader.close()
    with database.connection() as connection:
        connection.execute("DELETE FROM treasury_sales")
        connection.execute("DELETE FROM market_observations")
        connection.execute("DELETE FROM focus_expectations")
        connection.execute("DELETE FROM b3_selic_rates")
        connection.execute("DELETE FROM holidays")
    assert database.path.exists()

    restored = restore_backup(backup_path, database)

    assert restored == database.path
    assert check_integrity(database) == "ok"
    with database.connection() as connection:
        assert connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0] == 5
    assert_all_domains(database)


def test_corruption_on_full_database_is_detected_and_file_preserved(tmp_path):
    database = _full_database(tmp_path)
    backup_database(database)
    original = database.path.read_bytes()
    database.path.write_bytes(b"corrupted-data" * 100)
    corrupted = database.path.read_bytes()
    with pytest.raises(PersistenceCorruptionError):
        check_integrity(database)
    assert database.path.read_bytes() == corrupted
    assert original != corrupted


def test_rollback_preserves_all_domain_data(tmp_path):
    from tests.persistence_all_domains import assert_all_domains

    database = _full_database(tmp_path)
    with pytest.raises(RuntimeError):
        with transaction(database) as connection:
            connection.execute("DELETE FROM treasury_sales")
            connection.execute("DELETE FROM holidays")
            raise RuntimeError("falha de escrita")
    assert_all_domains(database)
