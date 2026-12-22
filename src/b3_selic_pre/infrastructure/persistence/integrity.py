"""Verificação explícita de integridade do banco local."""

from __future__ import annotations

import sqlite3

from b3_selic_pre.application.errors import PersistenceCorruptionError
from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    map_sqlite_error,
)


def integrity_messages(database: Database) -> list[str]:
    """Run ``PRAGMA integrity_check`` and return all result messages."""
    connection = database.connect()
    try:
        rows = connection.execute("PRAGMA integrity_check").fetchall()
    except sqlite3.Error as exc:
        raise map_sqlite_error(exc, "verificar integridade") from exc
    finally:
        connection.close()
    return [str(row[0]) for row in rows]


def check_integrity(database: Database) -> str:
    """Return ``ok`` or raise an explicit corruption error without deleting."""
    messages = integrity_messages(database)
    if messages == ["ok"]:
        return "ok"
    detail = "; ".join(messages) or "resultado vazio"
    raise PersistenceCorruptionError(
        f"Banco local corrompido ou incompatível ({database.path}): {detail}"
    )


__all__ = ["check_integrity", "integrity_messages"]
