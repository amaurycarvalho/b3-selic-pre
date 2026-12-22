"""Diagnóstico headless da configuração efetiva do SQLite."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.security import (
    SQLITE_LIMITS,
    apply_limits,
    apply_security,
    effective_limits,
)

_LIMIT_TARGETS = {name: target for name, _constant, target in SQLITE_LIMITS}


def _option_summary(report: dict[str, object]) -> dict[str, object]:
    options = dict(report["options"])  # type: ignore[arg-type]
    pragmas = report["pragmas"]
    options["foreign_keys"] = {
        "available": True,
        "applied": bool(pragmas["foreign_keys"]),  # type: ignore[index]
    }
    options["trusted_schema_pragma"] = {
        "available": True,
        "applied": bool(pragmas["trusted_schema_off"]),  # type: ignore[index]
    }
    return options


def _extension_summary(report: dict[str, object]) -> dict[str, object]:
    api = report["extensions"]["enable_load_extension"]  # type: ignore[index]
    dbconfig = report["options"]["ENABLE_LOAD_EXTENSION"]  # type: ignore[index]
    disabled = bool(api.get("applied") and dbconfig.get("applied"))
    return {
        "api_available": bool(api.get("available")),
        "api_disabled": bool(api.get("applied")),
        "dbconfig_available": bool(dbconfig.get("available")),
        "dbconfig_disabled": bool(dbconfig.get("applied")),
        "loading_disabled": disabled,
    }


def build_diagnostics() -> dict[str, object]:
    """Return the effective SQLite/Python configuration without side effects."""
    database = Database(Path(":memory:"))
    connection = database.connect()
    try:
        security_report = apply_security(connection)
        limits_report = apply_limits(connection)
        limits = effective_limits(limits_report)
    finally:
        connection.close()
    return {
        "sqlite_version": sqlite3.sqlite_version,
        "python_version": sys.version,
        "options": _option_summary(security_report),
        "limits": limits,
        "limit_targets": dict(_LIMIT_TARGETS),
        "limits_status": limits_report,
        "extensions": _extension_summary(security_report),
    }


__all__ = ["build_diagnostics"]
