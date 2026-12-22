"""Testes de integração do repositório SQLite de taxas SELIC Pré."""

from __future__ import annotations

import concurrent.futures
import threading

import pytest

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.selic_pre.ports import RateCurveSnapshot
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    DEFAULT_MIGRATIONS,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRateRepository,
)

FETCHED = "2026-10-30T12:00:00+00:00"


def _records(*rates):
    return [
        RateRecord(day252=index + 1, day360=index + 1, rate=rate)
        for index, rate in enumerate(rates)
    ]


def _repo(tmp_path):
    return SqliteRateRepository(Database(tmp_path / "rates.db"))


def test_roundtrip_ordering_literal_and_metadata(tmp_path):
    repo = _repo(tmp_path)
    snapshot = repo.replace_curve(
        "2026-10-30",
        _records("13,65", "14,90", "10.0"),
        source="GetDownloadFile",
        fetched_at=FETCHED,
        ttl_minutes=360,
    )
    assert snapshot.records == _records("13,65", "14,90", "10.0")
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert [record.day252 for record in loaded.records] == [1, 2, 3]
    assert [record.rate for record in loaded.records] == [
        "13,65",
        "14,90",
        "10.0",
    ]
    assert loaded.source == "GetDownloadFile"
    assert loaded.fetched_at == FETCHED
    assert loaded.ttl_minutes == 360
    assert repo.read_curve("2026-10-31") is None


def test_replace_is_atomic_uniqueness_and_updates_curve(tmp_path):
    repo = _repo(tmp_path)
    repo.replace_curve(
        "2026-10-30", _records("13,65", "14,90"), source="GetList",
        fetched_at=FETCHED,
    )
    repo.replace_curve(
        "2026-10-30", _records("15,00"), source="GetList",
        fetched_at="2026-10-31T12:00:00+00:00",
    )
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.records == _records("15,00")
    entries = repo.read_entries()
    assert len(entries) == 1
    assert entries[0].count == 1
    assert entries[0].cached_at == "2026-10-31T12:00:00+00:00"
    assert entries[0].source == "GetList"


def test_invalid_write_rejects_and_preserves_previous_curve(tmp_path):
    repo = _repo(tmp_path)
    repo.replace_curve(
        "2026-10-30", _records("13,65"), source="GetList", fetched_at=FETCHED
    )
    with pytest.raises(PersistenceValidationError):
        repo.replace_curve(
            "2026-10-30",
            [RateRecord(1, 1, "14,65"), RateRecord(2, 2, "14,123")],
            source="GetList",
            fetched_at=FETCHED,
        )
    with pytest.raises(PersistenceValidationError):
        repo.replace_curve(
            "2026-10-30", [], source="GetList", fetched_at=FETCHED
        )
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.records == _records("13,65")


def test_snapshot_replace_and_dates_filters(tmp_path):
    repo = _repo(tmp_path)
    for day in ("2026-10-28", "2026-10-30", "2026-11-01"):
        repo.replace_curve(
            RateCurveSnapshot(
                reference_date=day,
                records=_records("14,65"),
                source="GetList",
                fetched_at=FETCHED,
                ttl_minutes=None,
            )
        )
    assert repo.read_dates() == ["2026-10-28", "2026-10-30", "2026-11-01"]
    assert repo.read_dates(inicio="2026-10-29", fim="2026-11-01") == [
        "2026-10-30",
        "2026-11-01",
    ]
    assert repo.read_dates(fim="2026-10-30") == ["2026-10-28", "2026-10-30"]
    assert repo.read_dates(inicio="2026-10-30") == ["2026-10-30", "2026-11-01"]
    curves = repo.read_curves(["2026-11-01", "2026-10-30", "2020-01-01"])
    assert sorted(curves) == ["2026-10-30", "2026-11-01"]
    assert repo.latest_date() == "2026-11-01"


def test_read_by_day_252_and_day_360_with_range_and_source(tmp_path):
    repo = _repo(tmp_path)
    repo.replace_curve(
        "2026-10-30",
        [RateRecord(1, 1, "13,65"), RateRecord(21, 30, "14,90")],
        source="GetDownloadFile",
        fetched_at=FETCHED,
    )
    repo.replace_curve(
        "2026-11-01",
        [RateRecord(21, 30, "15,00")],
        source="GetList",
        fetched_at=FETCHED,
    )
    by_252 = repo.read_by_day_252(21)
    assert [point.reference_date for point in by_252] == [
        "2026-10-30",
        "2026-11-01",
    ]
    assert [point.rate for point in by_252] == ["14,90", "15,00"]
    assert by_252[0].day_252 == 21
    assert by_252[0].day_360 == 30
    assert by_252[0].source == "GetDownloadFile"
    filtered = repo.read_by_day_360(30, inicio="2026-10-31")
    assert [point.reference_date for point in filtered] == ["2026-11-01"]
    assert filtered[0].source == "GetList"


def test_readonly_empty_repository_does_not_create_database(tmp_path):
    db_path = tmp_path / "missing.db"
    repo = SqliteRateRepository(Database(db_path))
    assert repo.read_curve("2026-10-30") is None
    assert repo.read_dates() == []
    assert repo.read_entries() == []
    assert repo.read_curves(["2026-10-30"]) == {}
    assert repo.read_by_day_252(1) == []
    assert repo.read_by_day_360(1) == []
    assert repo.latest_date() is None
    assert not db_path.exists()


def test_concurrent_writers_serialize_without_mixed_curves(tmp_path):
    path = tmp_path / "rates.db"
    database = Database(path)
    apply_migrations(database, DEFAULT_MIGRATIONS)
    repo = SqliteRateRepository(database)
    first = _records(*[f"{10 + index},00" for index in range(50)])
    second = _records(*[f"{20 + index},00" for index in range(50)])
    barrier = threading.Barrier(2)

    def write(records):
        barrier.wait()
        SqliteRateRepository(Database(path)).replace_curve(
            "2026-10-30",
            records,
            source="GetList",
            fetched_at=FETCHED,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(write, first),
            executor.submit(write, second),
        ]
        for future in futures:
            future.result()
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.records in (first, second)
    assert len(loaded.records) == 50
