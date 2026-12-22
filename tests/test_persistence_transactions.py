"""Testes de transações explícitas e trabalho externo fora delas."""

from __future__ import annotations

from pathlib import Path

import pytest

from b3_selic_pre.infrastructure.action_lock import ActionLock
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.transaction import (
    transaction,
    transaction_on,
)

_MIGRATIONS = (
    Migration(1, ("CREATE TABLE items (value TEXT NOT NULL)",)),
)


def _database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "database.db")
    apply_migrations(database, _MIGRATIONS)
    return database


def _count(database: Database) -> int:
    with database.connection() as connection:
        return connection.execute("SELECT COUNT(*) FROM items").fetchone()[0]


def test_transaction_commits_on_success(tmp_path):
    database = _database(tmp_path)
    with transaction(database) as connection:
        connection.execute("INSERT INTO items VALUES (?)", ("ok",))
    assert _count(database) == 1


def test_transaction_rolls_back_on_failure(tmp_path):
    database = _database(tmp_path)
    with pytest.raises(RuntimeError, match="falha"):
        with transaction(database) as connection:
            connection.execute("INSERT INTO items VALUES (?)", ("x",))
            raise RuntimeError("falha")
    assert _count(database) == 0


def test_transaction_on_keeps_connection_open_and_ends_transaction(tmp_path):
    database = _database(tmp_path)
    with database.connection() as connection:
        with transaction_on(connection) as active:
            assert active.in_transaction is True
            active.execute("INSERT INTO items VALUES (?)", ("y",))
        assert connection.in_transaction is False
        assert connection.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 1


def test_external_work_occurs_with_no_open_transaction(tmp_path):
    database = _database(tmp_path)
    events: list[str] = []

    def external_download() -> None:
        with database.connection() as probe:
            assert probe.in_transaction is False
        events.append("external")

    with ActionLock(path=tmp_path / "action.lock"):
        events.append("lock")
        with transaction(database) as connection:
            events.append("transaction")
            connection.execute("INSERT INTO items VALUES (?)", ("short",))
        external_download()
        events.append("release-lock")

    assert events == ["lock", "transaction", "external", "release-lock"]
    assert _count(database) == 1


def test_transaction_maps_nested_begin_to_persistence_error(tmp_path):
    database = _database(tmp_path)
    from b3_selic_pre.application.errors import PersistenceError

    with transaction(database) as connection:
        with pytest.raises(PersistenceError):
            with transaction_on(connection):
                pass
