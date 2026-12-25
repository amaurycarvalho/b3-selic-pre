"""Allowlist e leitura somente leitura dos artefatos legados."""

from __future__ import annotations

import json
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.xdg import cache_base

DOMAIN_LEGACY_ARTIFACTS = "legacy_artifacts"
DEFAULT_TTL_DAYS = 30

_ALLOWLIST: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("market/derived", ("*/series.json",)),
    ("market/reservas/precomputed", ("*/artifact.json",)),
    ("market/m2/precomputed", ("*/artifact.json",)),
    ("tesouro/analytics", ("manifest.json", "series/*.json")),
    ("market/precomputed", ("*/artifact.json",)),
    ("market/raw/ouro_derivado", ("*.json",)),
)


def default_cache_root() -> Path:
    """Return the default cache root directory."""
    return cache_base() / "b3-selic-pre"


def is_allowed(relative: str) -> bool:
    """Return whether a cache-relative path belongs to the allowlist."""
    for prefix, patterns in _ALLOWLIST:
        if not relative.startswith(prefix + "/") and relative != prefix:
            continue
        tail = relative[len(prefix):].lstrip("/")
        return any(Path(tail).match(pattern) for pattern in patterns)
    return False


def valid_json_object(path: Path) -> bool:
    """Return whether ``path`` contains a JSON object."""
    try:
        return isinstance(
            json.loads(path.read_text(encoding="utf-8")), dict
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False


class ArtifactFacts:
    """Read-only facts about normalized SQLite equivalents."""

    def __init__(self: ArtifactFacts, database: Database) -> None:
        """Load normalized availability facts without writing to SQLite."""
        self.database = database
        self.series: set[str] = set()
        self.sources: set[str] = set()
        self.treasury = False
        self._load()

    def _load(self: ArtifactFacts) -> None:
        path = self.database.path
        if str(path) != ":memory:" and not path.exists():
            return
        try:
            with self.database.readonly_connection() as connection:
                self._read_tables(connection)
        except Exception:
            return

    def _read_tables(self: ArtifactFacts, connection: object) -> None:
        tables = {
            str(row[0])
            for row in connection.execute(  # type: ignore[attr-defined]
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        if "market_observations" in tables:
            rows = connection.execute(  # type: ignore[attr-defined]
                "SELECT DISTINCT series_id, source_key "
                "FROM market_observations"
            ).fetchall()
            self.series = {str(row[0]) for row in rows}
            self.sources = {str(row[1]) for row in rows}
        if "source_metadata" in tables:
            row = connection.execute(  # type: ignore[attr-defined]
                "SELECT EXISTS(SELECT 1 FROM source_metadata)"
            ).fetchone()
            self.treasury = bool(row and row[0])

    def equivalent(self: ArtifactFacts, relative: str) -> tuple[bool, str]:
        """Return whether normalized data equivalent to the artifact exists."""
        if relative.startswith("tesouro/analytics"):
            return self.treasury, "equivalente do Tesouro ausente"
        if relative.startswith(
            ("market/raw/ouro_derivado", "market/derived", "market/precomputed")
        ):
            ok = (
                {"usd_brl", "xau_usd"} <= self.series
                or {"bcb_sgs_1", "yahoo_gc_f"} <= self.sources
            )
            return ok, "séries de mercado ausentes"
        if relative.startswith("market/reservas"):
            return "reserves_usd" in self.series, "série de reservas ausente"
        return "m2" in self.series, "série M2 ausente"


def _root_paths(root: Path, prefix: str) -> list[tuple[Path, str]]:
    if root.is_symlink():
        return [(root, prefix)]
    if not root.exists():
        return []
    if root.is_file():
        return [(root, root.relative_to(root.parent).as_posix())]
    return [
        (path, path.name)
        for path in sorted(root.rglob("*"))
        if not path.is_dir() or path.is_symlink()
    ]


def scan_paths(cache_root: Path) -> list[tuple[Path, str, bool]]:
    """Return allowlisted artifact paths and an allowlist flag."""
    found: list[tuple[Path, str, bool]] = []
    for prefix, _patterns in _ALLOWLIST:
        root = cache_root / prefix
        for path, _name in _root_paths(root, prefix):
            relative = (
                prefix
                if path == root
                else path.relative_to(cache_root).as_posix()
            )
            found.append((path, relative, is_allowed(relative)))
    return found


def prune_empty_parents(path: Path, cache_root: Path) -> None:
    """Remove empty artifact directories up to the cache root."""
    parent = path.parent
    while parent != cache_root and cache_root in parent.parents:
        try:
            parent.rmdir()
        except OSError:
            return
        parent = parent.parent


__all__ = [
    "DEFAULT_TTL_DAYS",
    "DOMAIN_LEGACY_ARTIFACTS",
    "ArtifactFacts",
    "default_cache_root",
    "is_allowed",
    "prune_empty_parents",
    "scan_paths",
    "valid_json_object",
]
