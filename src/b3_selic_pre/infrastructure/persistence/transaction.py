"""Transações explícitas e curtas sobre conexões configuradas."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    map_sqlite_error,
)


def _safe_rollback(connection: sqlite3.Connection) -> None:
    try:
        connection.execute("ROLLBACK")
    except sqlite3.Error:
        return


def _begin(connection: sqlite3.Connection, immediate: bool) -> None:
    try:
        if immediate:
            connection.execute("BEGIN IMMEDIATE")
        else:
            connection.execute("BEGIN")
    except sqlite3.Error as exc:
        raise map_sqlite_error(exc, "iniciar transação") from exc


@contextmanager
def transaction_on(
    connection: sqlite3.Connection,
    *,
    immediate: bool = True,
) -> Iterator[sqlite3.Connection]:
    """Run an explicit transaction on an open connection."""
    _begin(connection, immediate)
    try:
        yield connection
    except BaseException:
        _safe_rollback(connection)
        raise
    try:
        connection.execute("COMMIT")
    except sqlite3.Error as exc:
        _safe_rollback(connection)
        raise map_sqlite_error(exc, "confirmar transação") from exc


@contextmanager
def transaction(
    database: Database,
    *,
    immediate: bool = True,
) -> Iterator[sqlite3.Connection]:
    """Open a work-unit connection, run one transaction and close it."""
    connection = database.connect()
    try:
        with transaction_on(connection, immediate=immediate) as active:
            yield active
    finally:
        connection.close()


__all__ = ["transaction", "transaction_on"]
