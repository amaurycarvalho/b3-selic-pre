"""Indicadores determinísticos de nível e variação do M2."""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from datetime import date

from b3_selic_pre.application.m2.parsing import sort_points
from b3_selic_pre.application.m2.series import shift_months
from b3_selic_pre.domain.m2 import M2Indicators
from b3_selic_pre.domain.market import MarketQuote

MILHARES_POR_TRILHAO = 1_000_000_000


def point_on_or_before(
    points: Sequence[MarketQuote], target: date
) -> MarketQuote | None:
    """Return the newest point at or before ``target``, without interpolation."""
    ordered = sort_points(points)
    dates = [point.data for point in ordered]
    index = bisect.bisect_right(dates, target.isoformat()) - 1
    return ordered[index] if index >= 0 else None


def window_points_months(
    points: Sequence[MarketQuote], reference: date, months: int
) -> list[MarketQuote]:
    """Return points inside the trailing ``months`` window."""
    cutoff = shift_months(reference, -months)
    return [
        point
        for point in sort_points(points)
        if date.fromisoformat(point.data) > cutoff
    ]


def variation(
    points: Sequence[MarketQuote], reference: date, months: int
) -> float | None:
    """Return the percent variation over ``months`` without interpolation."""
    ordered = sort_points(points)
    if not ordered:
        return None
    target = point_on_or_before(ordered, shift_months(reference, -months))
    latest = ordered[-1]
    if target is None or target.valor <= 0:
        return None
    return (latest.valor / target.valor - 1) * 100


def compute_indicators(
    points: Sequence[MarketQuote],
) -> M2Indicators:
    """Compute the level and variations available for the M2 series."""
    ordered = sort_points(points)
    if not ordered:
        return M2Indicators()
    latest = ordered[-1]
    reference = date.fromisoformat(latest.data)
    return M2Indicators(
        nivel_atual=latest.valor / MILHARES_POR_TRILHAO,
        var_1m=variation(ordered, reference, 1),
        var_12m=variation(ordered, reference, 12),
        referencia=latest.data,
    )


__all__ = [
    "MILHARES_POR_TRILHAO",
    "compute_indicators",
    "point_on_or_before",
    "variation",
    "window_points_months",
]
