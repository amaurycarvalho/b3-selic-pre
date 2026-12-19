from datetime import date, timedelta

from b3_selic_pre.application.evolution_sampling import (
    DEFAULT_SAMPLING,
    DEFAULT_WINDOW,
    filter_cached_dates,
    normalize_sampling,
    normalize_window,
    select_evolution_entries,
)
from b3_selic_pre.domain.models import RateRecord


def _records(*pairs):
    return [
        RateRecord(day252=day, day360=day, rate=str(rate).replace(".", ","))
        for day, rate in pairs
    ]


def _day(base: str, offset: int) -> str:
    return (date.fromisoformat(base) - timedelta(days=offset)).isoformat()


def test_normalize_defaults_and_invalid_values():
    assert normalize_window(None) == DEFAULT_WINDOW
    assert normalize_window("invalida") == "30 dias"
    assert normalize_window("Tudo") == "Tudo"
    assert normalize_sampling(None) == DEFAULT_SAMPLING
    assert normalize_sampling("invalida") == "Semanal"
    assert normalize_sampling("Mediana") == "Mediana"


def test_filter_cached_dates_window_and_tudo():
    base = "2026-06-17"
    dates = [
        _day(base, 0),
        _day(base, 29),
        _day(base, 30),
        _day(base, 31),
        _day(base, 400),
        "2026-06-18",
        "invalida",
    ]
    assert filter_cached_dates(base, "30 dias", dates) == [
        _day(base, 30),
        _day(base, 29),
        base,
    ]
    assert len(filter_cached_dates(base, "Tudo", dates)) == 5


def test_semanal_30_days_selects_five_current_targets():
    base = "2026-06-17"
    cache = { _day(base, offset): _records((1, 14.0)) for offset in (0, 7, 14, 21, 28) }
    selected = select_evolution_entries(base, "30 dias", "Semanal", cache)
    assert list(selected) == sorted(cache)


def test_proximity_tie_prefers_older_cached_date():
    base = "2026-06-17"
    cache = {
        base: _records((1, 14.0)),
        "2026-06-09": _records((1, 14.0)),
        "2026-06-11": _records((1, 14.0)),
    }
    selected = select_evolution_entries(base, "30 dias", "Semanal", cache)
    assert "2026-06-09" in selected
    assert "2026-06-11" not in selected


def test_duplicate_resolved_dates_are_deduplicated():
    base = "2026-06-17"
    cache = {base: _records((1, 14.0))}
    selected = select_evolution_entries(base, "30 dias", "Semanal", cache)
    assert list(selected) == [base]


def test_fibonacci_targets_follow_sequence_within_window():
    base = "2026-06-17"
    offsets = [0, 1, 2, 3, 5, 8, 13, 21, 34]
    cache = {_day(base, offset): _records((1, 14.0)) for offset in offsets}
    selected = select_evolution_entries(
        base, "30 dias", "Fibonacci", cache, resolve_business_day=lambda value: value
    )
    expected = sorted(_day(base, offset) for offset in offsets if offset <= 30)
    assert list(selected) == expected


def test_quinzenal_and_mensal_targets():
    base = "2026-06-17"
    quinzenal_dates = [_day(base, offset) for offset in (0, 14, 28, 42, 56)]
    quinzenal_cache = {item: _records((1, 14.0)) for item in quinzenal_dates}
    selected = select_evolution_entries(
        base, "60 dias", "Quinzenal", quinzenal_cache,
        resolve_business_day=lambda value: value,
    )
    assert list(selected) == sorted(quinzenal_dates)

    mensal_dates = [_day(base, 0), _day(base, 30), _day(base, 60)]
    mensal_cache = {item: _records((1, 14.0)) for item in mensal_dates}
    selected = select_evolution_entries(
        base, "90 dias", "Mensal", mensal_cache,
        resolve_business_day=lambda value: value,
    )
    assert list(selected) == sorted(mensal_dates)


def test_mensal_clamps_day_to_month_end():
    base = "2026-03-31"
    cache = {
        "2026-03-31": _records((1, 14.0)),
        "2026-02-28": _records((1, 14.0)),
        "2026-01-31": _records((1, 14.0)),
    }
    selected = select_evolution_entries(
        base, "180 dias", "Mensal", cache,
        resolve_business_day=lambda value: value,
    )
    assert list(selected) == sorted(cache)


def test_random_uses_ten_percent_ceil_and_is_stable():
    base = "2026-06-17"
    cache = {_day(base, offset): _records((1, 14.0)) for offset in range(21)}
    first = select_evolution_entries(base, "Tudo", "Aleatório", cache)
    second = select_evolution_entries(base, "Tudo", "Aleatório", cache)
    assert len(first) == 3
    assert list(first) == list(second)


def test_median_divides_window_and_uses_median_per_day():
    base = "2026-05-31"
    first_bucket_dates = ["2026-03-05", "2026-03-10", "2026-03-15"]
    cache = {
        "2026-03-05": _records((1, 10.0)),
        "2026-03-10": _records((1, 12.0)),
        "2026-03-15": _records((1, 14.0)),
        "2026-03-25": _records((1, 15.0)),
        "2026-04-10": _records((1, 16.0)),
        "2026-04-30": _records((1, 17.0)),
        "2026-05-20": _records((1, 18.0)),
    }
    selected = select_evolution_entries(
        base, "90 dias", "Mediana", cache,
        resolve_business_day=lambda value: value,
    )
    labels = list(selected)
    assert labels == [
        "Mediana 2026-03-02..2026-03-20",
        "Mediana 2026-03-20..2026-04-07",
        "Mediana 2026-04-07..2026-04-25",
        "Mediana 2026-04-25..2026-05-13",
        "Mediana 2026-05-13..2026-05-31",
    ]
    first_records = selected[labels[0]]
    assert first_records[0].day252 == 1
    assert first_records[0].rate == "12,00"


def test_median_even_count_averages_central_values():
    base = "2026-05-31"
    cache = {
        "2026-03-05": _records((1, 10.0)),
        "2026-03-10": _records((1, 14.0)),
    }
    selected = select_evolution_entries(
        base, "90 dias", "Mediana", cache,
        resolve_business_day=lambda value: value,
    )
    assert list(selected.values())[0][0].rate == "12,00"


def test_median_omits_empty_buckets_and_tudo_spans_oldest_to_base():
    base = "2026-05-31"
    cache = {
        "2026-01-01": _records((1, 11.0)),
        "2026-01-10": _records((1, 12.0)),
    }
    selected = select_evolution_entries(
        base, "Tudo", "Mediana", cache,
        resolve_business_day=lambda value: value,
    )
    labels = list(selected)
    assert labels == ["Mediana 2026-01-01..2026-01-31"]

    full_span = {
        "2026-01-01": _records((1, 11.0)),
        "2026-05-20": _records((1, 12.0)),
    }
    selected_full = select_evolution_entries(
        base, "Tudo", "Mediana", full_span,
        resolve_business_day=lambda value: value,
    )
    labels = list(selected_full)
    assert labels[0].startswith("Mediana 2026-01-01..")
    assert labels[-1].endswith("..2026-05-31")


def test_select_evolution_entries_empty_cache_returns_empty():
    assert select_evolution_entries("2026-06-17", "30 dias", "Semanal", {}) == {}
