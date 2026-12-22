"""Migrações versionadas por ``PRAGMA user_version``, append-only."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from b3_selic_pre.application.errors import PersistenceMigrationError
from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    map_sqlite_error,
)
from b3_selic_pre.infrastructure.persistence.transaction import transaction_on


@dataclass(frozen=True)
class Migration:
    """One append-only schema migration with static statements."""

    version: int
    statements: tuple[str, ...] = ()
    description: str = ""
    destructive: bool = False


DEFAULT_MIGRATIONS: tuple[Migration, ...] = ()


def _normalized_statements(migration: Migration) -> tuple[str, ...]:
    raw = migration.statements
    if isinstance(raw, str):
        return (raw,)
    return tuple(raw)


def validate_migrations(migrations: Sequence[Migration]) -> None:
    """Reject non-sequential, duplicated or non-positive versions."""
    expected = 1
    for migration in migrations:
        if not isinstance(migration, Migration):
            raise PersistenceMigrationError(
                "Registro de migração contém entrada inválida."
            )
        if isinstance(migration.version, bool) or not isinstance(
            migration.version, int
        ):
            raise PersistenceMigrationError(
                "Versão de migração deve ser inteira."
            )
        if migration.version != expected:
            raise PersistenceMigrationError(
                "Migrações devem ser sequenciais e append-only: "
                f"esperada {expected}, encontrada {migration.version}."
            )
        expected += 1


def pending_migrations(
    current_version: int,
    migrations: Sequence[Migration],
) -> list[Migration]:
    """Return non-destructive pending migrations in order."""
    pending: list[Migration] = []
    for migration in sorted(migrations, key=lambda item: item.version):
        if migration.version <= current_version:
            continue
        if migration.destructive:
            break
        pending.append(migration)
    return pending


def _read_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row else 0


def _apply_one(
    connection: sqlite3.Connection, migration: Migration
) -> None:
    try:
        for statement in _normalized_statements(migration):
            connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {int(migration.version)}")
    except sqlite3.Error as exc:
        mapped = map_sqlite_error(exc, "aplicar migração")
        raise PersistenceMigrationError(str(mapped)) from exc


def _migrate_connection(
    connection: sqlite3.Connection,
    migrations: Sequence[Migration],
) -> int:
    with transaction_on(connection, immediate=True):
        current = _read_version(connection)
        if current > len(migrations):
            raise PersistenceMigrationError(
                f"Banco na versão {current}, maior que o schema conhecido "
                f"({len(migrations)})."
            )
        for migration in pending_migrations(current, migrations):
            _apply_one(connection, migration)
            current = migration.version
    return current


def apply_migrations(
    target: Database | sqlite3.Connection,
    migrations: Iterable[Migration] = DEFAULT_MIGRATIONS,
) -> int:
    """Apply only pending migrations transactionally and return the version."""
    registry = tuple(migrations)
    validate_migrations(registry)
    if isinstance(target, sqlite3.Connection):
        return _migrate_connection(target, registry)
    connection = target.connect()
    try:
        return _migrate_connection(connection, registry)
    finally:
        connection.close()


__all__ = [
    "DEFAULT_MIGRATIONS",
    "Migration",
    "apply_migrations",
    "pending_migrations",
    "validate_migrations",
]
