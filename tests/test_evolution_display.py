from pathlib import Path
from unittest import mock

from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.cached_client import CachedB3Client
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.presentation.evolution_display import (
    build_evolution_display_data,
)
from b3_selic_pre.presentation.view_model import GuiViewModel


def _records(rate="14,65"):
    return [RateRecord(day252=1, day360=3, rate=rate)]


def _snapshot(directory):
    return {
        path.name: path.read_bytes()
        for path in sorted(directory.iterdir())
    }


def _seed_cache(tmp_path: Path, dates) -> CachedB3Client:
    cache = DiskCache(cache_dir=tmp_path)
    for date_str in dates:
        cache.put(date_str, _records())
    return CachedB3Client(cache_dir=str(tmp_path))


def test_semanal_30_dias_uses_cache_without_network_or_writes(tmp_path):
    dates = [
        "2026-05-20",
        "2026-05-27",
        "2026-06-03",
        "2026-06-10",
        "2026-06-14",
        "2026-06-17",
    ]
    client = _seed_cache(tmp_path, dates)
    before = _snapshot(tmp_path)
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        selected = build_evolution_display_data(
            "2026-06-17",
            "30 dias",
            "Semanal",
            None,
            client.cached_rate_dates(),
            client.read_cached_rates,
            resolve_business_day=lambda value: value,
        )
    assert sorted(selected) == [
        "2026-05-20",
        "2026-05-27",
        "2026-06-03",
        "2026-06-10",
        "2026-06-17",
    ]
    assert _snapshot(tmp_path) == before
    for name in (
        "fetch_reference_rates",
        "fetch_rates_download",
        "fetch_rates_for_date",
    ):
        getattr(mock_b3, name).assert_not_called()


def test_changing_window_and_sampling_does_not_write_or_fetch(tmp_path):
    client = _seed_cache(
        tmp_path,
        ["2026-04-01", "2026-05-01", "2026-06-01", "2026-06-17"],
    )
    before = _snapshot(tmp_path)
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        build_evolution_display_data(
            "2026-06-17",
            "60 dias",
            "Mediana",
            None,
            client.cached_rate_dates(),
            client.read_cached_rates,
            resolve_business_day=lambda value: value,
        )
        build_evolution_display_data(
            "2026-06-17",
            "Tudo",
            "Aleatório",
            None,
            client.cached_rate_dates(),
            client.read_cached_rates,
            resolve_business_day=lambda value: value,
        )
    assert _snapshot(tmp_path) == before
    mock_b3.fetch_reference_rates.assert_not_called()
    mock_b3.fetch_rates_download.assert_not_called()


def test_empty_cache_returns_empty_without_error(tmp_path):
    client = CachedB3Client(cache_dir=str(tmp_path))
    selected = build_evolution_display_data(
        "2026-06-17",
        "30 dias",
        "Semanal",
        None,
        client.cached_rate_dates(),
        client.read_cached_rates,
    )
    assert selected == {}


def test_historical_data_is_used_when_cache_is_unavailable():
    base = "2026-06-17"
    offsets = [0, 7, 14, 21, 28]
    from datetime import date, timedelta

    historical = {
        (date.fromisoformat(base) - timedelta(days=offset)).isoformat():
        _records()
        for offset in offsets
    }
    selected = build_evolution_display_data(
        base,
        "30 dias",
        "Semanal",
        historical,
        [],
        lambda _dates: {},
    )
    assert sorted(selected) == sorted(historical)


def test_export_keeps_full_historical_data_regardless_of_display_slice():
    full = {"2026-06-10": _records(), "2026-06-17": _records()}
    model = GuiViewModel(
        records=_records(),
        historical_data=full,
        evolution_active=True,
    )
    assert "2026-06-10" in model.export_text
    assert "2026-06-17" in model.export_text
