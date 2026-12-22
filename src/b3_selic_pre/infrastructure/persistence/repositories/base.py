"""Base de adaptadores de repositório sobre a conexão centralizada."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.transaction import transaction


class SqliteRepository:
    """Base adapter that owns only a ``Database`` and work-unit helpers."""

    def __init__(self: SqliteRepository, database: Database) -> None:
        """Store the injected database factory."""
        self.database = database

    @contextmanager
    def connection(self: SqliteRepository) -> Iterator[sqlite3.Connection]:
        """Yield one configured read connection and close it afterwards."""
        with self.database.connection() as connection:
            yield connection

    @contextmanager
    def transaction(self: SqliteRepository) -> Iterator[sqlite3.Connection]:
        """Yield one short write transaction and close it afterwards."""
        with transaction(self.database) as connection:
            yield connection


__all__ = ["SqliteRepository"]
