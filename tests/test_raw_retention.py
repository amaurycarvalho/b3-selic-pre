"""Testes unitários da política de retenção de caches brutos."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DEFAULT_TTL_DAYS,
    DOMAIN_CALENDAR,
    DOMAIN_M2,
    DOMAIN_RATES,
    LONG_TTL_DAYS,
    RawRetentionStore,
    file_sha256,
    ttl_days_for,
    ttl_expired,
)


def _store(tmp_path):
    return RawRetentionStore(Database(tmp_path / "retention.db"))


def test_ttl_defaults_and_long_domain_override():
    assert ttl_days_for(DOMAIN_RATES) == DEFAULT_TTL_DAYS == 30
    assert ttl_days_for(DOMAIN_M2) == LONG_TTL_DAYS == 90
    assert ttl_days_for(DOMAIN_CALENDAR) == 30
    assert ttl_days_for(DOMAIN_RATES, override=7) == 7


def test_ttl_expiration_boundary():
    verified = datetime(2026, 1, 1, tzinfo=UTC)
    assert ttl_expired(verified.isoformat(), 30, now=verified + timedelta(days=29)) is False
    assert ttl_expired(verified.isoformat(), 30, now=verified + timedelta(days=30)) is True
    assert ttl_expired("invalid", 30) is False


def test_record_and_read_verification(tmp_path):
    store = _store(tmp_path)
    store.record(DOMAIN_RATES, "2026-01-01", "abc")

    state = store.get(DOMAIN_RATES, "2026-01-01")
    assert state is not None
    assert state.verified_hash == "abc"
    assert state.verified_at


def test_get_read_only_does_not_create_database(tmp_path):
    store = _store(tmp_path)
    assert store.get(DOMAIN_RATES, "2026-01-01") is None
    assert not (tmp_path / "retention.db").exists()


def test_cleanup_removes_only_expired_verified_unchanged_file(tmp_path):
    store = _store(tmp_path)
    raw = tmp_path / "2026-01-01.json"
    raw.write_text('{"ok": true}', encoding="utf-8")
    digest = file_sha256(raw)
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.record(DOMAIN_RATES, "2026-01-01", digest, verified_at=old)

    assert store.cleanup_file(
        DOMAIN_RATES, "2026-01-01", raw
    ) is True
    assert not raw.exists()
    assert store.get(DOMAIN_RATES, "2026-01-01") is None


def test_cleanup_keeps_file_within_ttl(tmp_path):
    store = _store(tmp_path)
    raw = tmp_path / "2026-01-01.json"
    raw.write_text('{"ok": true}', encoding="utf-8")
    store.record(DOMAIN_RATES, "2026-01-01", file_sha256(raw))

    assert store.cleanup_file(DOMAIN_RATES, "2026-01-01", raw) is False
    assert raw.exists()


def test_cleanup_keeps_m2_within_long_ttl(tmp_path):
    store = _store(tmp_path)
    raw = tmp_path / "snapshot.json"
    raw.write_text('{"ok": true}', encoding="utf-8")
    mid = (datetime.now(UTC) - timedelta(days=60)).isoformat()
    store.record(DOMAIN_M2, "snapshot", file_sha256(raw), verified_at=mid)

    assert store.cleanup_file(DOMAIN_M2, "snapshot", raw) is False
    assert raw.exists()


def test_cleanup_skips_modified_file(tmp_path):
    store = _store(tmp_path)
    raw = tmp_path / "2026-01-01.json"
    raw.write_text('{"ok": true}', encoding="utf-8")
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.record(DOMAIN_RATES, "2026-01-01", file_sha256(raw), verified_at=old)
    raw.write_text('{"changed": true}', encoding="utf-8")

    assert store.cleanup_file(DOMAIN_RATES, "2026-01-01", raw) is False
    assert raw.exists()


def test_cleanup_skips_unverified_and_corrupted(tmp_path):
    store = _store(tmp_path)
    raw = tmp_path / "2026-01-01.json"
    raw.write_text("not json", encoding="utf-8")
    assert store.cleanup_file(DOMAIN_RATES, "2026-01-01", raw) is False
    assert raw.exists()

    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.record(DOMAIN_RATES, "2026-01-01", file_sha256(raw), verified_at=old)
    assert store.cleanup_file(
        DOMAIN_RATES,
        "2026-01-01",
        raw,
        validate=lambda path: path.read_text(encoding="utf-8").startswith("{"),
    ) is False
    assert raw.exists()


def test_cleanup_requires_matching_expected_hash(tmp_path):
    store = _store(tmp_path)
    raw = tmp_path / "2026-01-01.json"
    raw.write_text('{"ok": true}', encoding="utf-8")
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.record(DOMAIN_RATES, "2026-01-01", file_sha256(raw), verified_at=old)

    assert store.cleanup_file(
        DOMAIN_RATES,
        "2026-01-01",
        raw,
        expected_hash="other",
    ) is False
    assert raw.exists()


def test_cleanup_missing_file_returns_false(tmp_path):
    store = _store(tmp_path)
    path = Path(tmp_path / "missing.json")
    assert store.cleanup_file(DOMAIN_RATES, "x", path) is False
