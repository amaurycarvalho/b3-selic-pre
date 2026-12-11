"""Mescla, janelas, retenção e normalização da série mensal do M2."""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from dataclasses import replace
from datetime import date

from b3_selic_pre.application.m2.config import RETENCAO_ANOS
from b3_selic_pre.application.m2.parsing import sort_points
from b3_selic_pre.domain.m2 import UNIDADE_M2_INDICE
from b3_selic_pre.domain.market import MarketQuote


def shift_months(value: date, months: int) -> date:
    """Shift a date by whole months, clamping the day."""
    total = value.year * 12 + value.month - 1 + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(value.day, last_day))


def merge_primary_fallback(
    primary: Sequence[MarketQuote],
    fallback: Sequence[MarketQuote],
) -> list[MarketQuote]:
    """Merge both sources by date, letting the primary value win."""
    merged: dict[str, MarketQuote] = {
        point.data: point for point in sort_points(fallback)
    }
    for point in sort_points(primary):
        merged[point.data] = point
    return [merged[key] for key in sorted(merged)]


def merge_points(
    existing: Sequence[MarketQuote],
    incoming: Sequence[MarketQuote],
) -> list[MarketQuote]:
    """Merge by date, letting incoming points replace existing ones."""
    merged: dict[str, MarketQuote] = {
        point.data: point for point in sort_points(existing)
    }
    for point in sort_points(incoming):
        merged[point.data] = point
    return [merged[key] for key in sorted(merged)]


def retained_points(
    points: Sequence[MarketQuote],
    reference: str | None = None,
    years: int = RETENCAO_ANOS,
) -> list[MarketQuote]:
    """Return points inside the retention window ending at the newest date."""
    ordered = sort_points(points)
    if not ordered:
        return []
    reference_date = _reference_date(reference, ordered[-1].data)
    if reference_date is None:
        return ordered
    try:
        cutoff = reference_date.replace(year=reference_date.year - years)
    except ValueError:
        cutoff = reference_date.replace(
            year=reference_date.year - years, day=28
        )
    return [
        point
        for point in ordered
        if date.fromisoformat(point.data) >= cutoff
    ]


def _reference_date(value: str | None, fallback: str) -> date | None:
    for candidate in (value, fallback):
        if candidate is None:
            continue
        try:
            return date.fromisoformat(candidate)
        except (TypeError, ValueError):
            continue
    return None


def window_bounds(
    points: Sequence[MarketQuote],
    months: int,
    reference: str | None = None,
) -> tuple[str, str]:
    """Return the inclusive window ending at the newest available date."""
    ordered = sort_points(points)
    end = reference or (ordered[-1].data if ordered else "")
    if not end:
        return "", ""
    try:
        parsed = date.fromisoformat(end)
    except (TypeError, ValueError):
        return "", end
    return shift_months(parsed, -months).isoformat(), end


def filter_window(
    points: Sequence[MarketQuote], inicio: str, fim: str
) -> list[MarketQuote]:
    """Return points inside an inclusive date window."""
    return [
        point for point in sort_points(points) if inicio <= point.data <= fim
    ]


def incremental_start(
    last_date: str,
    overlap_months: int = 1,
) -> str:
    """Return the start date, receding ``overlap_months`` whole months."""
    try:
        current = date.fromisoformat(last_date)
    except (TypeError, ValueError):
        return last_date
    return shift_months(current, -max(0, overlap_months)).isoformat()


def normalize_base100(
    points: Sequence[MarketQuote],
) -> list[MarketQuote]:
    """Normalize the series to 100 at its first point."""
    ordered = sort_points(points)
    if not ordered or ordered[0].valor == 0:
        return []
    base = ordered[0].valor
    return [
        replace(
            point,
            valor=100 * point.valor / base,
            unidade=UNIDADE_M2_INDICE,
        )
        for point in ordered
    ]


def accumulated_variation(
    points: Sequence[MarketQuote],
    months: int,
    reference: str | None = None,
) -> float | None:
    """Return the percent variation from the window start to the latest."""
    ordered = sort_points(points)
    if not ordered:
        return None
    end = reference or ordered[-1].data
    try:
        start = shift_months(date.fromisoformat(end), -months).isoformat()
    except (TypeError, ValueError):
        return None
    windowed = filter_window(ordered, start, end)
    if len(windowed) < 2 or windowed[0].valor <= 0:
        return None
    return (windowed[-1].valor / windowed[0].valor - 1) * 100


__all__ = [
    "accumulated_variation",
    "filter_window",
    "incremental_start",
    "merge_points",
    "merge_primary_fallback",
    "normalize_base100",
    "retained_points",
    "shift_months",
    "sort_points",
    "window_bounds",
]
