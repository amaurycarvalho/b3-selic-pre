"""Fábrica de adaptadores e caches de reservas."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from b3_selic_pre.application.reserves.config import ReservesConfig
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.market_bridge import (
    MarketRepositoryBridge,
)
from b3_selic_pre.infrastructure.persistence.market_defaults import (
    isolated_market_lock,
    resolve_test_cache_dir,
    select_market_repository,
)
from b3_selic_pre.infrastructure.persistence.market_importer import (
    MarketImporter,
)
from b3_selic_pre.infrastructure.reserves.adapter import BcbReservesClient


@dataclass
class ReservesServices:
    """Adaptadores e caches usados pela GUI, CLI e MCP."""

    config: ReservesConfig
    source: object
    raw: MarketRawCache
    calendar: object | None = None
    repository: object | None = None
    importer: MarketImporter | None = None
    bridge: MarketRepositoryBridge | None = None


def build_reserves_services(
    cache_dir: str | Path | None = None,
    config: ReservesConfig | None = None,
    *,
    source: object | None = None,
    raw: MarketRawCache | None = None,
    calendar: object | None = None,
    repository: object | None = None,
    database: Database | None = None,
    raw_ttl_days: Mapping[str, int] | None = None,
) -> ReservesServices:
    """Build reserves services, allowing fake adapters for tests."""
    reserves_config = config or ReservesConfig()
    raw_cache = raw or MarketRawCache(cache_dir, calendar=calendar)
    selected_dir = resolve_test_cache_dir(
        cache_dir, raw, None
    )
    repo = select_market_repository(
        repository, database, selected_dir
    )
    importer = MarketImporter(repo, raw=raw_cache)
    bridge = MarketRepositoryBridge(
        repo,
        raw_cache,
        importer=importer,
        lock_path=isolated_market_lock(selected_dir),
        raw_ttl_days=raw_ttl_days,
    )
    return ReservesServices(
        config=reserves_config,
        source=source if source is not None else BcbReservesClient(),
        raw=raw_cache,
        calendar=calendar,
        repository=repo,
        importer=importer,
        bridge=bridge,
    )


__all__ = [
    "ReservesServices",
    "build_reserves_services",
]
