"""Relatório headless e somente leitura da migração de caches legados."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migration_report_artifacts import (
    scan_artifacts,
)
from b3_selic_pre.infrastructure.persistence.migration_report_other import (
    scan_calendar,
    scan_tesouro,
)
from b3_selic_pre.infrastructure.persistence.migration_report_scan import (
    scan_market,
    scan_rates,
)
from b3_selic_pre.infrastructure.persistence.migration_report_snapshot import (
    DbSnapshot,
)
from b3_selic_pre.infrastructure.xdg import cache_base


def _default_cache_root() -> Path:
    return cache_base() / "b3-selic-pre"


def _totals(entries: list[dict[str, object]]) -> dict[str, int]:
    keys = (
        "imported",
        "already_present",
        "conflict",
        "failed",
        "pending",
        "legacy",
        "invalid",
    )
    totals = {key: 0 for key in keys}
    totals["files"] = len(entries)
    totals["verified"] = 0
    totals["legacy_files"] = 0
    for item in entries:
        state = str(item["state"])
        if state == "preserved_invalid":
            state = "invalid"
        if state in totals:
            totals[state] += 1
        if item["verified"]:
            totals["verified"] += 1
        if item["legacy"]:
            totals["legacy_files"] += 1
    return totals


def build_migration_report(
    database: Database | None = None,
    *,
    cache_root: str | Path | None = None,
) -> dict[str, object]:
    """Return a read-only audit report without modifying DB or files."""
    selected_database = database or Database()
    root = (
        Path(cache_root)
        if cache_root is not None
        else _default_cache_root()
    )
    snapshot = DbSnapshot(selected_database)
    scanners = {
        "rates": scan_rates,
        "market": scan_market,
        "calendar": scan_calendar,
        "tesouro": scan_tesouro,
        "derived_artifacts": scan_artifacts,
    }
    domains: dict[str, object] = {}
    for name, scanner in scanners.items():
        entries = scanner(root, snapshot)
        domains[name] = {
            "totals": _totals(entries),
            "entries": entries,
        }
    audit_rows = [
        {"domain": domain, "key": key, **values}
        for (domain, key), values in sorted(snapshot.audit.items())
    ]
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "readonly": True,
        "cache_root": str(root),
        "database": str(selected_database.path),
        "domains": domains,
        "audit": audit_rows,
    }


__all__ = ["build_migration_report"]
