"""Alvos de amostragem temporal para as curvas de evolução."""

from __future__ import annotations

import calendar
import hashlib
import math
import random
from collections.abc import Callable
from datetime import date, timedelta

from b3_selic_pre.application.evolution_window import window_bounds

SAMPLING_OPTIONS = (
    "Semanal",
    "Fibonacci",
    "Quinzenal",
    "Mensal",
    "Aleatório",
    "Mediana",
)
DEFAULT_SAMPLING = "Semanal"
_ResolveDate = Callable[[str], str]


def normalize_sampling(value: object) -> str:
    """Normaliza a amostragem para uma opção suportada ou o default."""
    return (
        value
        if isinstance(value, str) and value in SAMPLING_OPTIONS
        else DEFAULT_SAMPLING
    )


def _subtract_months(base: date, months: int) -> date:
    month_index = base.month - 1 - months
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _periodic_targets(base: date, lower: date, step_days: int) -> list[str]:
    targets = []
    offset = 0
    while True:
        target = base - timedelta(days=offset)
        if target < lower:
            return targets
        targets.append(target.isoformat())
        offset += step_days


def _monthly_targets(base: date, lower: date) -> list[str]:
    targets = []
    months = 0
    while True:
        target = _subtract_months(base, months)
        if target < lower:
            return targets
        targets.append(target.isoformat())
        months += 1


def _fibonacci_targets(base: date, lower: date) -> list[str]:
    targets = [base.isoformat()]
    span = (base - lower).days
    current, following = 1, 2
    while current <= span:
        targets.append((base - timedelta(days=current)).isoformat())
        current, following = following, current + following
    return targets


def target_dates(
    base_date: str, window: str, sampling: str, available: list[str]
) -> list[str]:
    """Gera os alvos cronológicos para a amostragem selecionada."""
    start, base = window_bounds(base_date, window, available)
    if sampling == "Semanal":
        return _periodic_targets(base, start, 7)
    if sampling == "Quinzenal":
        return _periodic_targets(base, start, 14)
    if sampling == "Mensal":
        return _monthly_targets(base, start)
    return _fibonacci_targets(base, start)


def _pick_nearest(
    target: str, available_dates: list[date], available: list[str]
) -> str:
    target_date = date.fromisoformat(target)
    index = min(
        range(len(available_dates)),
        key=lambda i: (abs((available_dates[i] - target_date).days), available[i]),
    )
    return available[index]


def resolve_dates(
    targets: list[str],
    available: list[str],
    resolver: _ResolveDate,
) -> list[str]:
    """Resolve alvos e escolhe a data em cache mais próxima, sem duplicatas."""
    available_dates = [date.fromisoformat(item) for item in available]
    selected = {
        _pick_nearest(resolver(target), available_dates, available)
        for target in targets
    }
    return sorted(selected)


def random_dates(
    base_date: str, window: str, available: list[str]
) -> list[str]:
    """Sorteia 10% das datas em cache com seed estável por entrada."""
    material = "|".join([base_date, window, *available]).encode("utf-8")
    seed = int.from_bytes(hashlib.sha256(material).digest(), "big")
    count = max(1, math.ceil(len(available) * 0.10))
    chosen = random.Random(seed).sample(available, min(count, len(available)))
    return sorted(chosen)
