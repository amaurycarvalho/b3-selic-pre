"""Testes de integração repository-first do cliente, fábrica e evolução."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import pytest

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.application.evolution_sampling import select_evolution_entries
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.cached_client import CachedB3Client
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRateRepository,
)
from b3_selic_pre.infrastructure.rates_factory import build_rates_services
from b3_selic_pre.presentation.evolution_display import (
    build_evolution_display_data,
)

FETCHED = "2026-06-17T12:00:00+00:00"


def _records(rate="13,65"):
    return [RateRecord(day252=1, day360=3, rate=rate)]


def _make(tmp_path, *, ttl_minutes=360):
    database = Database(tmp_path / "rates.db")
    repo = SqliteRateRepository(database)
    cache_dir = tmp_path / "rates"
    services = build_rates_services(
        cache_dir,
        repository=repo,
        database=database,
        ttl_minutes=ttl_minutes,
        lock_path=tmp_path / "rates.lock",
    )
    return services, repo, cache_dir


def test_repository_first_read_avoids_network_and_uses_raw_fallback(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    repo.replace_curve(
        "2026-06-10",
        _records("14,00"),
        source="GetDownloadFile",
        fetched_at=FETCHED,
    )
    DiskCache(cache_dir).put(
        "2026-06-11", _records("14,10"), source="GetDownloadFile"
    )
    messages = []
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        assert services.client.fetch_rates_for_date(
            "2026-06-10", source_callback=messages.append
        ) == _records("14,00")
        assert services.client.fetch_rates_for_date(
            "2026-06-11", source_callback=messages.append
        ) == _records("14,10")
        mock_b3.fetch_rates_for_date.assert_not_called()
        mock_b3.fetch_rates_download.assert_not_called()
        mock_b3.fetch_reference_rates.assert_not_called()
    assert messages == ["Cache (2026-06-10)", "Cache (2026-06-11)"]
    loaded = repo.read_curve("2026-06-11")
    assert loaded is not None
    assert loaded.source == "GetDownloadFile"


def test_fallback_raw_when_repository_read_fails(tmp_path):
    class _BrokenRepository:
        def read_curve(self, date_str):
            raise PersistenceError("boom")

        def read_dates(self):
            raise PersistenceError("boom")

    cache_dir = tmp_path / "rates"
    DiskCache(cache_dir).put("2026-06-10", _records("14,55"), source="GetList")
    client = CachedB3Client(
        cache_dir=str(cache_dir),
        repository=_BrokenRepository(),
    )
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        assert client.fetch_rates_for_date("2026-06-10") == _records("14,55")
        mock_b3.fetch_rates_for_date.assert_not_called()


def test_today_ttl_expires_but_past_date_never_expires(tmp_path):
    services, repo, _cache_dir = _make(tmp_path)
    old = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    today = datetime.now(UTC).date().isoformat()
    repo.replace_curve(
        today, _records("12,00"), source="GetList", fetched_at=old, ttl_minutes=30
    )
    repo.replace_curve(
        "2026-01-05",
        _records("13,00"),
        source="GetDownloadFile",
        fetched_at=old,
        ttl_minutes=30,
    )
    expected = _records("15,00")
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
        return_value=(expected, "GetList"),
    ) as mock_fetch:
        assert services.client.fetch_rates_for_date("2026-01-05") == _records(
            "13,00"
        )
        mock_fetch.assert_not_called()
        assert services.client.fetch_rates_for_date(today) == expected
        mock_fetch.assert_called_once()
    loaded = repo.read_curve(today)
    assert loaded is not None
    assert loaded.records == expected
    assert DiskCache(tmp_path / "rates").get(today) == expected


def test_force_refresh_valid_updates_both_and_records_fallback_source(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    old_records = _records("12,00")
    new_records = _records("15,50")
    repo.replace_curve(
        "2026-06-10", old_records, source="GetDownloadFile", fetched_at=FETCHED
    )
    DiskCache(cache_dir).put(
        "2026-06-10", old_records, source="GetDownloadFile"
    )
    messages = []
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
        return_value=(new_records, "GetList"),
    ):
        result = services.client.fetch_rates_for_date(
            "2026-06-10", force=True, source_callback=messages.append
        )
    assert result == new_records
    assert messages == ["API B3"]
    assert DiskCache(cache_dir).get("2026-06-10") == new_records
    loaded = repo.read_curve("2026-06-10")
    assert loaded is not None
    assert loaded.records == new_records
    assert loaded.source == "GetList"


def test_force_refresh_invalid_preserves_cache_and_repository(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    old_records = _records("12,00")
    repo.replace_curve(
        "2026-06-10", old_records, source="GetDownloadFile", fetched_at=FETCHED
    )
    DiskCache(cache_dir).put(
        "2026-06-10", old_records, source="GetDownloadFile"
    )
    invalid = [RateRecord(day252=1, day360=3, rate="15,123")]
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
        return_value=(invalid, "GetList"),
    ):
        services.client.fetch_rates_for_date("2026-06-10", force=True)
    assert DiskCache(cache_dir).get("2026-06-10") == old_records
    loaded = repo.read_curve("2026-06-10")
    assert loaded is not None
    assert loaded.records == old_records
    assert loaded.source == "GetDownloadFile"


def test_persistence_failure_preserves_raw_result_and_logs(tmp_path, caplog):
    services, repo, cache_dir = _make(tmp_path)
    old_records = _records("12,00")
    repo.replace_curve(
        "2026-06-10", old_records, source="GetDownloadFile", fetched_at=FETCHED
    )
    new_records = _records("15,50")
    with mock.patch.object(
        repo, "replace_curve", side_effect=PersistenceError("db down")
    ), mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
        return_value=(new_records, "GetDownloadFile"),
    ), caplog.at_level(logging.WARNING):
        result = services.client.fetch_rates_for_date(
            "2026-06-10", force=True
        )
    assert result == new_records
    assert DiskCache(cache_dir).get("2026-06-10") == new_records
    assert any("Falha de persistência" in record.message for record in caplog.records)
    saved = SqliteRateRepository(Database(tmp_path / "rates.db")).read_curve(
        "2026-06-10"
    )
    assert saved is not None
    assert saved.records == old_records


def test_historical_uses_local_first_and_only_fetches_missing(tmp_path):
    services, repo, _cache_dir = _make(tmp_path)
    base = "2026-06-17"
    repo.replace_curve(
        "2026-06-10", _records("12,00"), source="GetDownloadFile", fetched_at=FETCHED
    )
    repo.replace_curve(
        "2026-06-03", _records("12,10"), source="GetDownloadFile", fetched_at=FETCHED
    )
    fetched = []
    new_records = _records("14,00")

    def fake(date_str, **_kwargs):
        fetched.append(date_str)
        return new_records, "GetDownloadFile"

    messages = []
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.datetime",
    ) as mock_dt, mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
        side_effect=fake,
    ):
        mock_dt.now.return_value = datetime(2026, 6, 17, 13, tzinfo=UTC)
        result = services.client.fetch_historical_rates(
            base, source_callback=messages.append
        )
    assert len(result) == 5
    assert sorted(fetched) == ["2026-05-20", "2026-05-27", "2026-06-17"]
    assert result["2026-06-10"] == _records("12,00")
    assert messages == ["Cache (2/5 datas) + B3"]


def test_cached_reads_include_old_repository_dates_beyond_raw_retention(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    repo.replace_curve(
        "2020-01-02", _records("10,00"), source="GetList", fetched_at=FETCHED
    )
    DiskCache(cache_dir).put(
        "2026-06-10", _records("14,00"), source="GetDownloadFile"
    )
    client = services.client
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        assert client.cached_rate_dates() == ["2020-01-02", "2026-06-10"]
        rates = client.read_cached_rates(["2020-01-02", "2026-06-10"])
        mock_b3.fetch_rates_for_date.assert_not_called()
    assert rates["2020-01-02"] == _records("10,00")
    assert rates["2026-06-10"] == _records("14,00")


def test_readonly_miss_creates_no_files(tmp_path):
    cache_dir = tmp_path / "empty"
    db_path = tmp_path / "db.sqlite"
    services = build_rates_services(
        cache_dir,
        database=Database(db_path),
    )
    assert not cache_dir.exists()
    assert not db_path.exists()
    assert services.client.cached_rate_dates() == []
    assert services.client.read_cached_rates(["2026-06-10"]) == {}
    assert services.client.read_cached_rates() == {}
    assert not cache_dir.exists()
    assert not db_path.exists()


def test_factory_is_lazy_and_accepts_fake_adapters(tmp_path):
    cache_dir = tmp_path / "cache"
    database = Database(tmp_path / "db.sqlite")
    services = build_rates_services(cache_dir, database=database)
    assert not database.path.exists()
    assert not cache_dir.exists()
    class _FakeRepo:
        def read_curve(self, date_str):
            return None

        def read_dates(self):
            return []

    class _FakeClient:
        pass

    fake_repo = _FakeRepo()
    fake_client = _FakeClient()
    injected = build_rates_services(
        cache_dir,
        repository=fake_repo,
        client=fake_client,
        calendar=object(),
    )
    assert injected.repository is fake_repo
    assert injected.client is fake_client


def test_evolution_tudo_uses_repository_dates_equivalently(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    repo.replace_curve(
        "2024-01-02", _records("10,00"), source="GetList", fetched_at=FETCHED
    )
    for date_str in ("2026-06-03", "2026-06-10", "2026-06-17"):
        repo.replace_curve(
            date_str,
            _records("14,00"), source="GetDownloadFile", fetched_at=FETCHED,
        )
    cache = DiskCache(cache_dir)
    cache.put("2026-06-17", _records("14,00"), source="GetList")
    client = services.client
    cached_dates = client.cached_rate_dates()
    assert "2024-01-02" in cached_dates
    all_rates = client.read_cached_rates(cached_dates)
    for sampling in (
        "Semanal",
        "Fibonacci",
        "Quinzenal",
        "Mensal",
        "Aleatório",
        "Mediana",
    ):
        via_client = build_evolution_display_data(
            "2026-06-17",
            "Tudo",
            sampling,
            None,
            cached_dates,
            client.read_cached_rates,
        )
        direct = select_evolution_entries(
            "2026-06-17", "Tudo", sampling, all_rates
        )
        assert via_client == direct


def test_history_survives_raw_expiration_and_read_does_not_delete(tmp_path):
    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_RATES,
        RawRetentionStore,
    )

    services, repo, cache_dir = _make(tmp_path)
    DiskCache(cache_dir).put(
        "2026-06-10", _records("14,00"), source="GetDownloadFile"
    )
    assert services.bridge.ensure_ready()
    database = repo.database
    store = RawRetentionStore(database)
    state = store.get(DOMAIN_RATES, "2026-06-10")
    assert state is not None
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.record(
        DOMAIN_RATES, "2026-06-10", state.verified_hash, verified_at=old
    )
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        assert services.client.read_cached_rates(["2026-06-10"]) == {
            "2026-06-10": _records("14,00")
        }
        mock_b3.fetch_rates_for_date.assert_not_called()
    raw_path = cache_dir / "2026-06-10.json"
    assert raw_path.exists()

    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo
    )
    assert removed == ["2026-06-10"]
    assert not raw_path.exists()
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        assert services.client.fetch_rates_for_date("2026-06-10") == _records(
            "14,00"
        )
        mock_b3.fetch_rates_for_date.assert_not_called()
    assert not raw_path.exists()
    saved = repo.read_curve("2026-06-10")
    assert saved is not None
    assert saved.records == _records("14,00")


def test_force_write_triggers_housekeeping_backfill_of_pending_v2(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    cache = DiskCache(cache_dir)
    for date_str, rate in (
        ("2026-06-08", "13,00"),
        ("2026-06-09", "13,10"),
        ("2026-06-10", "13,20"),
    ):
        cache.put(date_str, _records(rate), source="GetDownloadFile")
    repo.replace_curve(
        "2026-06-08",
        _records("13,00"),
        source="GetDownloadFile",
        fetched_at=FETCHED,
    )
    forced = _records("14,00")
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
        return_value=(forced, "GetList"),
    ) as mock_fetch:
        result = services.client.fetch_rates_for_date(
            "2026-06-17", force=True
        )
    assert result == forced
    mock_fetch.assert_called_once()
    assert repo.read_dates() == [
        "2026-06-08",
        "2026-06-09",
        "2026-06-10",
        "2026-06-17",
    ]
    for date_str in (
        "2026-06-08",
        "2026-06-09",
        "2026-06-10",
        "2026-06-17",
    ):
        assert (cache_dir / f"{date_str}.json").exists()


def test_housekeeping_integration_failure_preserves_expired_raw(tmp_path):
    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_RATES,
        RawRetentionStore,
    )

    services, repo, cache_dir = _make(tmp_path)
    cache = DiskCache(cache_dir)
    cache.put(
        "2026-06-09", _records("13,10"), source="GetDownloadFile"
    )
    old_path = cache_dir / "2026-06-09.json"
    old = (datetime.now(UTC) - timedelta(days=40)).isoformat()
    RawRetentionStore(repo.database).record(
        DOMAIN_RATES, "2026-06-09", _sha256(old_path), old
    )
    cache.put(
        "2026-06-10", _records("13,20"), source="GetDownloadFile"
    )

    def fail(*args, **kwargs):
        raise PersistenceError("boom")

    with mock.patch.object(repo, "replace_curve", fail):
        removed = cache.housekeeping(
            max_age_days=30,
            repository=repo,
            bridge=services.bridge,
        )
    assert removed == []
    assert old_path.exists()
    assert (cache_dir / "2026-06-10.json").exists()


def _file_snapshot(root):
    return {
        path.relative_to(root): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_local_snapshot_reads_repository_first_and_raw_fallback_read_only(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    repo.replace_curve(
        "2020-01-02",
        _records("10,00"),
        source="GetDownloadFile",
        fetched_at=FETCHED,
    )
    DiskCache(cache_dir).put(
        "2026-06-10", _records("14,00"), source="GetDownloadFile"
    )
    before = _file_snapshot(tmp_path)
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        repo_snapshot = services.client.local_curve_snapshot("2020-01-02")
        raw_snapshot = services.client.local_curve_snapshot("2026-06-10")
        missing = services.client.local_curve_snapshot("2026-06-11")
        assert services.client.cached_rate_dates() == [
            "2020-01-02",
            "2026-06-10",
        ]
        mock_b3.fetch_rates_for_date.assert_not_called()
    assert repo_snapshot is not None
    assert repo_snapshot.records == _records("10,00")
    assert repo_snapshot.source == "GetDownloadFile"
    assert repo_snapshot.fetched_at == FETCHED
    assert raw_snapshot is not None
    assert raw_snapshot.records == _records("14,00")
    assert raw_snapshot.source == "GetDownloadFile"
    assert raw_snapshot.fetched_at
    assert missing is None
    assert _file_snapshot(tmp_path) == before


def test_local_snapshot_allow_expired_returns_stale_today_without_mutation(
    tmp_path,
):
    cache_dir = tmp_path / "rates"
    today = datetime.now(UTC).date().isoformat()
    old = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    path = DiskCache(cache_dir)._cache_path(today)
    path.parent.mkdir(parents=True, exist_ok=True)
    import json

    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "cached_at": old,
                "ttl_minutes": 30,
                "complete": True,
                "expected_count": 1,
                "source": "GetList",
                "records": [
                    {"day252": 1, "day360": 3, "rate": "13,65"}
                ],
            }
        ),
        encoding="utf-8",
    )
    client = CachedB3Client(cache_dir=str(cache_dir))
    before = _file_snapshot(tmp_path)
    assert client.local_curve_snapshot(today) is None
    snapshot = client.local_curve_snapshot(today, allow_expired=True)
    assert snapshot is not None
    assert snapshot.records == _records("13,65")
    assert snapshot.source == "GetList"
    assert snapshot.fetched_at == old
    assert _file_snapshot(tmp_path) == before


def test_previous_cached_date_ignores_ttl_window_and_later_dates(tmp_path):
    services, repo, cache_dir = _make(tmp_path)
    repo.replace_curve(
        "2020-01-02",
        _records("10,00"),
        source="GetDownloadFile",
        fetched_at=FETCHED,
    )
    DiskCache(cache_dir).put(
        "2026-06-10", _records("14,00"), source="GetDownloadFile"
    )
    DiskCache(cache_dir).put(
        "2026-06-17", _records("14,10"), source="GetDownloadFile"
    )
    before = _file_snapshot(tmp_path)
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        client = services.client
        assert client.previous_cached_date("2026-06-17") == "2026-06-10"
        assert client.previous_cached_date("2026-06-10") == "2020-01-02"
        assert client.previous_cached_date("2020-01-02") is None
        mock_b3.fetch_rates_for_date.assert_not_called()
    assert _file_snapshot(tmp_path) == before


def test_readonly_listing_does_not_trigger_lazy_import_or_lock(tmp_path):
    cache_dir = tmp_path / "rates"
    DiskCache(cache_dir).put(
        "2026-06-10", _records("14,00"), source="GetDownloadFile"
    )
    database = Database(tmp_path / "db.sqlite")
    services = build_rates_services(
        cache_dir,
        database=database,
        lock_path=tmp_path / "rates.lock",
    )
    before = _file_snapshot(tmp_path)
    assert services.client.cached_rate_dates() == ["2026-06-10"]
    assert services.client.previous_cached_date("2026-06-11") == "2026-06-10"
    assert services.client.read_cached_rates() == {
        "2026-06-10": _records("14,00")
    }
    assert _file_snapshot(tmp_path) == before
    assert not database.path.exists()
    assert not (tmp_path / "rates.lock").exists()


def test_readonly_fallback_handles_corrupt_and_incomplete_without_mutation(
    tmp_path,
):
    cache_dir = tmp_path / "rates"
    cache_dir.mkdir()
    corrupt = cache_dir / "2026-06-16.json"
    corrupt.write_text("not json", encoding="utf-8")
    incomplete = cache_dir / "2026-06-15.json"
    incomplete.write_text(
        '{"schema_version": 2, "complete": false}',
        encoding="utf-8",
    )
    client = CachedB3Client(cache_dir=str(cache_dir))
    before = _file_snapshot(tmp_path)
    assert client.local_curve_snapshot("2026-06-16") is None
    assert client.local_curve_snapshot("2026-06-15") is None
    assert client.cached_rate_dates() == []
    assert client.previous_cached_date("2026-06-17") is None
    assert _file_snapshot(tmp_path) == before


def _sha256(path):
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()

