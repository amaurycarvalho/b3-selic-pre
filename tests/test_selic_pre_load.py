"""Testes headless da política de carga e do presenter da aba SELIC Pré."""

from __future__ import annotations

import pytest

from b3_selic_pre.application.errors import (
    CommunicationError,
    PersistenceError,
)
from b3_selic_pre.application.selic_pre.load import (
    LoadStatus,
    SelicPreLoadResult,
    SelicPreLoadService,
)
from b3_selic_pre.application.selic_pre.ports import RateCurveSnapshot
from b3_selic_pre.application.use_cases import FutureQueryDateError
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.presentation.selic_pre_presenter import present_load_result

TODAY = "2026-06-17"
FETCHED_AT = "2026-06-17T09:30:00+00:00"


def _records(rate="13,65"):
    return [RateRecord(day252=1, day360=3, rate=rate)]


class FakeGateway:
    def __init__(
        self,
        *,
        snapshots=None,
        expired=(),
        cached_dates=(),
        fetch_records=None,
        fetch_error=None,
    ):
        self.snapshots = dict(snapshots or {})
        self.expired = set(expired)
        self.dates = list(cached_dates)
        self.fetch_records = fetch_records or []
        self.fetch_error = fetch_error
        self.fetch_calls = []
        self.source_values = []

    def local_curve_snapshot(self, date_str, *, allow_expired=False):
        data = self.snapshots.get(date_str)
        if data is None:
            return None
        if date_str in self.expired and not allow_expired:
            return None
        records, fetched_at = data
        return RateCurveSnapshot(
            reference_date=date_str,
            records=list(records),
            source="GetList",
            fetched_at=fetched_at,
        )

    def previous_cached_date(self, reference_date):
        candidates = [d for d in self.dates if d < reference_date]
        return max(candidates) if candidates else None

    def fetch_rates_for_date(self, date_str, force=False, source_callback=None, **kwargs):
        self.fetch_calls.append((date_str, force, kwargs))
        if self.fetch_error is not None:
            raise self.fetch_error
        source = "API B3"
        self.source_values.append(source)
        if source_callback is not None:
            source_callback(source)
        return list(self.fetch_records)


def _service(gateway, today=TODAY):
    return SelicPreLoadService(gateway, today=today)


class TestCacheFirstPastDates:
    def test_past_date_with_old_cache_is_cached_without_network(self):
        gateway = FakeGateway(
            snapshots={
                "2020-01-02": (_records("10,00"), "2020-01-02T10:00:00+00:00")
            }
        )
        result = _service(gateway).load("2020-01-02")
        assert result.status == LoadStatus.CACHED
        assert result.records == _records("10,00")
        assert result.source == "Cache (2020-01-02)"
        assert result.cache_timestamp == "2020-01-02T10:00:00+00:00"
        assert result.offline_fallback is False
        assert gateway.fetch_calls == []

    def test_past_date_without_cache_within_window_fetches(self):
        gateway = FakeGateway(fetch_records=_records("14,00"))
        result = _service(gateway).load("2026-06-10")
        assert result.status == LoadStatus.FETCHED
        assert result.records == _records("14,00")
        assert result.source == "API B3"
        assert gateway.fetch_calls[0][0] == "2026-06-10"
        assert gateway.fetch_calls[0][1] is False

    def test_past_date_without_cache_outside_window_does_not_fetch(self):
        gateway = FakeGateway(cached_dates=["2020-01-02"])
        result = _service(gateway).load("2025-01-02")
        assert result.status == LoadStatus.OLD_DATE
        assert result.records == []
        assert result.suggestion == "2020-01-02"
        assert gateway.fetch_calls == []

    def test_old_date_without_previous_cache_has_no_suggestion(self):
        gateway = FakeGateway(cached_dates=["2025-06-01"])
        result = _service(gateway).load("2025-01-02")
        assert result.status == LoadStatus.OLD_DATE
        assert result.suggestion is None
        assert gateway.fetch_calls == []


class TestTodayCachePolicy:
    def test_today_with_valid_cache_is_cached_without_network(self):
        gateway = FakeGateway(
            snapshots={TODAY: (_records("13,00"), FETCHED_AT)}
        )
        result = _service(gateway).load(TODAY)
        assert result.status == LoadStatus.CACHED
        assert result.records == _records("13,00")
        assert gateway.fetch_calls == []

    def test_today_with_expired_cache_fetches(self):
        gateway = FakeGateway(
            snapshots={TODAY: (_records("13,00"), FETCHED_AT)},
            expired={TODAY},
            fetch_records=_records("14,00"),
        )
        result = _service(gateway).load(TODAY)
        assert result.status == LoadStatus.FETCHED
        assert result.records == _records("14,00")
        assert len(gateway.fetch_calls) == 1
        assert gateway.fetch_calls[0][1] is False

    def test_today_without_cache_fetches(self):
        gateway = FakeGateway(fetch_records=_records("14,10"))
        result = _service(gateway).load(TODAY)
        assert result.status == LoadStatus.FETCHED
        assert len(gateway.fetch_calls) == 1


class TestCommunicationFallbacks:
    def test_today_with_expired_cache_returns_stale_fallback(self):
        gateway = FakeGateway(
            snapshots={TODAY: (_records("12,00"), FETCHED_AT)},
            expired={TODAY},
            fetch_error=CommunicationError("sem rede"),
        )
        result = _service(gateway).load(TODAY)
        assert result.status == LoadStatus.OFFLINE_STALE_CACHE
        assert result.records == _records("12,00")
        assert result.cache_timestamp == FETCHED_AT
        assert result.error == "sem rede"
        assert result.offline_fallback is True

    def test_past_date_offline_suggests_previous_cached_date(self):
        gateway = FakeGateway(
            cached_dates=["2020-01-02", "2026-06-10"],
            fetch_error=CommunicationError("sem rede"),
        )
        result = _service(gateway).load("2026-06-16")
        assert result.status == LoadStatus.OFFLINE_SUGGESTION
        assert result.suggestion == "2026-06-10"
        assert result.records == []
        assert result.offline_fallback is True

    def test_today_offline_without_cache_suggests_latest_previous_date(self):
        gateway = FakeGateway(
            cached_dates=["2020-01-02", "2026-06-10"],
            fetch_error=CommunicationError("sem rede"),
        )
        result = _service(gateway).load(TODAY)
        assert result.status == LoadStatus.OFFLINE_SUGGESTION
        assert result.suggestion == "2026-06-10"

    def test_offline_without_previous_cache_is_offline_only(self):
        gateway = FakeGateway(
            cached_dates=["2026-06-17"],
            fetch_error=CommunicationError("sem rede"),
        )
        result = _service(gateway).load("2026-06-10")
        assert result.status == LoadStatus.OFFLINE_ONLY
        assert result.suggestion is None
        assert result.error == "sem rede"
        assert result.offline_fallback is True

    def test_non_connection_error_is_not_converted_to_fallback(self):
        gateway = FakeGateway(
            snapshots={TODAY: (_records("12,00"), FETCHED_AT)},
            expired={TODAY},
            cached_dates=["2026-06-10"],
            fetch_error=PersistenceError("db down"),
        )
        with pytest.raises(PersistenceError, match="db down"):
            _service(gateway).load(TODAY)

    def test_future_or_invalid_date_is_rejected(self):
        gateway = FakeGateway()
        with pytest.raises(FutureQueryDateError):
            _service(gateway).load("2026-06-18")
        with pytest.raises(ValueError):
            _service(gateway).load("17/06/2026")


class TestPresenter:
    def test_cached_success_message_and_type(self):
        result = SelicPreLoadResult(
            status=LoadStatus.CACHED,
            reference_date="2026-06-17",
            records=_records(),
            source="Cache (2026-06-17)",
        )
        presented = present_load_result(result, timestamp="12:00:00")
        assert presented.msg_type == "success"
        assert "1 registro(s)" in presented.text
        assert "Cache (2026-06-17)" in presented.text
        assert "12:00:00" in presented.text

    def test_empty_fetch_is_info_message(self):
        result = SelicPreLoadResult(
            status=LoadStatus.FETCHED,
            reference_date="2026-06-17",
            records=[],
        )
        presented = present_load_result(result, timestamp="12:00:00")
        assert presented.msg_type == "info"
        assert "Nenhum registro" in presented.text

    def test_old_date_warning_includes_suggestion_when_present(self):
        plain = present_load_result(
            SelicPreLoadResult(
                status=LoadStatus.OLD_DATE, reference_date="2020-01-02"
            )
        )
        assert plain.msg_type == "warning"
        assert "Data muito antiga" in plain.text
        assert "Sugestão" not in plain.text

        suggested = present_load_result(
            SelicPreLoadResult(
                status=LoadStatus.OLD_DATE,
                reference_date="2020-01-02",
                suggestion="2019-12-30",
            )
        )
        assert suggested.msg_type == "warning"
        assert "Data muito antiga" in suggested.text
        assert "2019-12-30" in suggested.text

    def test_stale_cache_error_includes_error_cache_date_time_and_lag(self):
        result = SelicPreLoadResult(
            status=LoadStatus.OFFLINE_STALE_CACHE,
            reference_date="2026-06-17",
            records=_records(),
            cache_timestamp="2026-06-17T09:30:15+00:00",
            error="sem rede",
            offline_fallback=True,
        )
        presented = present_load_result(result)
        assert presented.msg_type == "error"
        assert "Erro de conexão: sem rede" in presented.text
        assert "cache existente" in presented.text
        assert "2026-06-17" in presented.text
        assert "09:30:15" in presented.text
        assert "defasagem" in presented.text

    def test_stale_cache_without_timestamp_still_uses_reference_date(self):
        result = SelicPreLoadResult(
            status=LoadStatus.OFFLINE_STALE_CACHE,
            reference_date="2026-06-17",
            records=_records(),
            cache_timestamp=None,
            error="sem rede",
        )
        presented = present_load_result(result)
        assert "2026-06-17" in presented.text
        assert "defasagem" in presented.text

    def test_offline_suggestion_and_only_messages(self):
        suggested = present_load_result(
            SelicPreLoadResult(
                status=LoadStatus.OFFLINE_SUGGESTION,
                reference_date=TODAY,
                suggestion="2026-06-10",
                error="sem rede",
            )
        )
        assert suggested.msg_type == "error"
        assert "Erro de conexão: sem rede" in suggested.text
        assert "2026-06-10" in suggested.text
        assert "Sugestão" in suggested.text

        only = present_load_result(
            SelicPreLoadResult(
                status=LoadStatus.OFFLINE_ONLY,
                reference_date=TODAY,
                error="sem rede",
            )
        )
        assert only.msg_type == "error"
        assert only.text == "Erro de conexão: sem rede."
