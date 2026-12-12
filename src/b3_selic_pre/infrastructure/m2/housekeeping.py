"""Housekeeping do snapshot mensal do M2 com retenção própria."""

from __future__ import annotations

from b3_selic_pre.application.m2.config import RETENCAO_ANOS
from b3_selic_pre.application.m2.series import retained_points
from b3_selic_pre.domain.m2 import ATIVO_M2, METODO_M2, UNIDADE_M2
from b3_selic_pre.infrastructure.m2.factory import (
    M2_FALLBACK_SOURCE,
    M2_PRIMARY_SOURCE,
)
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache

M2_SOURCES = (M2_PRIMARY_SOURCE, M2_FALLBACK_SOURCE)


def _prune(
    cache: MarketRawCache,
    source: str,
    reference: str,
    years: int,
) -> list[str]:
    payload = cache.read_snapshot(source)
    points = cache.read_snapshot_points(source, ativo=ATIVO_M2)
    if payload is None or not points:
        return []
    kept = retained_points(points, reference, years)
    kept_dates = {point.data for point in kept}
    removed = [
        point.data for point in points if point.data not in kept_dates
    ]
    if removed:
        cache.write_snapshot(
            source,
            kept,
            unidade=str(payload.get("unit") or UNIDADE_M2),
            metodo=str(payload.get("method") or METODO_M2),
            source=str(payload.get("source") or source),
        )
    return removed


def run_housekeeping(
    cache: MarketRawCache,
    reference: str,
    years: int = RETENCAO_ANOS,
) -> dict[str, list[str]]:
    """Prune both M2 snapshots outside the retention window."""
    return {
        source: _prune(cache, source, reference, years)
        for source in M2_SOURCES
    }


__all__ = ["M2_SOURCES", "run_housekeeping"]
