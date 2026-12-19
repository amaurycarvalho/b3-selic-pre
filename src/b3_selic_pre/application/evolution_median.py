"""Curvas sintéticas de mediana por intervalos da janela de evolução."""

from __future__ import annotations

import statistics
from datetime import date, timedelta

from b3_selic_pre.application.evolution_window import window_bounds
from b3_selic_pre.domain.models import RateRecord


def _bucket_dates(
    start: date, end: date, available: list[str]
) -> dict[int, list[str]]:
    span = (end - start).days
    buckets: dict[int, list[str]] = {index: [] for index in range(5)}
    for date_str in available:
        parsed = date.fromisoformat(date_str)
        offset = (parsed - start).days
        if offset < 0 or parsed > end:
            continue
        index = 0 if span == 0 else min(4, offset * 5 // span)
        buckets[index].append(date_str)
    return buckets


def _median_records(
    dates_in_bucket: list[str], cached_rates: dict[str, list[RateRecord]]
) -> list[RateRecord]:
    rates_by_day: dict[int, list[float]] = {}
    day360_by_day: dict[int, int] = {}
    for date_str in dates_in_bucket:
        for record in cached_rates.get(date_str, []):
            rates_by_day.setdefault(record.day252, []).append(
                float(record.rate.replace(",", "."))
            )
            day360_by_day.setdefault(record.day252, record.day360)
    return [
        RateRecord(
            day252=day,
            day360=day360_by_day[day],
            rate=f"{statistics.median(rates_by_day[day]):.2f}".replace(".", ","),
        )
        for day in sorted(rates_by_day)
    ]


def _interval_label(start: date, end: date, index: int, span: int) -> str:
    begin = start + timedelta(days=index * span // 5)
    finish = end if index == 4 else start + timedelta(days=(index + 1) * span // 5)
    return f"Mediana {begin.isoformat()}..{finish.isoformat()}"


def median_entries(
    base_date: str,
    window: str,
    cached_rates: dict[str, list[RateRecord]],
    available: list[str],
) -> dict[str, list[RateRecord]]:
    """Gera até 5 curvas com a mediana por day252 em cada quinto da janela."""
    start, end = window_bounds(base_date, window, available)
    span = (end - start).days
    buckets = _bucket_dates(start, end, available)
    entries: dict[str, list[RateRecord]] = {}
    for index in range(5):
        dates_in_bucket = buckets[index]
        if not dates_in_bucket:
            continue
        records = _median_records(dates_in_bucket, cached_rates)
        if records:
            label = _interval_label(start, end, index, span)
            entries[label] = records
    return entries
