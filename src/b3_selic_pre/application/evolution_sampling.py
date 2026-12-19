"""Seleção headless de curvas de evolução a partir do cache local."""

from __future__ import annotations

from collections.abc import Callable

from b3_selic_pre.application.evolution_median import median_entries
from b3_selic_pre.application.evolution_targets import (
    DEFAULT_SAMPLING,
    SAMPLING_OPTIONS,
    normalize_sampling,
    random_dates,
    resolve_dates,
    target_dates,
)
from b3_selic_pre.application.evolution_window import (
    DEFAULT_WINDOW,
    WINDOW_OPTIONS,
    filter_cached_dates,
    normalize_window,
)
from b3_selic_pre.application.use_cases import nearest_business_day
from b3_selic_pre.domain.models import RateRecord

_ResolveDate = Callable[[str], str]

__all__ = [
    "DEFAULT_SAMPLING",
    "DEFAULT_WINDOW",
    "SAMPLING_OPTIONS",
    "WINDOW_OPTIONS",
    "filter_cached_dates",
    "normalize_sampling",
    "normalize_window",
    "select_evolution_entries",
]


def _selected_dates(
    base_date: str,
    window: str,
    sampling: str,
    available: list[str],
    resolver: _ResolveDate,
) -> list[str]:
    if sampling == "Aleatório":
        return random_dates(base_date, window, available)
    targets = target_dates(base_date, window, sampling, available)
    return resolve_dates(targets, available, resolver)


def select_evolution_entries(
    base_date: str,
    window: str,
    sampling: str,
    cached_rates: dict[str, list[RateRecord]],
    resolve_business_day: _ResolveDate | None = None,
) -> dict[str, list[RateRecord]]:
    """Seleciona curvas de evolução a partir dos registros em cache."""
    normalized_window = normalize_window(window)
    normalized_sampling = normalize_sampling(sampling)
    available = filter_cached_dates(
        base_date, normalized_window,
        (item for item, records in cached_rates.items() if records),
    )
    if not available:
        return {}
    if normalized_sampling == "Mediana":
        return median_entries(
            base_date, normalized_window, cached_rates, available
        )
    selected = _selected_dates(
        base_date, normalized_window, normalized_sampling, available,
        resolve_business_day or nearest_business_day,
    )
    return {date_str: cached_rates[date_str] for date_str in selected}
