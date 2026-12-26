"""Testes de contrato da migração legada de taxas (v1) e auditoria."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migration_audit import (
    MigrationAuditStore,
)
from b3_selic_pre.infrastructure.persistence.migration_report import (
    build_migration_report,
)
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    RateHistoryImporter,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_RATES,
    RawRetentionStore,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRateRepository,
)

pytestmark = pytest.mark.legacy_migration

CACHED_AT = "2026-10-29T12:00:00+00:00"


def _repo(tmp_path):
    return SqliteRateRepository(Database(tmp_path / "db.sqlite"))


def _write(cache_dir, date_str, payload):
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{date_str}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _legacy(records=None, **overrides):
    data = {
        "cached_at": CACHED_AT,
        "ttl_minutes": None,
        "records": (
            [{"day252": 1, "day360": 3, "rate": " 13,65\r"}]
            if records is None
            else records
        ),
    }
    data.update(overrides)
    return data


def _snapshot(root):
    return {
        path.relative_to(root): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.name != "db.sqlite"
    }


def test_valid_legacy_v1_is_imported_normalized_and_preserved(tmp_path):
    cache_dir = tmp_path / "rates"
    path = _write(
        cache_dir,
        "2026-10-29",
        _legacy(
            [
                {"day252": 1, "day360": 3, "rate": " 13,65\r"},
                {"day252": 2, "day360": 4, "rate": "14,40 "},
            ],
            version=2,
        ),
    )
    before = _snapshot(tmp_path)
    repo = _repo(tmp_path)
    importer = RateHistoryImporter(repo, cache_dir)

    assert importer.import_all() == {"2026-10-29": True}

    loaded = repo.read_curve("2026-10-29")
    assert loaded is not None
    assert loaded.source == "LegacyCache"
    assert loaded.fetched_at == CACHED_AT
    assert loaded.records == [
        RateRecord(day252=1, day360=3, rate="13,65"),
        RateRecord(day252=2, day360=4, rate="14,40"),
    ]
    assert path.exists()
    assert _snapshot(tmp_path) == before
    audit = MigrationAuditStore(repo.database).read("rates")
    assert [(item.key, item.status) for item in audit] == [
        ("2026-10-29", "imported")
    ]
    assert "legado" in audit[0].reason


def test_malformed_legacy_is_miss_preserved_and_audited(tmp_path):
    cache_dir = tmp_path / "rates"
    malformed = _write(cache_dir, "2026-10-28", _legacy(records=[]))
    invalid = _write(
        cache_dir,
        "2026-10-27",
        _legacy(records=[{"day252": 1, "day360": 1, "rate": "x"}]),
    )
    repo = _repo(tmp_path)
    importer = RateHistoryImporter(repo, cache_dir)

    assert importer.import_all() == {}
    assert repo.read_dates() == []
    assert malformed.exists() and invalid.exists()
    audit = MigrationAuditStore(repo.database).read("rates")
    assert {item.status for item in audit} == {"preserved_invalid"}
    assert all(item.reason for item in audit)


def test_conflict_preserves_sqlite_and_raw_file(tmp_path):
    cache_dir = tmp_path / "rates"
    repo = _repo(tmp_path)
    repo.replace_curve(
        "2026-10-29",
        [RateRecord(day252=1, day360=3, rate="12,00")],
        source="GetDownloadFile",
        fetched_at="2026-10-29T10:00:00+00:00",
    )
    path = _write(cache_dir, "2026-10-29", _legacy())

    assert RateHistoryImporter(repo, cache_dir).import_all() == {}

    loaded = repo.read_curve("2026-10-29")
    assert loaded is not None
    assert loaded.records == [RateRecord(1, 3, "12,00")]
    assert loaded.source == "GetDownloadFile"
    assert path.exists()
    audit = MigrationAuditStore(repo.database).read("rates")
    assert [(item.key, item.status) for item in audit] == [
        ("2026-10-29", "conflict")
    ]
    assert "SQLite preservado" in audit[0].reason


def test_repeated_import_is_idempotent_and_keeps_verification(tmp_path):
    cache_dir = tmp_path / "rates"
    _write(cache_dir, "2026-10-29", _legacy())
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    importer = RateHistoryImporter(repo, cache_dir)
    assert importer.import_all() == {"2026-10-29": True}
    store = RawRetentionStore(database)
    state = store.get(DOMAIN_RATES, "2026-10-29")
    assert state is not None
    store.record(
        DOMAIN_RATES,
        "2026-10-29",
        state.verified_hash,
        verified_at="2020-01-01T00:00:00+00:00",
    )

    assert importer.import_all() == {}
    assert repo.read_dates() == ["2026-10-29"]
    again = store.get(DOMAIN_RATES, "2026-10-29")
    assert again is not None
    assert again.verified_at == "2020-01-01T00:00:00+00:00"
    audit = MigrationAuditStore(database).read("rates")
    assert [(item.key, item.status) for item in audit] == [
        ("2026-10-29", "already_present")
    ]


def test_v2_entry_prevails_and_uses_declared_source(tmp_path):
    cache_dir = tmp_path / "rates"
    _write(
        cache_dir,
        "2026-10-30",
        {
            "schema_version": 2,
            "cached_at": "2026-10-30T12:00:00+00:00",
            "ttl_minutes": 30,
            "complete": True,
            "expected_count": 1,
            "source": "GetList",
            "records": [{"day252": 1, "day360": 3, "rate": "13,65"}],
        },
    )
    repo = _repo(tmp_path)
    RateHistoryImporter(repo, cache_dir).import_all()

    loaded = repo.read_curve("2026-10-30")
    assert loaded is not None
    assert loaded.source == "GetList"
    assert loaded.ttl_minutes == 30


def test_persistence_failure_preserves_raw_and_reports_reason(tmp_path):
    cache_dir = tmp_path / "rates"
    path = _write(cache_dir, "2026-10-29", _legacy())
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    importer = RateHistoryImporter(repo, cache_dir)

    original = repo.replace_curve

    def fail(*args, **kwargs):
        raise PersistenceError("disco cheio")

    repo.replace_curve = fail
    with pytest.raises(PersistenceError):
        importer.import_all()
    repo.replace_curve = original

    assert path.exists()
    assert repo.read_dates() == []
    audit = MigrationAuditStore(database).read("rates")
    assert [(item.key, item.status) for item in audit] == [
        ("2026-10-29", "failed")
    ]
    assert "persistência" in audit[0].reason


def test_audit_report_is_read_only_and_explains_each_case(tmp_path):
    cache_dir = tmp_path / "rates"
    _write(cache_dir, "2026-10-30", _legacy())
    _write(cache_dir, "2026-10-29", _legacy(records=[]))
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    RateHistoryImporter(repo, cache_dir).import_all()
    tables_before = MigrationAuditStore(database).read("rates")
    files_before = _snapshot(tmp_path)

    report = build_migration_report(database, cache_root=tmp_path)
    report_again = build_migration_report(database, cache_root=tmp_path)

    assert files_before == _snapshot(tmp_path)
    assert tables_before == MigrationAuditStore(database).read("rates")
    rates = report["domains"]["rates"]
    states = {item["key"]: item for item in rates["entries"]}
    assert states["2026-10-29"]["state"] == "preserved_invalid"
    assert states["2026-10-29"]["reason"]
    assert states["2026-10-30"]["state"] == "imported"
    assert states["2026-10-30"]["present_in_sqlite"] is True
    assert rates["totals"]["imported"] == 1
    assert rates["totals"]["invalid"] == 1
    assert report["readonly"] is True
    assert report_again["domains"]["rates"]["totals"] == rates["totals"]
