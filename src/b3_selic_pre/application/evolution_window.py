"""Janela de visualização e filtragem de datas do cache de taxas."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

WINDOW_OPTIONS = (
    "30 dias",
    "60 dias",
    "90 dias",
    "180 dias",
    "360 dias",
    "Tudo",
)
DEFAULT_WINDOW = "30 dias"
_WINDOW_DAYS = {
    "30 dias": 30,
    "60 dias": 60,
    "90 dias": 90,
    "180 dias": 180,
    "360 dias": 360,
}


def normalize_window(value: object) -> str:
    """Normaliza a janela para uma opção suportada ou o default."""
    return value if isinstance(value, str) and value in WINDOW_OPTIONS else DEFAULT_WINDOW


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def filter_cached_dates(
    base_date: str, window: str, cached_dates: Iterable[str]
) -> list[str]:
    """Filtra datas válidas do cache dentro da janela e até a data-base."""
    base = _parse_date(base_date)
    if base is None:
        return []
    normalized = normalize_window(window)
    cutoff = None
    if normalized != "Tudo":
        cutoff = base - timedelta(days=_WINDOW_DAYS[normalized])
    result = []
    for date_str in cached_dates:
        parsed = _parse_date(date_str)
        if parsed is None or parsed > base:
            continue
        if cutoff is not None and parsed < cutoff:
            continue
        result.append(parsed.isoformat())
    return sorted(set(result))


def window_bounds(
    base_date: str, window: str, available: list[str]
) -> tuple[date, date]:
    """Retorna os limites inclusivos da janela para as datas disponíveis."""
    base = date.fromisoformat(base_date)
    normalized = normalize_window(window)
    if normalized == "Tudo":
        return date.fromisoformat(min(available)), base
    return base - timedelta(days=_WINDOW_DAYS[normalized]), base
