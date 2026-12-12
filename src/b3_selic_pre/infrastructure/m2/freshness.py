"""Leitura de frescor mensal aplicada ao cache do M2."""

from __future__ import annotations

from datetime import datetime

from b3_selic_pre.application.m2.config import TTL_MES_CORRENTE_DIAS
from b3_selic_pre.application.m2.freshness import snapshot_is_fresh
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache


def is_fresh(
    cache: MarketRawCache,
    fonte: str,
    now: datetime,
    ttl_days: int = TTL_MES_CORRENTE_DIAS,
) -> bool:
    """Read the snapshot and apply the monthly freshness rule."""
    payload = cache.read_snapshot(fonte)
    latest = cache.snapshot_last_date(fonte)
    return snapshot_is_fresh(payload, latest, now, ttl_days)


__all__ = ["is_fresh", "snapshot_is_fresh"]
