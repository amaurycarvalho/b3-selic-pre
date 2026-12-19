"""Composição headless das curvas de evolução para a GUI."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from b3_selic_pre.application.evolution_sampling import (
    filter_cached_dates,
    normalize_window,
    select_evolution_entries,
)
from b3_selic_pre.domain.models import RateRecord

_ReadRates = Callable[[list[str]], dict[str, list[RateRecord]]]
_ResolveDate = Callable[[str], str]


def build_evolution_display_data(
    base_date: str,
    window: str,
    sampling: str,
    historical_data: dict[str, list[RateRecord]] | None,
    cached_dates: Iterable[str],
    read_cached_rates: _ReadRates,
    resolve_business_day: _ResolveDate | None = None,
) -> dict[str, list[RateRecord]]:
    """Monta o subconjunto exibido nos gráficos sem alterar a carga."""
    normalized_window = normalize_window(window)
    selected_dates = filter_cached_dates(
        base_date, normalized_window, cached_dates
    )
    cache_rates = read_cached_rates(selected_dates) if selected_dates else {}
    merged: dict[str, list[RateRecord]] = {
        date_str: records
        for date_str, records in cache_rates.items()
        if records
    }
    for date_str, records in (historical_data or {}).items():
        if records:
            merged[date_str] = records
    return select_evolution_entries(
        base_date,
        normalized_window,
        sampling,
        merged,
        resolve_business_day=resolve_business_day,
    )
