"""Fábrica de adaptadores e caches do agregado monetário M2."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from b3_selic_pre.application.m2.config import M2Config
from b3_selic_pre.domain.m2 import FONTE_M2_FALLBACK, FONTE_M2_PRIMARIA
from b3_selic_pre.infrastructure.m2.adapter import (
    CODIGO_M2_FALLBACK,
    CODIGO_M2_PRIMARIA,
    BcbM2Client,
)
from b3_selic_pre.infrastructure.market.precompute_cache import (
    MarketPrecomputeCache,
)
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

M2_NAMESPACE = "m2"
M2_PRIMARY_SOURCE = "bcb_sgs_27810"
M2_FALLBACK_SOURCE = "bcb_sgs_27842"


@dataclass
class M2Services:
    """Adaptadores e caches usados pela GUI, CLI e MCP."""

    config: M2Config
    primary: object
    fallback: object
    raw: MarketRawCache
    precompute: MarketPrecomputeCache
    calendar: object | None = None
    repository: object | None = None
    importer: MarketImporter | None = None
    bridge: MarketRepositoryBridge | None = None


def build_m2_services(
    cache_dir: str | Path | None = None,
    config: M2Config | None = None,
    *,
    primary: object | None = None,
    fallback: object | None = None,
    raw: MarketRawCache | None = None,
    precompute: MarketPrecomputeCache | None = None,
    calendar: object | None = None,
    repository: object | None = None,
    database: Database | None = None,
) -> M2Services:
    """Build M2 services, allowing fake adapters for tests."""
    m2_config = config or M2Config()
    raw_cache = raw or MarketRawCache(cache_dir, calendar=calendar)
    precompute_cache = precompute or MarketPrecomputeCache(
        cache_dir, namespace=M2_NAMESPACE
    )
    selected_dir = resolve_test_cache_dir(
        cache_dir, raw, precompute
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
    )
    return M2Services(
        config=m2_config,
        primary=(
            primary
            if primary is not None
            else BcbM2Client(
                codigo=CODIGO_M2_PRIMARIA,
                fonte=FONTE_M2_PRIMARIA,
            )
        ),
        fallback=(
            fallback
            if fallback is not None
            else BcbM2Client(
                codigo=CODIGO_M2_FALLBACK,
                fonte=FONTE_M2_FALLBACK,
            )
        ),
        raw=raw_cache,
        precompute=precompute_cache,
        calendar=calendar,
        repository=repo,
        importer=importer,
        bridge=bridge,
    )


__all__ = [
    "M2_FALLBACK_SOURCE",
    "M2_NAMESPACE",
    "M2_PRIMARY_SOURCE",
    "M2Services",
    "build_m2_services",
]
