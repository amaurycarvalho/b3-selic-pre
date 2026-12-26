"""Ponto único de criação e configuração de conexões SQLite."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from b3_selic_pre.application.errors import (
    PersistenceBusyError,
    PersistenceCorruptionError,
    PersistenceError,
)
from b3_selic_pre.infrastructure.persistence.security import (
    DEFAULT_BUSY_TIMEOUT_MS,
    apply_limits,
    apply_security,
)
from b3_selic_pre.infrastructure.xdg import data_base

DATABASE_FILENAME = "b3-selic-pre.db"
_CORRUPTION_TOKENS = ("not a database", "malformed", "corrupt")


def default_database_path() -> Path:
    """Return the production database path derived from ``data_base()``."""
    return (
        data_base() / "b3-selic-pre" / "database" / DATABASE_FILENAME
    )


def map_sqlite_error(
    exc: sqlite3.Error, action: str
) -> PersistenceError:
    """Translate an SQLite error into an explicit persistence error."""
    message = str(exc) or type(exc).__name__
    lowered = message.casefold()
    if isinstance(exc, sqlite3.OperationalError) and (
        "locked" in lowered or "busy" in lowered
    ):
        return PersistenceBusyError(
            f"Banco local ocupado durante {action}: {message}"
        )
    if any(token in lowered for token in _CORRUPTION_TOKENS):
        return PersistenceCorruptionError(
            f"Banco local corrompido ou incompatível durante {action}: "
            f"{message}"
        )
    return PersistenceError(
        f"Falha de persistência durante {action}: {message}"
    )


@contextmanager
def translate_errors(action: str) -> Iterator[None]:
    """Map ``sqlite3.Error`` failures into :class:`PersistenceError`."""
    try:
        yield
    except sqlite3.Error as exc:
        raise map_sqlite_error(exc, action) from exc


def _journal_mode(connection: sqlite3.Connection) -> str:
    row = connection.execute("PRAGMA journal_mode").fetchone()
    return str(row[0]).casefold() if row else ""


def _enable_wal(
    connection: sqlite3.Connection, busy_timeout_ms: int
) -> None:
    if _journal_mode(connection) in ("wal", "memory"):
        return
    deadline = time.monotonic() + busy_timeout_ms / 1000
    while True:
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            return
        except sqlite3.OperationalError as exc:
            message = str(exc).casefold()
            if (
                ("locked" not in message and "busy" not in message)
                or time.monotonic() >= deadline
            ):
                raise
            time.sleep(0.01)


def _configure_pragmas(
    connection: sqlite3.Connection, busy_timeout_ms: int
) -> None:
    if busy_timeout_ms == DEFAULT_BUSY_TIMEOUT_MS:
        connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA trusted_schema = OFF")
    _enable_wal(connection, busy_timeout_ms)


def configure_connection(
    connection: sqlite3.Connection,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
) -> None:
    """Apply the mandatory PRAGMAs, defensive options and limits."""
    with translate_errors("configurar conexão"):
        _configure_pragmas(connection, busy_timeout_ms)
        apply_security(connection)
        apply_limits(connection)


class Database:
    """Factory of uniformly configured, single-work-unit connections."""

    def __init__(
        self: Database,
        path: str | Path | None = None,
        *,
        busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    ) -> None:
        """Store the database path and internal busy timeout."""
        if isinstance(busy_timeout_ms, bool) or not isinstance(
            busy_timeout_ms, int
        ):
            raise PersistenceError("busy_timeout_ms deve ser inteiro.")
        if busy_timeout_ms <= 0:
            raise PersistenceError("busy_timeout_ms deve ser maior que zero.")
        self.path = Path(path) if path is not None else default_database_path()
        self.busy_timeout_ms = busy_timeout_ms

    def _ensure_parent(self: Database) -> None:
        if str(self.path) == ":memory:":
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise PersistenceError(
                f"Não foi possível preparar o diretório do banco: {exc}"
            ) from exc

    def connect(self: Database) -> sqlite3.Connection:
        """Open and configure a new connection."""
        self._ensure_parent()
        try:
            connection = sqlite3.connect(
                str(self.path),
                timeout=self.busy_timeout_ms / 1000,
                isolation_level=None,
                detect_types=0,
            )
        except sqlite3.Error as exc:
            raise map_sqlite_error(exc, "abrir banco") from exc
        try:
            configure_connection(connection, self.busy_timeout_ms)
        except BaseException:
            connection.close()
            raise
        return connection

    @contextmanager
    def connection(self: Database) -> Iterator[sqlite3.Connection]:
        """Yield one configured connection and close it afterwards."""
        connection = self.connect()
        try:
            yield connection
        finally:
            connection.close()

    def readonly_connect(self: Database) -> sqlite3.Connection:
        """Open a read-only connection without creating or migrating files."""
        if str(self.path) == ":memory:":
            return self.connect()
        uri = f"{self.path.resolve().as_uri()}?mode=ro&immutable=1"
        try:
            connection = sqlite3.connect(
                uri,
                uri=True,
                timeout=self.busy_timeout_ms / 1000,
                isolation_level=None,
                detect_types=0,
            )
        except sqlite3.Error as exc:
            raise map_sqlite_error(exc, "abrir banco somente leitura") from exc
        try:
            connection.execute("PRAGMA busy_timeout = 5000")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA trusted_schema = OFF")
            apply_security(connection)
            apply_limits(connection)
        except BaseException:
            connection.close()
            raise
        return connection

    @contextmanager
    def readonly_connection(self: Database) -> Iterator[sqlite3.Connection]:
        """Yield one read-only connection and close it afterwards."""
        connection = self.readonly_connect()
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self: Database, migrations: object = None) -> int:
        """Apply pending migrations lazily and return the schema version."""
        from b3_selic_pre.infrastructure.persistence.migrations import (
            DEFAULT_MIGRATIONS,
            apply_migrations,
        )

        selected = DEFAULT_MIGRATIONS if migrations is None else migrations
        return apply_migrations(self, selected)


__all__ = [
    "DATABASE_FILENAME",
    "Database",
    "configure_connection",
    "default_database_path",
    "map_sqlite_error",
    "translate_errors",
]
