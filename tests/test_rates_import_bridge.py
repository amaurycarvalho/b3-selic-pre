"""Testes do importador do cache bruto e da ponte lazy de taxas."""

from __future__ import annotations

import concurrent.futures
import json
import threading
from pathlib import Path

import pytest

from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.rates_bridge import (
    RateHistoryBridge,
)
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    RateHistoryImporter,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRateRepository,
)


def _records(rate="13,65"):
    return [RateRecord(day252=1, day360=3, rate=rate)]


def _snapshot(directory):
    return {
        path.name: path.read_bytes()
        for path in sorted(directory.iterdir())
        if path.is_file()
    }


def _seed(cache_dir, date_str, **kwargs):
    cache = DiskCache(cache_dir)
    cache.put(date_str, _records(), source=kwargs.pop("source", "GetList"), **kwargs)
    return json.loads(
        (Path(cache_dir) / f"{date_str}.json").read_text(encoding="utf-8")
    )


def _write_raw(cache_dir, date_str, payload):
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    (Path(cache_dir) / f"{date_str}.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )


def _payload(date_str="2026-10-30", **overrides):
    data = {
        "schema_version": 2,
        "cached_at": "2026-10-30T12:00:00+00:00",
        "ttl_minutes": None,
        "complete": True,
        "expected_count": 1,
        "source": "GetList",
        "records": [{"day252": 1, "day360": 3, "rate": "13,65"}],
    }
    data.update(overrides)
    return data


def test_importer_imports_valid_and_preserves_metadata_and_files(tmp_path):
    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    payload = _seed(cache_dir, "2026-10-30", ttl_minutes=30, source="GetDownloadFile")
    before = _snapshot(cache_dir)
    importer = RateHistoryImporter(repo, cache_dir)
    assert importer.import_all() == {"2026-10-30": True}
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.records == _records()
    assert loaded.source == "GetDownloadFile"
    assert loaded.fetched_at == payload["cached_at"]
    assert loaded.ttl_minutes == 30
    assert _snapshot(cache_dir) == before


@pytest.mark.legacy_migration
def test_importer_migrates_valid_legacy_and_ignores_invalid_entries(tmp_path):
    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    disk = DiskCache(cache_dir)
    disk.put("2026-10-30", _records(), source="GetList")
    valid_before = (cache_dir / "2026-10-30.json").read_bytes()
    _write_raw(cache_dir, "2026-10-29", {"cached_at": "2026-10-29T12:00:00+00:00", "ttl_minutes": None, "records": [{"day252": 1, "day360": 1, "rate": "13,65"}]})
    _write_raw(cache_dir, "2026-10-28", _payload(complete=False))
    _write_raw(cache_dir, "2026-10-27", _payload(expected_count=2))
    _write_raw(cache_dir, "2026-10-26", _payload(source="Other"))
    _write_raw(cache_dir, "2026-10-25", _payload(cached_at="invalid"))
    _write_raw(cache_dir, "2026-10-24", _payload(ttl_minutes=0))
    _write_raw(cache_dir, "2026-10-23", _payload(records=[{"day252": 1, "day360": 1, "rate": "13,650"}]))
    (cache_dir / "2026-10-22.json").write_text("not json", encoding="utf-8")
    before = _snapshot(cache_dir)
    importer = RateHistoryImporter(repo, cache_dir)
    assert importer.import_all() == {
        "2026-10-29": True,
        "2026-10-30": True,
    }
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    legacy = repo.read_curve("2026-10-29")
    assert legacy is not None
    assert legacy.source == "LegacyCache"
    assert _snapshot(cache_dir) == before
    assert (cache_dir / "2026-10-30.json").read_bytes() == valid_before


def test_bridge_is_lazy_uses_signature_and_preserves_old_dates(tmp_path):
    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    _seed(cache_dir, "2026-10-30")
    before = _snapshot(cache_dir)
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)
    calls = []
    real_import = bridge.importer.import_all

    def counted():
        calls.append(1)
        return real_import()

    bridge.importer.import_all = counted
    assert bridge.ensure_ready()
    assert bridge.ensure_ready()
    assert len(calls) == 1
    assert repo.read_dates() == ["2026-10-30"]
    _seed(cache_dir, "2026-10-29")
    assert bridge.ensure_ready()
    assert len(calls) == 2
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    (cache_dir / "2026-10-29.json").unlink()
    bridge.invalidate()
    assert bridge.ensure_ready()
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    assert (cache_dir / "2026-10-30.json").exists()
    assert "action.lock" not in bridge.lock_path.name


def test_bridge_concurrent_ensure_ready_does_not_deadlock(tmp_path):
    cache_dir = tmp_path / "rates"
    database_path = tmp_path / "db.sqlite"
    _seed(cache_dir, "2026-10-30")
    repo = SqliteRateRepository(Database(database_path))
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)
    barrier = threading.Barrier(2)

    def run():
        barrier.wait()
        assert bridge.ensure_ready()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(run) for _ in range(2)]
        for future in futures:
            future.result()
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.records == _records()


def test_importer_records_verification_and_housekeeping_preserves_history(
    tmp_path,
):
    from datetime import UTC, datetime, timedelta

    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_RATES,
        RawRetentionStore,
    )

    cache_dir = tmp_path / "rates"
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    _seed(cache_dir, "2026-10-30")
    importer = RateHistoryImporter(repo, cache_dir)

    assert importer.import_all() == {"2026-10-30": True}
    store = RawRetentionStore(database)
    state = store.get(DOMAIN_RATES, "2026-10-30")
    assert state is not None
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.record(
        DOMAIN_RATES, "2026-10-30", state.verified_hash, verified_at=old
    )
    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo
    )
    assert removed == ["2026-10-30"]
    assert not (cache_dir / "2026-10-30.json").exists()
    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.records == _records()


def test_housekeeping_uses_bridge_sync_and_derives_default_lock(tmp_path):
    cache_dir = tmp_path / "rates"
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    _seed(cache_dir, "2026-10-29")
    _seed(cache_dir, "2026-10-30")
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)
    cache = DiskCache(cache_dir)
    assert cache.housekeeping(
        max_age_days=30, repository=repo, bridge=bridge
    ) == []
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    assert (cache_dir / "2026-10-29.json").exists()
    assert (cache_dir / "2026-10-30.json").exists()
    calls = []
    real_import = bridge.importer.import_all

    def counted():
        calls.append(1)
        return real_import()

    bridge.importer.import_all = counted
    assert cache.housekeeping(
        max_age_days=30, repository=repo, bridge=bridge
    ) == []
    assert calls == []
    default_lock = cache_dir.parent / f".{cache_dir.name}-rates.lock"
    assert default_lock.exists()


def test_housekeeping_without_bridge_derives_default_rates_lock(tmp_path):
    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    _seed(cache_dir, "2026-10-30")
    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo
    )
    assert removed == []
    assert repo.read_dates() == ["2026-10-30"]
    assert (cache_dir.parent / f".{cache_dir.name}-rates.lock").exists()


def test_housekeeping_bridge_failure_preserves_raw_files(tmp_path, caplog):
    from b3_selic_pre.application.errors import PersistenceError

    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    _seed(cache_dir, "2026-10-30")
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)

    def fail():
        raise PersistenceError("boom")

    bridge.importer.import_all = fail
    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo, bridge=bridge
    )
    assert removed == []
    assert (cache_dir / "2026-10-30.json").exists()
    assert "Falha ao importar o cache bruto de taxas" in caplog.text


def test_importer_does_not_refresh_verification_of_same_hash(tmp_path):
    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_RATES,
        RawRetentionStore,
    )

    cache_dir = tmp_path / "rates"
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    _seed(cache_dir, "2026-10-30")
    _seed(cache_dir, "2026-10-29")
    importer = RateHistoryImporter(repo, cache_dir)
    assert importer.import_all() == {
        "2026-10-29": True,
        "2026-10-30": True,
    }
    store = RawRetentionStore(database)
    first = store.get(DOMAIN_RATES, "2026-10-30")
    assert first is not None
    store.record(
        DOMAIN_RATES,
        "2026-10-30",
        first.verified_hash,
        verified_at="2020-01-01T00:00:00+00:00",
    )
    importer.import_all()
    again = store.get(DOMAIN_RATES, "2026-10-30")
    assert again is not None
    assert again.verified_at == "2020-01-01T00:00:00+00:00"


def test_bridge_note_write_invalidates_signature_and_imports_pending(
    tmp_path,
):
    cache_dir = tmp_path / "rates"
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    _seed(cache_dir, "2026-10-29")
    _seed(cache_dir, "2026-10-30")
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)
    repo.replace_curve(
        "2026-10-30",
        _records(),
        source="GetList",
        fetched_at="2026-10-30T12:00:00+00:00",
    )
    DiskCache(cache_dir).record_verified("2026-10-30", repo)
    bridge.note_write()
    assert bridge.ensure_ready()
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    calls = []
    real_import = bridge.importer.import_all

    def counted():
        calls.append(1)
        return real_import()

    bridge.importer.import_all = counted
    assert bridge.ensure_ready()
    assert calls == []


def test_bridge_repeated_sync_locked_skips_import_and_signature_scan(
    tmp_path, monkeypatch
):
    import b3_selic_pre.infrastructure.persistence.rates_bridge as rb

    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    _seed(cache_dir, "2026-10-30")
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)
    signature_calls = []
    import_calls = []
    real_signature = rb._raw_signature

    def counted_signature(path):
        signature_calls.append(1)
        return real_signature(path)

    real_import = bridge.importer.import_all

    def counted_import():
        import_calls.append(1)
        return real_import()

    monkeypatch.setattr(rb, "_raw_signature", counted_signature)
    bridge.importer.import_all = counted_import
    assert bridge.sync_locked()
    assert import_calls == [1]
    assert bridge.sync_locked()
    assert bridge.sync_locked()
    assert import_calls == [1]
    assert len(signature_calls) == 1
    assert repo.read_dates() == ["2026-10-30"]


def test_bridge_signature_cache_avoids_full_scan_and_detects_changes(
    tmp_path, monkeypatch
):
    import b3_selic_pre.infrastructure.persistence.rates_bridge as rb

    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    _seed(cache_dir, "2026-10-30")
    bridge = RateHistoryBridge(repo, cache_dir=cache_dir)
    calls = []
    real = rb._raw_signature

    def counted(path):
        calls.append(1)
        return real(path)

    monkeypatch.setattr(rb, "_raw_signature", counted)
    assert bridge.ensure_ready()
    assert bridge.ensure_ready()
    assert calls == [1]
    _seed(cache_dir, "2026-10-31")
    assert bridge.ensure_ready()
    assert calls == [1, 1]
    assert repo.read_dates() == ["2026-10-30", "2026-10-31"]


def test_importer_skips_redundant_parse_when_hash_and_rows_match(
    tmp_path, monkeypatch
):
    import b3_selic_pre.infrastructure.persistence.rates_importer as ri

    cache_dir = tmp_path / "rates"
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    _seed(cache_dir, "2026-10-30")
    importer = RateHistoryImporter(repo, cache_dir)
    assert importer.import_all() == {"2026-10-30": True}
    parsed = []
    real = ri._load_entry

    def counted(path):
        parsed.append(path.name)
        return real(path)

    monkeypatch.setattr(ri, "_load_entry", counted)
    assert importer.import_all() == {}
    assert parsed == []
    _seed(cache_dir, "2026-10-31")
    assert importer.import_all() == {"2026-10-31": True}
    assert parsed == ["2026-10-31.json"]
