"""Testes da conexão centralizada e configuração de PRAGMAs."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    default_database_path,
)


def _path(tmp_path: Path) -> Path:
    return tmp_path / "database" / "b3-selic-pre.db"


def test_default_database_path_uses_data_base(tmp_path):
    with mock.patch(
        "b3_selic_pre.infrastructure.persistence.database.data_base",
        return_value=tmp_path,
    ):
        path = default_database_path()
    assert path == tmp_path / "b3-selic-pre" / "database" / "b3-selic-pre.db"


def test_connection_creates_database_automatically(tmp_path):
    database = Database(_path(tmp_path))
    assert not database.path.exists()
    with database.connection() as connection:
        assert connection.in_transaction is False
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert connection.execute("PRAGMA trusted_schema").fetchone()[0] == 0
    assert database.path.exists()


def test_existing_database_is_reopened_without_data_loss(tmp_path):
    database = Database(_path(tmp_path))
    with database.connection() as connection:
        connection.execute("CREATE TABLE sample (value INTEGER)")
        connection.execute("INSERT INTO sample VALUES (42)")
    with database.connection() as connection:
        rows = connection.execute("SELECT value FROM sample").fetchall()
        assert rows == [(42,)]


def test_connection_context_closes_connection(tmp_path):
    database = Database(_path(tmp_path))
    with database.connection() as connection:
        connection.execute("SELECT 1")
    with pytest.raises(Exception):
        connection.execute("SELECT 1")


def test_busy_timeout_is_configurable_internally(tmp_path):
    database = Database(_path(tmp_path), busy_timeout_ms=250)
    with database.connection() as connection:
        assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 250


def test_invalid_busy_timeout_is_rejected(tmp_path):
    for value in (0, -1, True, "5000"):
        with pytest.raises(PersistenceError):
            Database(_path(tmp_path), busy_timeout_ms=value)


def test_memory_database_does_not_create_files():
    database = Database(":memory:")
    with database.connection() as connection:
        assert connection.execute("SELECT 1").fetchone() == (1,)
