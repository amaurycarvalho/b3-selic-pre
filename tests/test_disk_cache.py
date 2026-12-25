import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_RATES,
    RawRetentionStore,
    file_sha256,
)


class DiskCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache = DiskCache(cache_dir=str(self.tmpdir))
        self.records = [
            RateRecord(day252=1, day360=1, rate="14,65"),
            RateRecord(day252=365, day360=365, rate="14,50"),
        ]

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_get_miss_returns_none(self):
        result = self.cache.get("2099-01-01")
        self.assertIsNone(result)

    def test_put_and_get_hit_returns_records(self):
        self.cache.put("2026-06-17", self.records)
        result = self.cache.get("2026-06-17")
        self.assertEqual(result, self.records)

    def test_get_corrupted_json_is_miss_and_preserved(self):
        path = self.cache._cache_path("2026-06-17")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("not valid json", encoding="utf-8")
        result = self.cache.get("2026-06-17")
        self.assertIsNone(result)
        self.assertTrue(path.exists())

    def test_get_corrupted_legacy_records_is_miss_and_preserved(self):
        path = self.cache._cache_path("2026-06-17")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({    "cached_at": datetime.now(timezone.utc).isoformat(), "records": [{"bad": "data"}]}),
            encoding="utf-8",
        )
        result = self.cache.get("2026-06-17")
        self.assertIsNone(result)
        self.assertTrue(path.exists())

    def test_is_valid_no_ttl(self):
        self.assertTrue(self.cache._is_valid(datetime.now(timezone.utc).isoformat(), None))
        self.assertTrue(self.cache._is_valid("2020-01-01T00:00:00", None))
        self.assertTrue(self.cache._is_valid(datetime.now(timezone.utc).isoformat(), 0))

    def test_is_valid_with_ttl_not_expired(self):
        now = datetime.now(timezone.utc).isoformat()
        self.assertTrue(self.cache._is_valid(now, 30))

    def test_is_valid_with_ttl_expired(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        self.assertFalse(self.cache._is_valid(past, 30))

    def test_housekeeping_removes_only_verified_expired_files(self):
        old_date = "2026-01-01"
        recent_date = "2026-06-17"
        self.cache.put(old_date, self.records)
        self.cache.put(recent_date, self.records)
        database = Database(self.tmpdir / "db.sqlite")
        store = RawRetentionStore(database)
        old_path = self.cache._cache_path(old_date)
        recent_path = self.cache._cache_path(recent_date)
        store.record(
            DOMAIN_RATES,
            old_date,
            file_sha256(old_path),
            verified_at=(
                datetime.now(timezone.utc) - timedelta(days=400)
            ).isoformat(),
        )
        store.record(
            DOMAIN_RATES, recent_date, file_sha256(recent_path)
        )

        class _Repo:
            pass

        repo = _Repo()
        repo.database = database
        removed = self.cache.housekeeping(
            max_age_days=30, repository=repo
        )
        self.assertEqual(removed, [old_date])
        self.assertFalse(old_path.exists())
        self.assertTrue(recent_path.exists())

    def test_housekeeping_without_repository_preserves_files(self):
        old_date = (datetime.now(timezone.utc).date() - timedelta(days=400)).isoformat()
        self.cache.put(old_date, self.records)
        removed = self.cache.housekeeping(max_age_days=30)
        self.assertEqual(removed, [])
        self.assertTrue(self.cache._cache_path(old_date).exists())

    def test_get_with_expired_legacy_entry_is_miss_and_preserved(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        path = self.cache._cache_path("2026-06-17")
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "cached_at": past,
            "ttl_minutes": 30,
            "records": [{"day252": 1, "day360": 1, "rate": "14,65"}],
        }
        path.write_text(json.dumps(data), encoding="utf-8")
        result = self.cache.get("2026-06-17")
        self.assertIsNone(result)
        self.assertTrue(path.exists())


class DiskCacheIsExpiredTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_expired_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache = DiskCache(cache_dir=str(self.tmpdir))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_is_expired_fresh_stored_ttl_is_false(self):
        data = {"cached_at": datetime.now(timezone.utc).isoformat(), "ttl_minutes": 30}
        self.assertFalse(self.cache._is_expired(data, None))

    def test_is_expired_stored_ttl_without_cached_at_is_false(self):
        data = {"cached_at": None, "ttl_minutes": 30}
        self.assertFalse(self.cache._is_expired(data, None))

    def test_is_expired_old_stored_ttl_is_true(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        data = {"cached_at": past, "ttl_minutes": 30}
        self.assertTrue(self.cache._is_expired(data, None))

    def test_is_expired_fresh_data_with_arg_ttl_is_false(self):
        data = {"cached_at": datetime.now(timezone.utc).isoformat(), "ttl_minutes": None}
        self.assertFalse(self.cache._is_expired(data, 30))

    def test_is_expired_old_data_with_arg_ttl_is_true(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        data = {"cached_at": past, "ttl_minutes": None}
        self.assertTrue(self.cache._is_expired(data, 30))

    def test_get_with_arg_ttl_expires_when_no_stored_ttl(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        path = self.cache._cache_path("2026-06-17")
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "cached_at": past,
            "ttl_minutes": None,
            "records": [{"day252": 1, "day360": 1, "rate": "14,65"}],
        }
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNone(self.cache.get("2026-06-17", ttl_minutes=30))

    def test_is_valid_ttl_of_one_with_expired_timestamp(self):
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        self.assertFalse(self.cache._is_valid(past, 1))

    def test_is_valid_invalid_timestamp_returns_false(self):
        self.assertFalse(self.cache._is_valid("not-a-date", 30))

    def test_is_valid_equal_age_returns_false(self):
        fixed = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
        with mock.patch("b3_selic_pre.infrastructure.disk_cache.datetime") as mock_dt:
            mock_dt.now.return_value = fixed
            mock_dt.fromisoformat = datetime.fromisoformat
            mock_dt.timedelta = timedelta
            cached = (fixed - timedelta(minutes=30)).isoformat()
            self.assertFalse(self.cache._is_valid(cached, 30))

    def test_put_creates_nested_cache_dir(self):
        cache = DiskCache(cache_dir=str(self.tmpdir / "nested" / "deep"))
        records = [RateRecord(day252=1, day360=1, rate="14,65")]
        cache.put("2026-06-17", records)
        self.assertEqual(cache.get("2026-06-17"), records)

    def test_put_writes_cached_at_and_ttl_keys(self):
        self.cache.put("2026-06-17", self._records(), ttl_minutes=30)
        data = json.loads(
            self.cache._cache_path("2026-06-17").read_text(encoding="utf-8")
        )
        self.assertIn("cached_at", data)
        self.assertIn("ttl_minutes", data)
        self.assertEqual(data["ttl_minutes"], 30)

    def _records(self):
        return [RateRecord(day252=1, day360=1, rate="14,65")]

    def test_put_aware_cached_at_roundtrip_with_ttl(self):
        self.cache.put("2026-06-17", self._records(), ttl_minutes=30)
        self.assertEqual(self.cache.get("2026-06-17", ttl_minutes=30), self._records())

    def test_housekeeping_skips_invalid_filename_and_preserves_unverified(self):
        old_date = "2020-01-01"
        old_path = self.cache._cache_path(old_date)
        self.cache.put(old_date, self._records())
        invalid = self.cache._cache_path("notadate")
        invalid.parent.mkdir(parents=True, exist_ok=True)
        invalid.write_text("{}", encoding="utf-8")
        database = Database(self.tmpdir / "db.sqlite")

        class _Repo:
            pass

        repo = _Repo()
        repo.database = database
        removed = self.cache.housekeeping(max_age_days=30, repository=repo)
        self.assertEqual(removed, [])
        self.assertTrue(old_path.exists())
        self.assertTrue(invalid.exists())

    def test_housekeeping_respects_configurable_ttl(self):
        old_date = "2026-01-01"
        self.cache.put(old_date, self._records())
        path = self.cache._cache_path(old_date)
        database = Database(self.tmpdir / "db.sqlite")
        store = RawRetentionStore(database)
        store.record(
            DOMAIN_RATES,
            old_date,
            file_sha256(path),
            verified_at=(
                datetime.now(timezone.utc) - timedelta(days=60)
            ).isoformat(),
        )

        class _Repo:
            pass

        repo = _Repo()
        repo.database = database
        self.assertEqual(
            self.cache.housekeeping(
                max_age_days=90, repository=repo
            ),
            [],
        )
        self.assertTrue(path.exists())
        self.assertEqual(
            self.cache.housekeeping(
                max_age_days=30, repository=repo
            ),
            [old_date],
        )
        self.assertFalse(path.exists())

    def test_housekeeping_preserves_corrupted_verified_file(self):
        path = self.cache._cache_path("2026-01-01")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("not json", encoding="utf-8")
        database = Database(self.tmpdir / "db.sqlite")
        store = RawRetentionStore(database)
        store.record(
            DOMAIN_RATES,
            "2026-01-01",
            file_sha256(path),
            verified_at=(
                datetime.now(timezone.utc) - timedelta(days=60)
            ).isoformat(),
        )

        class _Repo:
            pass

        repo = _Repo()
        repo.database = database
        self.assertEqual(
            self.cache.housekeeping(
                max_age_days=30, repository=repo
            ),
            [],
        )
        self.assertTrue(path.exists())


def _write_valid_v2(cache_dir, date_str):
    cache = DiskCache(cache_dir)
    cache.put(
        date_str,
        [RateRecord(day252=1, day360=3, rate="13,65")],
        source="GetList",
    )
    return (Path(cache_dir) / f"{date_str}.json").read_bytes()


def test_housekeeping_backfills_pending_v2_and_keeps_new_imports(tmp_path):
    from b3_selic_pre.infrastructure.persistence.repositories import (
        SqliteRateRepository,
    )

    cache_dir = tmp_path / "rates"
    before = _write_valid_v2(cache_dir, "2026-10-29")
    _write_valid_v2(cache_dir, "2026-10-30")
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo
    )
    assert removed == []
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    assert (cache_dir / "2026-10-29.json").read_bytes() == before
    assert (cache_dir / "2026-10-30.json").exists()


def test_housekeeping_import_failure_logs_and_preserves_all_raw(
    tmp_path, caplog
):
    from b3_selic_pre.application.errors import PersistenceError

    cache_dir = tmp_path / "rates"
    _write_valid_v2(cache_dir, "2026-10-29")
    _write_valid_v2(cache_dir, "2026-10-30")
    database = Database(tmp_path / "db.sqlite")
    store = RawRetentionStore(database)
    old_path = cache_dir / "2026-10-29.json"
    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    store.record(DOMAIN_RATES, "2026-10-29", file_sha256(old_path), old)

    class _FailingRepo:
        def replace_curve(self, *args, **kwargs):
            raise PersistenceError("boom")

        def read_curve(self, date_str):
            return None

    repo = _FailingRepo()
    repo.database = database
    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo
    )
    assert removed == []
    assert old_path.exists()
    assert (cache_dir / "2026-10-30.json").exists()
    state = store.get(DOMAIN_RATES, "2026-10-29")
    assert state is not None
    assert state.verified_at == old
    assert "Falha ao importar o cache bruto de taxas" in caplog.text


@pytest.mark.legacy_migration
def test_housekeeping_migrates_legacy_and_preserves_invalid_entries(
    tmp_path,
):
    from b3_selic_pre.infrastructure.persistence.repositories import (
        SqliteRateRepository,
    )

    cache_dir = tmp_path / "rates"
    _write_valid_v2(cache_dir, "2026-10-30")
    legacy = cache_dir / "2026-10-29.json"
    legacy.write_text(
        json.dumps(
            {
                "cached_at": "2026-10-29T12:00:00+00:00",
                "ttl_minutes": None,
                "records": [
                    {"day252": 1, "day360": 1, "rate": "13,65"}
                ],
            }
        ),
        encoding="utf-8",
    )
    invalid = cache_dir / "2026-10-28.json"
    invalid.write_text("not json", encoding="utf-8")
    legacy_before = legacy.read_bytes()
    invalid_before = invalid.read_bytes()
    repo = SqliteRateRepository(Database(tmp_path / "db.sqlite"))
    removed = DiskCache(cache_dir).housekeeping(
        max_age_days=30, repository=repo
    )
    assert removed == []
    assert repo.read_dates() == ["2026-10-29", "2026-10-30"]
    assert repo.read_curve("2026-10-29").source == "LegacyCache"
    assert legacy.read_bytes() == legacy_before
    assert invalid.read_bytes() == invalid_before


def test_housekeeping_repeated_does_not_renew_verified_at(tmp_path):
    from b3_selic_pre.infrastructure.persistence.repositories import (
        SqliteRateRepository,
    )

    cache_dir = tmp_path / "rates"
    _write_valid_v2(cache_dir, "2026-10-30")
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    cache = DiskCache(cache_dir)
    assert cache.housekeeping(max_age_days=30, repository=repo) == []
    store = RawRetentionStore(database)
    state = store.get(DOMAIN_RATES, "2026-10-30")
    assert state is not None
    partial_old = (
        datetime.now(timezone.utc) - timedelta(days=10)
    ).isoformat()
    store.record(
        DOMAIN_RATES, "2026-10-30", state.verified_hash, partial_old
    )
    assert cache.housekeeping(max_age_days=30, repository=repo) == []
    again = store.get(DOMAIN_RATES, "2026-10-30")
    assert again is not None
    assert again.verified_at == partial_old
    assert (cache_dir / "2026-10-30.json").exists()


class DiskCacheEntryReadTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_entry_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache = DiskCache(cache_dir=str(self.tmpdir))
        self.records = [RateRecord(day252=1, day360=1, rate="14,65")]

    def tearDown(self):
        import shutil

        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _write_expired(self, date_str="2026-06-17"):
        path = self.cache._cache_path(date_str)
        path.parent.mkdir(parents=True, exist_ok=True)
        old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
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
                        {"day252": 1, "day360": 1, "rate": "14,65"}
                    ],
                }
            ),
            encoding="utf-8",
        )
        return path, old

    def test_get_entry_allow_expired_returns_metadata_without_removal(self):
        path, old = self._write_expired()
        entry = self.cache.get_entry(
            "2026-06-17", ttl_minutes=30, allow_expired=True
        )
        self.assertIsNotNone(entry)
        self.assertEqual(entry.records, self.records)
        self.assertEqual(entry.cached_at, old)
        self.assertEqual(entry.source, "GetList")
        self.assertEqual(entry.count, 1)
        self.assertTrue(path.exists())
        self.assertEqual(
            self.cache.get_entry("2026-06-17", ttl_minutes=30), None
        )
        self.assertTrue(path.exists())

    def test_get_entry_corrupt_and_incomplete_are_miss_without_mutation(self):
        corrupt = self.cache._cache_path("2026-06-16")
        corrupt.parent.mkdir(parents=True, exist_ok=True)
        corrupt.write_text("not json", encoding="utf-8")
        incomplete = self.cache._cache_path("2026-06-15")
        incomplete.write_text(
            json.dumps({"schema_version": 2, "complete": False}),
            encoding="utf-8",
        )
        before = (corrupt.read_bytes(), incomplete.read_bytes())
        self.assertIsNone(self.cache.get_entry("2026-06-16"))
        self.assertIsNone(self.cache.get_entry("2026-06-15"))
        self.assertEqual((corrupt.read_bytes(), incomplete.read_bytes()), before)

    def test_get_entry_default_keeps_ttl_semantics(self):
        self._write_expired()
        self.assertIsNone(self.cache.get_entry("2026-06-17", ttl_minutes=30))
        self.assertIsNone(self.cache.get("2026-06-17", ttl_minutes=30))


class CachedB3ClientTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_client_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache_patcher = mock.patch(
            "b3_selic_pre.infrastructure.cached_client.DiskCache",
            return_value=mock.Mock(spec=DiskCache),
        )
        self.mock_cache_cls = self.cache_patcher.start()
        self.mock_cache = self.mock_cache_cls.return_value
        self.mock_cache.get.return_value = None
        self.mock_cache._cache_path.return_value = self.tmpdir / "test.json"

        from b3_selic_pre.infrastructure.cached_client import CachedB3Client
        self.client = CachedB3Client(cache_dir=str(self.tmpdir))

    def tearDown(self):
        self.cache_patcher.stop()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_fetch_reference_rates_cache_hit(self):
        self.mock_cache.get.return_value = [
            RateRecord(day252=1, day360=1, rate="14,65"),
        ]
        with mock.patch("b3_selic_pre.infrastructure.cached_client.b3_client") as mock_b3:
            result = self.client.fetch_reference_rates("2026-06-17")
        self.assertEqual(len(result), 1)
        mock_b3.fetch_reference_rates.assert_not_called()

    def test_fetch_reference_rates_cache_miss_fetches(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ) as mock_fetch:
            result = self.client.fetch_reference_rates("2026-06-17")
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once_with("2026-06-17")

    def test_fetch_reference_rates_force_skips_cache(self):
        self.mock_cache.get.return_value = [
            RateRecord(day252=1, day360=1, rate="14,65"),
        ]
        expected = [RateRecord(day252=2, day360=2, rate="15,00")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ) as mock_fetch:
            result = self.client.fetch_reference_rates("2026-06-17", force=True)
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once()

    def test_fetch_rates_download_cache_hit(self):
        self.mock_cache.get.return_value = [
            RateRecord(day252=1, day360=1, rate="14,65"),
        ]
        with mock.patch("b3_selic_pre.infrastructure.cached_client.b3_client") as mock_b3:
            result = self.client.fetch_rates_download("2026-06-17")
        self.assertEqual(len(result), 1)
        mock_b3.fetch_rates_download.assert_not_called()

    def test_fetch_rates_download_cache_miss_fetches(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_download",
            return_value=expected,
        ) as mock_fetch:
            result = self.client.fetch_rates_download("2026-06-17")
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once_with("2026-06-17")

    def test_fetch_historical_rates_uses_per_date_cache(self):
        self.mock_cache.get.return_value = None
        date_records = {
            "2026-06-17": [RateRecord(day252=1, day360=1, rate="14,65")],
            "2026-06-10": [RateRecord(day252=1, day360=1, rate="14,50")],
        }

        def fake_download(date_str, **_kwargs):
            return date_records.get(date_str, [])

        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_download",
            side_effect=fake_download,
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            result = self.client.fetch_historical_rates("2026-06-17")
        self.assertIn("2026-06-17", result)

    def test_init_stores_defaults(self):
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client
        client = CachedB3Client()
        self.assertEqual(client._ttl_minutes, 360)
        self.assertEqual(client._max_age_days, 30)

    def test_init_passes_cache_dir_to_disk_cache(self):
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client
        self.mock_cache_cls.reset_mock()
        CachedB3Client(cache_dir="/custom/cache")
        self.mock_cache_cls.assert_called_once_with("/custom/cache")

    def test_fetch_from_api_uses_source_selection(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=(expected, "GetList"),
        ) as mock_fetch:
            result = self.client._fetch_from_api("2026-06-17", "2026-06-17")
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once_with(
            "2026-06-17", today="2026-06-17", page_size=100
        )

    def test_fetch_one_cache_hit_returns_cached(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        self.mock_cache.get.return_value = expected
        date_str, records, from_cache = self.client._fetch_one("2026-06-17", False, "2026-06-17")
        self.assertEqual(records, expected)
        self.assertTrue(from_cache)
        self.mock_cache.get.assert_called_once_with("2026-06-17", ttl_minutes=360)

    def test_fetch_one_past_date_uses_none_ttl(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        self.mock_cache.get.return_value = expected
        self.client._fetch_one("2026-06-10", False, "2026-06-17")
        self.mock_cache.get.assert_called_once_with("2026-06-10", ttl_minutes=None)

    def test_fetch_one_cache_miss_fetches_and_puts(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.CachedB3Client._fetch_from_api",
            return_value=expected,
        ) as mock_api:
            date_str, records, from_cache = self.client._fetch_one("2026-06-17", False, "2026-06-17")
        self.assertEqual(records, expected)
        self.assertFalse(from_cache)
        mock_api.assert_called_once_with("2026-06-17", "2026-06-17")
        self.mock_cache.put.assert_called_once_with(
            "2026-06-17",
            expected,
            ttl_minutes=360,
            complete=True,
            expected_count=len(expected),
            source="GetList",
        )

    def test_fetch_one_force_skips_cache(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.CachedB3Client._fetch_from_api",
            return_value=expected,
        ):
            self.client._fetch_one("2026-06-17", True, "2026-06-17")
        self.mock_cache.get.assert_not_called()

    def test_fetch_reference_rates_put_with_ttl_for_today(self):
        today = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = today
            self.client.fetch_reference_rates("2026-06-17")
        self.mock_cache.put.assert_called_once_with(
            "2026-06-17",
            expected,
            ttl_minutes=360,
            complete=True,
            expected_count=len(expected),
            source="GetList",
        )

    def test_fetch_reference_rates_put_without_ttl_for_past(self):
        today = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = today
            self.client.fetch_reference_rates("2026-06-10")
        self.mock_cache.put.assert_called_once_with(
            "2026-06-10",
            expected,
            ttl_minutes=None,
            complete=True,
            expected_count=len(expected),
            source="GetList",
        )

    def test_fetch_reference_rates_uses_utc_now(self):
        import b3_selic_pre.infrastructure.cached_client as cc
        real_datetime = cc.datetime
        calls = []

        class _FakeDatetime:
            @staticmethod
            def now(tz=None):
                calls.append(tz)
                return real_datetime.now(tz)

        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ), mock.patch.object(cc, "datetime", _FakeDatetime):
            self.client.fetch_reference_rates("2026-06-17")
        self.assertIn(timezone.utc, calls)

    def test_fetch_reference_rates_hit_calls_source_callback(self):
        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        messages = []
        with mock.patch("b3_selic_pre.infrastructure.cached_client.b3_client") as mock_b3:
            self.client.fetch_reference_rates("2026-06-17", source_callback=messages.append)
        self.assertEqual(messages, ["Cache (2026-06-17)"])
        mock_b3.fetch_reference_rates.assert_not_called()

    def test_fetch_reference_rates_miss_calls_source_callback(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        messages = []
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ):
            self.client.fetch_reference_rates("2026-06-17", source_callback=messages.append)
        self.assertEqual(messages, ["API B3"])

    def test_fetch_reference_rates_forwards_extra_kwargs(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=expected,
        ) as mock_fetch:
            self.client.fetch_reference_rates("2026-06-17", page_size=7)
        mock_fetch.assert_called_once_with("2026-06-17", page_size=7)

    def test_fetch_reference_rates_hit_passes_date_and_no_ttl(self):
        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch("b3_selic_pre.infrastructure.cached_client.b3_client") as mock_b3:
            self.client.fetch_reference_rates("2026-06-17")
        self.mock_cache.get.assert_called_once_with("2026-06-17", ttl_minutes=None)

    def test_fetch_rates_download_miss_puts_and_notifies(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        messages = []
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_download",
            return_value=expected,
        ):
            self.client.fetch_rates_download("2026-06-17", source_callback=messages.append)
        self.assertEqual(messages, ["Arquivo oficial B3"])
        self.mock_cache.put.assert_called_once_with(
            "2026-06-17",
            expected,
            ttl_minutes=None,
            complete=True,
            expected_count=len(expected),
            source="GetDownloadFile",
        )

    def test_fetch_rates_download_hit_notifies_cache(self):
        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        messages = []
        with mock.patch("b3_selic_pre.infrastructure.cached_client.b3_client") as mock_b3:
            self.client.fetch_rates_download("2026-06-17", source_callback=messages.append)
        self.assertEqual(messages, ["Cache (2026-06-17)"])
        mock_b3.fetch_rates_download.assert_not_called()

    def test_fetch_rates_download_hit_passes_date(self):
        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch("b3_selic_pre.infrastructure.cached_client.b3_client"):
            self.client.fetch_rates_download("2026-06-17")
        self.mock_cache.get.assert_called_once_with("2026-06-17", ttl_minutes=None)

    def test_notify_source_all_cached(self):
        messages = []
        self.client._notify_source(messages.append, 5, 5)
        self.assertEqual(messages, ["Cache (5 datas)"])

    def test_notify_source_partial(self):
        messages = []
        self.client._notify_source(messages.append, 3, 5)
        self.assertEqual(messages, ["Cache (3/5 datas) + B3"])

    def test_notify_source_one_cached(self):
        messages = []
        self.client._notify_source(messages.append, 1, 5)
        self.assertEqual(messages, ["Cache (1/5 datas) + B3"])

    def test_notify_source_none_cached(self):
        messages = []
        self.client._notify_source(messages.append, 0, 5)
        self.assertEqual(messages, ["Histórico B3"])

    def test_notify_source_no_callback(self):
        self.client._notify_source(None, 0, 5)
        self.client._notify_source(None, 5, 5)

    def test_fetch_historical_rates_all_cached_notifies(self):
        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        messages = []
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            result = self.client.fetch_historical_rates(
                "2026-06-17", source_callback=messages.append
            )
        self.assertEqual(len(result), 5)
        self.assertEqual(messages, ["Cache (5 datas)"])

    def test_fetch_historical_rates_none_cached_notifies_historico(self):
        self.mock_cache.get.return_value = None
        messages = []
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_download",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            result = self.client.fetch_historical_rates(
                "2026-06-17", source_callback=messages.append
            )
        self.assertEqual(len(result), 5)
        self.assertEqual(messages, ["Histórico B3"])

    def test_fetch_historical_rates_uses_utc_now(self):
        import b3_selic_pre.infrastructure.cached_client as cc
        real_datetime = cc.datetime
        calls = []

        class _FakeDatetime:
            @staticmethod
            def now(tz=None):
                calls.append(tz)
                return real_datetime.now(tz)

        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch.object(cc, "datetime", _FakeDatetime):
            self.client.fetch_historical_rates("2026-06-17")
        self.assertIn(timezone.utc, calls)

    def test_fetch_historical_rates_progress_callback(self):
        self.mock_cache.get.return_value = None
        progress = []
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_download",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            self.client.fetch_historical_rates(
                "2026-06-17",
                progress_callback=lambda done, total: progress.append((done, total)),
            )
        self.assertEqual(progress[-1], (5, 5))
        self.assertEqual(progress[0][1], 5)

    def test_fetch_historical_rates_forwards_force(self):
        self.mock_cache.get.return_value = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.CachedB3Client._fetch_one",
            return_value=("2026-06-17", [], False),
        ) as mock_fetch_one, mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            self.client.fetch_historical_rates("2026-06-17", force=True)
        for call in mock_fetch_one.call_args_list:
            self.assertTrue(call[0][1])

    def test_fetch_historical_rates_forwards_today(self):
        self.mock_cache.get.return_value = None
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.CachedB3Client._fetch_one",
            return_value=("2026-06-17", [], False),
        ) as mock_fetch_one, mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            self.client.fetch_historical_rates("2026-06-17")
        for call in mock_fetch_one.call_args_list:
            self.assertEqual(call[0][2], "2026-06-17")

    def test_fetch_historical_rates_housekeeping_called_with_max_age(self):
        self.mock_cache.get.return_value = None
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_download",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_reference_rates",
            return_value=[],
        ), mock.patch(
            "b3_selic_pre.infrastructure.cached_client.datetime",
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)
            self.client.fetch_historical_rates("2026-06-17")
        self.mock_cache.housekeeping.assert_called_with(
            max_age_days=30,
            repository=None,
            bridge=None,
            lock_path=None,
        )


class CLICacheIntegrationTest(unittest.TestCase):
    def test_main_with_no_cache_flag(self):
        records_arg = []

        def fake_cached_fetch(d, force=False, **kwargs):
            records_arg.append((d, force))
            return [RateRecord(day252=1, day360=1, rate="14.65")]

        with mock.patch(
            "b3_selic_pre.presentation.cli_commands.resolve_data",
            return_value="2026-06-17",
        ), mock.patch(
            "b3_selic_pre.presentation.cli.CachedB3Client",
        ) as mock_client_cls:
            mock_client = mock.Mock()
            mock_client.fetch_rates_for_date.side_effect = fake_cached_fetch
            mock_client_cls.return_value = mock_client
            with mock.patch(
                "b3_selic_pre.presentation.cli.Settings"
            ), mock.patch(
                "b3_selic_pre.presentation.cli.configure_logging",
                return_value=None,
            ), mock.patch(
                "b3_selic_pre.presentation.cli.install_exception_hooks"
            ), mock.patch(
                "b3_selic_pre.presentation.cli.log_invocation"
            ), mock.patch("b3_selic_pre.presentation.cli.print"):
                from b3_selic_pre.presentation.cli import main
                main(["consultar", "--data", "2026-06-17", "--no-cache"])
        self.assertEqual(len(records_arg), 1)
        self.assertEqual(records_arg[0][0], "2026-06-17")
        self.assertTrue(records_arg[0][1])


class DiskCacheIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_integrity_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache = DiskCache(cache_dir=str(self.tmpdir))
        self.records = [
            RateRecord(day252=1, day360=1, rate="14,65"),
            RateRecord(day252=365, day360=365, rate="14,50"),
        ]

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _payload(self, **overrides):
        data = {
            "schema_version": 2,
            "cached_at": datetime.now(timezone.utc).isoformat(),
            "ttl_minutes": None,
            "complete": True,
            "expected_count": 1,
            "source": "GetList",
            "records": [{"day252": 1, "day360": 1, "rate": "14,65"}],
        }
        data.update(overrides)
        return data

    def test_put_empty_does_not_create_file(self):
        self.cache.put("2026-06-17", [])
        self.assertFalse(self.cache._cache_path("2026-06-17").exists())

    def test_put_partial_does_not_create_file(self):
        self.cache.put("2026-06-17", self.records[:1], expected_count=2)
        self.assertFalse(self.cache._cache_path("2026-06-17").exists())

    def test_put_incomplete_does_not_create_file(self):
        self.cache.put("2026-06-17", self.records, complete=False)
        self.assertFalse(self.cache._cache_path("2026-06-17").exists())

    def test_put_payload_has_completeness_metadata(self):
        self.cache.put(
            "2026-06-17",
            self.records,
            expected_count=2,
            source="GetList",
        )
        data = json.loads(
            self.cache._cache_path("2026-06-17").read_text(encoding="utf-8")
        )
        self.assertEqual(data["schema_version"], 2)
        self.assertIs(data["complete"], True)
        self.assertEqual(data["expected_count"], 2)
        self.assertEqual(data["source"], "GetList")

    def test_get_empty_records_deletes(self):
        path = self.cache._cache_path("2026-06-17")
        path.write_text(
            json.dumps(self._payload(records=[], expected_count=0)),
            encoding="utf-8",
        )
        self.assertIsNone(self.cache.get("2026-06-17"))
        self.assertFalse(path.exists())

    def test_get_incomplete_entry_deletes(self):
        path = self.cache._cache_path("2026-06-17")
        path.write_text(
            json.dumps(self._payload(complete=False)),
            encoding="utf-8",
        )
        self.assertIsNone(self.cache.get("2026-06-17"))
        self.assertFalse(path.exists())

    def test_get_legacy_entry_is_miss_and_preserved(self):
        path = self.cache._cache_path("2026-06-17")
        path.write_text(
            json.dumps(
                {
                    "cached_at": datetime.now(timezone.utc).isoformat(),
                    "ttl_minutes": None,
                    "records": [{"day252": 1, "day360": 1, "rate": "14,65"}],
                }
            ),
            encoding="utf-8",
        )
        self.assertIsNone(self.cache.get("2026-06-17"))
        self.assertTrue(path.exists())

    def test_put_empty_does_not_overwrite_valid_entry(self):
        self.cache.put("2026-06-17", self.records)
        self.cache.put("2026-06-17", [])
        self.assertEqual(self.cache.get("2026-06-17"), self.records)

    def test_put_partial_does_not_overwrite_valid_entry(self):
        self.cache.put("2026-06-17", self.records)
        self.cache.put("2026-06-17", self.records[:1], expected_count=2)
        self.assertEqual(self.cache.get("2026-06-17"), self.records)


class CachedB3ClientSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_source_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache_patcher = mock.patch(
            "b3_selic_pre.infrastructure.cached_client.DiskCache",
            return_value=mock.Mock(spec=DiskCache),
        )
        self.mock_cache_cls = self.cache_patcher.start()
        self.mock_cache = self.mock_cache_cls.return_value
        self.mock_cache.get.return_value = None
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client
        self.client = CachedB3Client(cache_dir=str(self.tmpdir))

    def tearDown(self):
        self.cache_patcher.stop()
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_cache_hit_skips_source(self):
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        self.mock_cache.get.return_value = expected
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date"
        ) as mock_fetch:
            result = self.client.fetch_rates_for_date("2026-06-17")
        self.assertEqual(result, expected)
        mock_fetch.assert_not_called()

    def test_today_uses_source_selection_and_caches(self):
        today = datetime.now(timezone.utc).date().isoformat()
        expected = [RateRecord(day252=1, day360=1, rate="14,65")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=(expected, "GetList"),
        ) as mock_fetch:
            result = self.client.fetch_rates_for_date(today)
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once_with(today, today=today)
        self.mock_cache.put.assert_called_once_with(
            today,
            expected,
            ttl_minutes=360,
            complete=True,
            expected_count=len(expected),
            source="GetList",
        )

    def test_past_uses_source_selection_and_caches_without_ttl(self):
        today = datetime.now(timezone.utc).date().isoformat()
        expected = [RateRecord(day252=1, day360=1, rate="14,40")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=(expected, "GetDownloadFile"),
        ) as mock_fetch:
            result = self.client.fetch_rates_for_date("2026-06-10")
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once_with("2026-06-10", today=today)
        self.mock_cache.put.assert_called_once_with(
            "2026-06-10",
            expected,
            ttl_minutes=None,
            complete=True,
            expected_count=len(expected),
            source="GetDownloadFile",
        )

    def test_empty_result_is_not_cached(self):
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=([], "GetList"),
        ):
            result = self.client.fetch_rates_for_date("2026-06-17")
        self.assertEqual(result, [])
        self.mock_cache.put.assert_not_called()

    def test_force_empty_result_does_not_overwrite_cache(self):
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=([], "GetList"),
        ):
            self.client.fetch_rates_for_date("2026-06-17", force=True)
        self.mock_cache.put.assert_not_called()


class CurrentDateCacheIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_today_test__"
        self.tmpdir.mkdir(exist_ok=True)
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client
        self.client = CachedB3Client(cache_dir=str(self.tmpdir))
        self.today = datetime.now(timezone.utc).date().isoformat()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_today_getlist_result_is_cached_and_reused(self):
        expected = [RateRecord(day252=1, day360=3, rate="13,65")]
        messages = []
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=(expected, "GetList"),
        ) as mock_fetch:
            first = self.client.fetch_rates_for_date(
                self.today, source_callback=messages.append
            )
            second = self.client.fetch_rates_for_date(
                self.today, source_callback=messages.append
            )
        self.assertEqual(first, expected)
        self.assertEqual(second, expected)
        mock_fetch.assert_called_once()
        self.assertEqual(messages, ["API B3", f"Cache ({self.today})"])
        path = DiskCache(self.tmpdir)._cache_path(self.today)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 2)
        self.assertEqual(data["source"], "GetList")
        self.assertEqual(data["ttl_minutes"], 360)
        self.assertIs(data["complete"], True)

    def test_expired_today_cache_is_refetched(self):
        old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        path = DiskCache(self.tmpdir)._cache_path(self.today)
        path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "cached_at": old,
                    "ttl_minutes": 30,
                    "complete": True,
                    "expected_count": 1,
                    "source": "GetList",
                    "records": [{"day252": 1, "day360": 3, "rate": "13,65"}],
                }
            ),
            encoding="utf-8",
        )
        expected = [RateRecord(day252=2, day360=4, rate="13,70")]
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client.fetch_rates_for_date",
            return_value=(expected, "GetList"),
        ) as mock_fetch:
            result = self.client.fetch_rates_for_date(self.today)
        self.assertEqual(result, expected)
        mock_fetch.assert_called_once()


class DiskCacheReadOnlyTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cache_readonly_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache = DiskCache(cache_dir=str(self.tmpdir))
        self.records = [RateRecord(day252=1, day360=1, rate="14,65")]

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_corrupt_entry_is_miss_without_deletion(self):
        path = self.cache._cache_path("2026-06-17")
        path.write_text("not json", encoding="utf-8")
        self.assertIsNone(self.cache.get("2026-06-17", read_only=True))
        self.assertTrue(path.exists())

    def test_incomplete_entry_is_miss_without_deletion(self):
        path = self.cache._cache_path("2026-06-17")
        path.write_text(
            json.dumps({"schema_version": 2, "complete": False}),
            encoding="utf-8",
        )
        self.assertIsNone(self.cache.get("2026-06-17", read_only=True))
        self.assertTrue(path.exists())

    def test_expired_entry_is_miss_without_deletion(self):
        path = self.cache._cache_path("2026-06-17")
        old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "cached_at": old,
                    "ttl_minutes": 30,
                    "complete": True,
                    "expected_count": 1,
                    "records": [
                        {"day252": 1, "day360": 1, "rate": "14,65"}
                    ],
                }
            ),
            encoding="utf-8",
        )
        self.assertIsNone(self.cache.get("2026-06-17", read_only=True))
        self.assertTrue(path.exists())

    def test_read_only_miss_does_not_create_file(self):
        self.assertIsNone(self.cache.get("2026-06-17", read_only=True))
        self.assertFalse(self.cache._cache_path("2026-06-17").exists())

    def test_list_entries_and_last_cached_date(self):
        self.cache.put("2026-06-10", self.records)
        self.cache.put("2026-06-17", self.records)
        entries = self.cache.list_entries()
        self.assertEqual([entry.date for entry in entries], ["2026-06-10", "2026-06-17"])
        self.assertEqual(entries[0].count, 1)
        self.assertEqual(self.cache.last_cached_date(), "2026-06-17")

    def test_list_entries_skips_invalid_file(self):
        path = self.cache._cache_path("2026-06-17")
        path.write_text("not json", encoding="utf-8")
        self.assertEqual(self.cache.list_entries(), [])

    def test_atomic_put_leaves_no_temp_file(self):
        self.cache.put("2026-06-17", self.records)
        temp_files = list(self.tmpdir.glob("*.tmp"))
        self.assertEqual(temp_files, [])
        self.assertEqual(self.cache.get("2026-06-17"), self.records)


class CachedClientReadOnlyTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(__file__).parent / "__cached_client_readonly_test__"
        self.tmpdir.mkdir(exist_ok=True)
        self.cache = DiskCache(cache_dir=str(self.tmpdir))
        self.records = [RateRecord(day252=1, day360=1, rate="14,65")]
        self.cache.put("2026-06-10", self.records)
        self.cache.put("2026-06-17", self.records)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _snapshot(self):
        return {
            path.name: path.read_bytes()
            for path in sorted(self.tmpdir.iterdir())
        }

    def test_cached_rate_dates_and_read_rates_are_read_only(self):
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client

        client = CachedB3Client(cache_dir=str(self.tmpdir))
        before = self._snapshot()
        with mock.patch(
            "b3_selic_pre.infrastructure.cached_client.b3_client"
        ) as mock_b3:
            dates = client.cached_rate_dates()
            rates = client.read_cached_rates()
        self.assertEqual(dates, ["2026-06-10", "2026-06-17"])
        self.assertEqual(rates, {
            "2026-06-10": self.records,
            "2026-06-17": self.records,
        })
        self.assertEqual(self._snapshot(), before)
        for name in (
            "fetch_reference_rates",
            "fetch_rates_download",
            "fetch_rates_for_date",
        ):
            getattr(mock_b3, name).assert_not_called()

    def test_read_cached_rates_ignores_missing_and_does_not_create_file(self):
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client

        client = CachedB3Client(cache_dir=str(self.tmpdir))
        before = self._snapshot()
        rates = client.read_cached_rates(["2026-06-17", "2026-06-18"])
        self.assertEqual(rates, {"2026-06-17": self.records})
        self.assertEqual(self._snapshot(), before)

    def test_corrupt_entry_is_ignored_without_deletion(self):
        from b3_selic_pre.infrastructure.cached_client import CachedB3Client

        corrupt = self.tmpdir / "2026-06-18.json"
        corrupt.write_text("not json", encoding="utf-8")
        client = CachedB3Client(cache_dir=str(self.tmpdir))
        before = self._snapshot()
        self.assertEqual(
            client.cached_rate_dates(), ["2026-06-10", "2026-06-17"]
        )
        self.assertEqual(
            client.read_cached_rates(["2026-06-18"]),
            {},
        )
        self.assertEqual(self._snapshot(), before)
