"""Varredura de artefatos legados no relatório de migração."""

from __future__ import annotations

from pathlib import Path

from b3_selic_pre.infrastructure.persistence.migration_report_scan import (
    entry_report,
    is_json_object,
)
from b3_selic_pre.infrastructure.persistence.migration_report_snapshot import (
    DbSnapshot,
)

_ARTIFACT_PREFIXES = (
    "market/derived",
    "market/reservas/precomputed",
    "market/m2/precomputed",
    "tesouro/analytics",
    "market/precomputed",
    "market/raw/ouro_derivado",
)


def _artifact_equivalent(
    relative: str, snapshot: DbSnapshot
) -> tuple[bool, str]:
    if relative.startswith("tesouro/analytics"):
        return bool(snapshot.treasury_meta), (
            "equivalente normalizado verificado no SQLite"
            if snapshot.treasury_meta
            else "equivalente normalizado ausente no SQLite"
        )
    if relative.startswith(
        ("market/raw/ouro_derivado", "market/derived", "market/precomputed")
    ):
        ok = {"usd_brl", "xau_usd"} <= snapshot.market_series_ids
        return ok, (
            "equivalente normalizado verificado no SQLite"
            if ok
            else "séries de mercado ausentes no SQLite"
        )
    if relative.startswith("market/reservas"):
        ok = "reserves_usd" in snapshot.market_series_ids
        return ok, (
            "equivalente normalizado verificado no SQLite"
            if ok
            else "série de reservas ausente no SQLite"
        )
    ok = "m2" in snapshot.market_series_ids
    return ok, (
        "equivalente normalizado verificado no SQLite"
        if ok
        else "série M2 ausente no SQLite"
    )


def _artifact_paths(root: Path) -> list[tuple[Path, str]]:
    if root.is_file() or root.is_symlink():
        return [(root, root.name)]
    return [
        (path, path.name)
        for path in sorted(root.rglob("*"))
        if not path.is_dir() or path.is_symlink()
    ]


def _artifact_entry(
    cache_root: Path,
    path: Path,
    snapshot: DbSnapshot,
) -> dict[str, object]:
    """Classify one legacy artifact path for the audit report."""
    relative = path.relative_to(cache_root).as_posix()
    if path.is_symlink():
        eligible, reason = False, "symlink preservado"
    elif path.suffix == ".json" and not is_json_object(path):
        eligible, reason = False, "arquivo corrompido preservado"
    else:
        eligible, reason = _artifact_equivalent(relative, snapshot)
    return entry_report(
        "derived_artifacts",
        relative,
        "legacy",
        (
            "elegível para housekeeping após prazo de graça"
            if eligible
            else f"preservado: {reason}"
        ),
        present=eligible,
        verified=False,
        legacy=True,
        audit=snapshot.audit.get(("derived_artifacts", relative)),
    )


def scan_artifacts(
    cache_root: Path, snapshot: DbSnapshot
) -> list[dict[str, object]]:
    """Scan allowlisted legacy artifacts without modifying them."""
    entries: list[dict[str, object]] = []
    for prefix in _ARTIFACT_PREFIXES:
        root = cache_root / prefix
        if not root.exists() and not root.is_symlink():
            continue
        for path, _name in _artifact_paths(root):
            entries.append(_artifact_entry(cache_root, path, snapshot))
    return entries


__all__ = ["scan_artifacts"]
