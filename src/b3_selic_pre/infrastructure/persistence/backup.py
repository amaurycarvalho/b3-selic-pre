"""Backup e restauração consistentes pela API de backup do SQLite."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    default_database_path,
    map_sqlite_error,
)
from b3_selic_pre.infrastructure.persistence.integrity import check_integrity


def backups_directory(database_path: str | Path | None = None) -> Path:
    """Return the backups directory next to the database file."""
    path = (
        Path(database_path)
        if database_path is not None
        else default_database_path()
    )
    return path.parent / "backups"


def _backup_name() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    return f"b3-selic-pre-{stamp}.db"


def backup_database(
    database: Database,
    destination: str | Path | None = None,
) -> Path:
    """Create a consistent backup using ``Connection.backup()``."""
    target_path = (
        Path(destination)
        if destination is not None
        else backups_directory(database.path) / _backup_name()
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    source = database.connect()
    target_database = Database(
        target_path, busy_timeout_ms=database.busy_timeout_ms
    )
    try:
        target = target_database.connect()
        try:
            source.backup(target)
        except sqlite3.Error as exc:
            raise map_sqlite_error(exc, "gerar backup") from exc
        finally:
            target.close()
    finally:
        source.close()
    check_integrity(target_database)
    return target_path


def _preserve_current(database: Database) -> Path | None:
    if str(database.path) == ":memory:":
        return None
    try:
        if not database.path.exists() or database.path.stat().st_size == 0:
            return None
    except OSError:
        return None
    safety = database.path.with_name(
        f"{database.path.name}.pre-restore"
    )
    try:
        return backup_database(database, safety)
    except PersistenceError:
        return None


def restore_backup(
    backup_path: str | Path,
    database: Database,
) -> Path:
    """Validate a backup, preserve the current file and restore via backup API."""
    path = Path(backup_path)
    if not path.is_file():
        raise PersistenceError(f"Backup não encontrado: {path}")
    backup_database_obj = Database(
        path, busy_timeout_ms=database.busy_timeout_ms
    )
    check_integrity(backup_database_obj)
    database._ensure_parent()
    _preserve_current(database)
    source = backup_database_obj.connect()
    target = database.connect()
    try:
        try:
            source.backup(target)
        except sqlite3.Error as exc:
            raise map_sqlite_error(exc, "restaurar backup") from exc
    finally:
        source.close()
        target.close()
    check_integrity(database)
    return database.path


__all__ = [
    "backup_database",
    "backups_directory",
    "restore_backup",
]
