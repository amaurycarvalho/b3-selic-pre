"""Testes de configuração defensiva, limites e SQL seguro."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest import mock

import pytest

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.infrastructure.persistence import backup as backup_module
from b3_selic_pre.infrastructure.persistence import security
from b3_selic_pre.infrastructure.persistence.backup import backup_database
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.security import (
    SQLITE_LIMITS,
    apply_security,
    validate_identifier,
)


def _connection(tmp_path: Path) -> Database:
    return Database(tmp_path / "database.db")


def test_security_is_applied_to_regular_connection(tmp_path):
    database = _connection(tmp_path)
    with database.connection() as connection:
        report = apply_security(connection)
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA trusted_schema").fetchone()[0] == 0
    assert report["pragmas"] == {
        "foreign_keys": True,
        "trusted_schema_off": True,
    }
    for name in ("DEFENSIVE", "TRUSTED_SCHEMA", "ENABLE_LOAD_EXTENSION"):
        assert report["options"][name]["available"] is True
        assert report["options"][name]["applied"] is True
    assert report["extensions"]["enable_load_extension"]["applied"] is True


def test_extension_loading_is_disabled(tmp_path):
    database = _connection(tmp_path)
    with database.connection() as connection:
        with pytest.raises(sqlite3.Error):
            connection.execute("SELECT load_extension('not-a-real-library')")


def test_auxiliary_and_backup_connections_receive_configuration(tmp_path):
    database = _connection(tmp_path)
    from b3_selic_pre.infrastructure.persistence import database as db_module

    with mock.patch.object(
        db_module,
        "apply_security",
        wraps=db_module.apply_security,
    ) as spy:
        with database.connection():
            pass
        backup_database(database, tmp_path / "backup.db")
    assert spy.call_count >= 3
    assert backup_module.backups_directory(database.path) == (
        database.path.parent / "backups"
    )


def test_unavailable_option_is_recorded_without_blocking(tmp_path):
    original = security._apply_option

    def fake(connection, constant_name, value):
        if constant_name == "SQLITE_DBCONFIG_DEFENSIVE":
            return {
                "available": False,
                "applied": False,
                "reason": "indisponível",
            }
        return original(connection, constant_name, value)

    database = _connection(tmp_path)
    with mock.patch.object(security, "_apply_option", side_effect=fake):
        connection = database.connect()
        try:
            report = security.apply_security(connection)
        finally:
            connection.close()
    assert report["options"]["DEFENSIVE"] == {
        "available": False,
        "applied": False,
        "reason": "indisponível",
    }
    assert report["options"]["TRUSTED_SCHEMA"]["applied"] is True


def test_limits_are_applied_and_reported(tmp_path):
    database = _connection(tmp_path)
    with database.connection() as connection:
        report = security.apply_limits(connection)
        for name, constant_name, target in SQLITE_LIMITS:
            assert report[name]["effective"] == target
            assert report[name]["configured"] == target
            constant = getattr(sqlite3, constant_name)
            assert connection.getlimit(constant) == target
        with pytest.raises(sqlite3.Error):
            connection.execute("ATTACH DATABASE ':memory:' AS other")


def test_unavailable_limit_does_not_block(tmp_path):
    database = _connection(tmp_path)
    with mock.patch.object(
        security,
        "_apply_limit",
        return_value={
            "available": False,
            "configured": 100,
            "effective": None,
        },
    ):
        with database.connection() as connection:
            report = security.apply_limits(connection)
    assert report["SQL_LENGTH"]["available"] is False


def test_migrations_work_under_applied_limits(tmp_path):
    database = _connection(tmp_path)
    apply_migrations(
        database,
        (
            Migration(
                1,
                (
                    "CREATE TABLE entries (id INTEGER PRIMARY KEY, value TEXT)",
                    "INSERT INTO entries (value) VALUES ('ok')",
                ),
            ),
        ),
    )
    with database.connection() as connection:
        assert connection.execute(
            "SELECT value FROM entries"
        ).fetchone() == ("ok",)


def test_identifier_allowlist_rejects_unexpected_names():
    assert validate_identifier("value", {"value", "kind"}) == "value"
    with pytest.raises(PersistenceValidationError):
        validate_identifier("value; DROP TABLE entries", {"value", "kind"})
    with pytest.raises(PersistenceValidationError):
        validate_identifier(None, {"value"})  # type: ignore[arg-type]


def test_external_value_is_bound_parameter_and_does_not_alter_sql(tmp_path):
    database = _connection(tmp_path)
    apply_migrations(
        database,
        (Migration(1, ("CREATE TABLE entries (value TEXT NOT NULL)",)),),
    )
    malicious = "x'); DROP TABLE entries; --"
    with database.connection() as connection:
        connection.execute(
            "INSERT INTO entries (value) VALUES (?)", (malicious,)
        )
        row = connection.execute(
            "SELECT value FROM entries WHERE value = ?", (malicious,)
        ).fetchone()
        count = connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    assert row == (malicious,)
    assert count == 1
