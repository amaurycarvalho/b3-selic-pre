"""Escolha de banco e repositório padrão para as fábricas de mercado."""

from __future__ import annotations

from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteMarketRepository,
)


def default_market_database(cache_dir: Path | None) -> Database:
    """Return the production database or an isolated test override."""
    if cache_dir is None:
        return Database()
    parent = cache_dir.parent
    return Database(parent / f".{cache_dir.name}-b3-selic-pre.db")


def isolated_market_lock(cache_dir: Path | None) -> Path | None:
    """Return an isolated test lock path outside the cache directory."""
    if cache_dir is None:
        return None
    return cache_dir.parent / f".{cache_dir.name}-market.lock"


def resolve_test_cache_dir(
    cache_dir: str | Path | None,
    raw: object | None,
    precompute: object | None,
) -> Path | None:
    """Return the cache override directory used to isolate test services."""
    if cache_dir is not None:
        return Path(cache_dir)
    if raw is not None:
        return Path(raw.cache_dir)
    if precompute is not None:
        return Path(precompute.cache_dir)
    return None


def select_market_repository(
    repository: object | None,
    database: Database | None,
    cache_dir: Path | None,
) -> object:
    """Return injected repository or a lazy default SQLite repository."""
    if repository is not None:
        return repository
    return SqliteMarketRepository(
        database or default_market_database(cache_dir)
    )


__all__ = [
    "default_market_database",
    "isolated_market_lock",
    "resolve_test_cache_dir",
    "select_market_repository",
]
