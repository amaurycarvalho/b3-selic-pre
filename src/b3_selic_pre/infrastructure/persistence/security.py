"""Configuração defensiva e limites de execução das conexões SQLite."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping

from b3_selic_pre.application.errors import PersistenceValidationError

DEFAULT_BUSY_TIMEOUT_MS = 5000

DBCONFIG_OPTIONS: tuple[tuple[str, str, bool], ...] = (
    ("DEFENSIVE", "SQLITE_DBCONFIG_DEFENSIVE", True),
    ("TRUSTED_SCHEMA", "SQLITE_DBCONFIG_TRUSTED_SCHEMA", False),
    (
        "ENABLE_LOAD_EXTENSION",
        "SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION",
        False,
    ),
)

SQLITE_LIMITS: tuple[tuple[str, str, int], ...] = (
    ("SQL_LENGTH", "SQLITE_LIMIT_SQL_LENGTH", 1_000_000),
    ("LENGTH", "SQLITE_LIMIT_LENGTH", 10_000_000),
    ("COLUMN", "SQLITE_LIMIT_COLUMN", 200),
    ("EXPR_DEPTH", "SQLITE_LIMIT_EXPR_DEPTH", 100),
    ("COMPOUND_SELECT", "SQLITE_LIMIT_COMPOUND_SELECT", 50),
    ("ATTACHED", "SQLITE_LIMIT_ATTACHED", 0),
    ("TRIGGER_DEPTH", "SQLITE_LIMIT_TRIGGER_DEPTH", 50),
)


def _option_unavailable(reason: str) -> dict[str, object]:
    return {
        "available": False,
        "applied": False,
        "reason": reason,
    }


def _apply_option(
    connection: sqlite3.Connection,
    constant_name: str,
    value: bool,
) -> dict[str, object]:
    """Apply one DBCONFIG option with per-option probing."""
    if not hasattr(connection, "setconfig"):
        return _option_unavailable("Connection.setconfig indisponível.")
    constant = getattr(sqlite3, constant_name, None)
    if constant is None:
        return _option_unavailable(f"{constant_name} indisponível.")
    try:
        connection.setconfig(constant, 1 if value else 0)
    except (AttributeError, TypeError, ValueError, sqlite3.Error) as exc:
        return {
            "available": True,
            "applied": False,
            "error": str(exc),
        }
    return {"available": True, "applied": True}


def _disable_extension_api(
    connection: sqlite3.Connection,
) -> dict[str, object]:
    if not hasattr(connection, "enable_load_extension"):
        return _option_unavailable("enable_load_extension indisponível.")
    try:
        connection.enable_load_extension(False)
    except (AttributeError, sqlite3.Error) as exc:
        return {
            "available": True,
            "applied": False,
            "error": str(exc),
        }
    return {"available": True, "applied": True}


def apply_security(connection: sqlite3.Connection) -> dict[str, object]:
    """Disable extension loading and apply supported defensive options."""
    options: dict[str, object] = {
        name: _apply_option(connection, constant, value)
        for name, constant, value in DBCONFIG_OPTIONS
    }
    extensions = {
        "enable_load_extension": _disable_extension_api(connection),
    }
    foreign = connection.execute("PRAGMA foreign_keys").fetchone()
    trusted = connection.execute("PRAGMA trusted_schema").fetchone()
    applied = {
        "foreign_keys": bool(foreign and foreign[0] == 1),
        "trusted_schema_off": bool(trusted and trusted[0] == 0),
    }
    return {
        "options": options,
        "extensions": extensions,
        "pragmas": applied,
    }


def apply_limits(
    connection: sqlite3.Connection,
    targets: Mapping[str, int] | None = None,
) -> dict[str, dict[str, object]]:
    """Apply execution limits and return configured and effective values."""
    selected = dict(targets) if targets is not None else None
    report: dict[str, dict[str, object]] = {}
    for name, constant_name, default_target in SQLITE_LIMITS:
        target = (
            selected.get(name, default_target)
            if selected is not None
            else default_target
        )
        report[name] = _apply_limit(
            connection, constant_name, target
        )
    return report


def _apply_limit(
    connection: sqlite3.Connection,
    constant_name: str,
    target: int,
) -> dict[str, object]:
    constant = getattr(sqlite3, constant_name, None)
    if constant is None or not hasattr(connection, "setlimit"):
        return {
            "available": False,
            "configured": int(target),
            "effective": None,
        }
    try:
        connection.setlimit(constant, int(target))
        effective = connection.getlimit(constant)
    except (AttributeError, TypeError, ValueError, sqlite3.Error) as exc:
        return {
            "available": False,
            "configured": int(target),
            "effective": None,
            "error": str(exc),
        }
    return {
        "available": True,
        "configured": int(target),
        "effective": int(effective),
    }


def effective_limits(
    report: Mapping[str, Mapping[str, object]],
) -> dict[str, int | None]:
    """Extract effective limit values from a limits report."""
    return {
        name: value.get("effective")  # type: ignore[return-value]
        for name, value in report.items()
    }


def validate_identifier(
    name: str,
    allowed: Iterable[str],
) -> str:
    """Return ``name`` only when it belongs to the explicit allowlist."""
    if not isinstance(name, str) or name not in set(allowed):
        raise PersistenceValidationError(
            f"Identificador não permitido: {name!r}."
        )
    return name


__all__ = [
    "DBCONFIG_OPTIONS",
    "DEFAULT_BUSY_TIMEOUT_MS",
    "SQLITE_LIMITS",
    "apply_limits",
    "apply_security",
    "effective_limits",
    "validate_identifier",
]
