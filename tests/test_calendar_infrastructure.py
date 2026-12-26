"""Testes da fonte ANBIMA, do cache e do housekeeping de feriados."""

from __future__ import annotations

import json
import threading
import urllib.error
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from b3_selic_pre.application.calendar.config import CalendarConfig
from b3_selic_pre.application.calendar.ports import (
    HolidaySourceError,
    HolidayYearUnavailable,
    YearHolidays,
)
from b3_selic_pre.domain.calendar import Holiday
from b3_selic_pre.infrastructure.calendar.source import (
    AnbimaHolidaySource,
    normalize_text,
    source_url,
)


class FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


def _page(rows):
    body = "".join(
        f"<tr><td>{day}</td><td>{weekday}</td><td>{name}</td></tr>"
        for day, weekday, name in rows
    )
    return f"<html><table><tr><td>Data</td><td>Dia</td><td>Feriado</td></tr>{body}</table></html>".encode("iso-8859-1")


FIXTURES = {
    2024: [
        ("1/1/24", "Segunda-feira", "Confraternização Universal"),
        ("12/2/24", "Segunda-feira", "Carnaval"),
        ("13/2/24", "Terça-feira", "Carnaval"),
        ("15/11/24", "Sexta-feira", "Proclamação da República"),
        ("25/12/24", "Quarta-feira", "Natal"),
    ],
    2025: [
        ("1/1/25", "Quarta-feira", "Confraternização Universal"),
        ("3/3/25", "Segunda-feira", "Carnaval"),
        ("4/3/25", "Terça-feira", "Carnaval"),
        ("18/4/25", "Sexta-feira", "Paixão de Cristo"),
        ("25/12/25", "Quinta-feira", "Natal"),
    ],
    2026: [
        ("1/1/26", "Quinta-feira", "Confraternização Universal"),
        ("16/2/26", "Segunda-feira", "Carnaval"),
        ("17/2/26", "Terça-feira", "Carnaval"),
        ("3/4/26", "Sexta-feira", "Sexta-feira Santa"),
        ("25/12/26", "Sexta-feira", "Natal"),
    ],
}


def _source(year, rows=None):
    body = _page(rows if rows is not None else FIXTURES[year])
    return AnbimaHolidaySource(opener=lambda *a, **k: FakeResponse(body))


def test_source_url_contains_year():
    assert source_url(2026).endswith("/feriados/fer_nacionais/2026.asp")


def test_normalize_text_removes_accents_entities_and_tags():
    assert normalize_text("<b>Confraterniza&ccedil;&atilde;o</b>") == (
        "Confraternizacao"
    )


@pytest.mark.parametrize("year", [2024, 2025, 2026])
def test_source_normalizes_fixture(year):
    data = _source(year).fetch_year(year)

    assert data.year == year
    assert data.source == "ANBIMA"
    assert data.source_url.endswith(f"{year}.asp")
    assert data.fetched_at
    assert all(holiday.date.year == year for holiday in data.holidays)


def test_source_normalizes_short_date():
    data = _source(2026, [("1/1/26", "Quinta-feira", "Confraternização")]).fetch_year(2026)
    assert data.holidays[0].date == date(2026, 1, 1)


def test_source_adds_b3_recess_complement():
    data = _source(2026).fetch_year(2026)
    names = {holiday.date: holiday.name for holiday in data.holidays}
    assert names[date(2026, 12, 24)] == "Vespera de Natal"
    assert names[date(2026, 12, 31)] == "Vespera de Ano-Novo"


def test_source_rejects_weekday_divergence():
    with pytest.raises(HolidaySourceError):
        _source(2026, [("1/1/26", "Segunda-feira", "Errado")]).fetch_year(2026)


def test_source_rejects_unexpected_page():
    with pytest.raises(HolidaySourceError):
        AnbimaHolidaySource(
            opener=lambda *a, **k: FakeResponse(b"sem tabela")
        ).fetch_year(2026)


def test_source_rejects_invalid_html():
    with pytest.raises(HolidaySourceError):
        _source(2026, [("invalida", "Quinta-feira", "X")]).fetch_year(2026)


def test_source_classifies_404_as_unavailable():
    def _raise(*args, **kwargs):
        raise urllib.error.HTTPError("url", 404, "not found", {}, None)

    with pytest.raises(HolidayYearUnavailable):
        AnbimaHolidaySource(opener=_raise).fetch_year(2099)


def test_source_classifies_timeout_as_source_failure():
    def _raise(*args, **kwargs):
        raise TimeoutError("timed out")

    with pytest.raises(HolidaySourceError):
        AnbimaHolidaySource(opener=_raise).fetch_year(2026)


def _repo(tmp_path, config=None):
    from b3_selic_pre.infrastructure.persistence.database import Database
    from b3_selic_pre.infrastructure.persistence.repositories.calendar_repository import (
        SqliteHolidayRepository,
    )

    return SqliteHolidayRepository(
        Database(tmp_path / "calendar.db"),
        config or CalendarConfig(),
        legacy_dir=tmp_path / "holidays",
        lock_path=tmp_path / "locks" / "calendar.lock",
    )


def _year(year, days, published=True):
    return YearHolidays(
        year=year,
        holidays=tuple(Holiday(day, "Feriado") for day in days),
        fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
        published=published,
    )


def test_repository_roundtrip_and_read_only(tmp_path):
    repo = _repo(tmp_path)
    repo.write(_year(2026, [date(2026, 1, 1)]))

    data = repo.read(2026)
    assert data is not None
    assert data.holidays[0].date == date(2026, 1, 1)
    assert repo.years() == [2026]
    before = (tmp_path / "calendar.db").stat().st_mtime_ns
    assert repo.read(2026) is not None
    assert repo.read(2026) is not None
    assert (tmp_path / "calendar.db").stat().st_mtime_ns == before


def test_repository_preserves_categories_and_metadata(tmp_path):
    repo = _repo(tmp_path)
    repo.write(
        YearHolidays(
            year=2026,
            holidays=(
                Holiday(date(2026, 1, 1), "Confraternizacao", "ANBIMA"),
                Holiday(date(2026, 12, 24), "Vespera", "B3"),
            ),
            source="ANBIMA",
            source_url="https://example/2026",
            fetched_at="2026-10-30T12:00:00+00:00",
        )
    )

    data = repo.read(2026)
    assert data is not None
    assert data.source_url == "https://example/2026"
    assert [(item.date, item.category) for item in data.holidays] == [
        (date(2026, 1, 1), "ANBIMA"),
        (date(2026, 12, 24), "B3"),
    ]


def test_repository_reports_corrupted_database(tmp_path):
    from b3_selic_pre.application.errors import PersistenceCorruptionError

    repo = _repo(tmp_path)
    (tmp_path / "calendar.db").write_bytes(b"nao e banco")

    with pytest.raises(PersistenceCorruptionError):
        repo.read(2026)


def test_fresh_cache_and_expired_current_year(tmp_path):
    repo = _repo(
        tmp_path, CalendarConfig(ttl_corrente_segundos=3600)
    )
    repo.write(_year(2026, [date(2026, 1, 1)]))
    now = datetime(2026, 10, 30, 12, tzinfo=UTC)
    stored = repo.read(2026)
    assert stored is not None
    repo.write(
        YearHolidays(
            year=2026,
            holidays=stored.holidays,
            fetched_at="2026-10-30T12:00:00+00:00",
        )
    )

    assert repo.is_fresh(2026, now) is True
    assert repo.is_fresh(2026, now + timedelta(hours=2)) is False


def test_past_year_is_immutable(tmp_path):
    repo = _repo(tmp_path)
    repo.write(_year(2025, [date(2025, 1, 1)]))

    assert repo.is_fresh(2025, datetime(2027, 1, 1, tzinfo=UTC)) is True


def test_negative_cache_uses_short_ttl(tmp_path):
    repo = _repo(tmp_path, CalendarConfig(ttl_negativo_segundos=60))
    repo.write(
        YearHolidays(
            year=2099,
            holidays=(),
            published=False,
            fetched_at="2026-10-30T12:00:00+00:00",
        )
    )
    now = datetime(2026, 10, 30, 12, tzinfo=UTC)

    assert repo.is_fresh(2099, now) is True
    assert repo.is_fresh(2099, now + timedelta(minutes=2)) is False


def test_concurrent_writes_leave_valid_year(tmp_path):
    repo = _repo(tmp_path)
    errors = []

    def _write(day):
        try:
            repo.write(_year(2026, [date(2026, 1, day)]))
        except Exception as exc:  # pragma: no cover - surfaced by the assert
            errors.append(exc)

    threads = [
        threading.Thread(target=_write, args=(day,)) for day in range(1, 6)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    data = repo.read(2026)
    assert data is not None
    assert len(data.holidays) == 1


def test_housekeeping_removes_old_and_keeps_window(tmp_path):
    repo = _repo(tmp_path)
    for year in (2021, 2023, 2024, 2025, 2026, 2027, 2029):
        repo.write(_year(year, [date(year, 1, 1)]))

    repo.housekeeping(2026)

    assert repo.read(2021) is None
    assert repo.read(2029) is None
    assert repo.years() == [2023, 2024, 2025, 2026, 2027]


def test_housekeeping_never_removes_reference_year(tmp_path):
    repo = _repo(tmp_path)
    repo.write(_year(2026, [date(2026, 1, 1)]))

    repo.housekeeping(2030)

    assert repo.read(2026) is None
    assert repo.years() == []


def test_housekeeping_without_database_is_noop(tmp_path):
    repo = _repo(tmp_path)
    repo.housekeeping(2026)
    assert not (tmp_path / "calendar.db").exists()


def _legacy_file(tmp_path, year, payload):
    directory = tmp_path / "holidays"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{year}.json"
    target.write_text(json.dumps(payload), encoding="utf-8")
    return target


def _legacy_payload(year, holidays):
    return {
        "schema_version": 1,
        "year": year,
        "source": "ANBIMA",
        "source_url": f"https://example/{year}",
        "fetched_at": "2026-10-30T12:00:00+00:00",
        "ttl_seconds": None,
        "published": True,
        "holidays": holidays,
    }


@pytest.mark.legacy_migration
def test_legacy_import_valid_year_and_b3_category(tmp_path):
    target = _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025,
            [
                {"date": "2025-12-25", "name": "Natal"},
                {"date": "2025-12-24", "name": "Vespera de Natal"},
            ],
        ),
    )
    original = target.read_bytes()
    repo = _repo(tmp_path)

    assert repo.import_legacy_year(2025) is True
    data = repo.read(2025)
    assert data is not None
    categories = {item.date: item.category for item in data.holidays}
    assert categories[date(2025, 12, 25)] == "ANBIMA"
    assert categories[date(2025, 12, 24)] == "B3"
    assert target.read_bytes() == original


@pytest.mark.legacy_migration
def test_legacy_import_ignores_invalid_and_unknown_schema(tmp_path):
    invalid = tmp_path / "holidays" / "2024.json"
    invalid.parent.mkdir(parents=True)
    invalid.write_text("{invalido", encoding="utf-8")
    _legacy_file(
        tmp_path,
        2023,
        {"schema_version": 99, "year": 2023, "holidays": []},
    )
    repo = _repo(tmp_path)

    assert repo.import_legacy_year(2024) is False
    assert repo.import_legacy_year(2023) is False
    assert repo.read(2024) is None
    assert repo.read(2023) is None


@pytest.mark.legacy_migration
def test_legacy_import_does_not_overwrite_existing_year(tmp_path):
    repo = _repo(tmp_path)
    repo.write(_year(2025, [date(2025, 1, 1)]))
    _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )

    assert repo.import_legacy_year(2025) is False
    data = repo.read(2025)
    assert data is not None
    assert [item.date for item in data.holidays] == [date(2025, 1, 1)]


def test_legacy_import_does_not_modify_database_on_read(tmp_path):
    _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )
    repo = _repo(tmp_path)

    assert repo.read(2025) is None
    assert not (tmp_path / "calendar.db").exists()


def _backdate_calendar_state(tmp_path, year, days=31):
    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_CALENDAR,
        RawRetentionStore,
    )
    from b3_selic_pre.infrastructure.persistence.database import Database

    store = RawRetentionStore(
        Database(tmp_path / "calendar.db")
    )
    state = store.get(DOMAIN_CALENDAR, str(year))
    assert state is not None
    old = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    store.record(DOMAIN_CALENDAR, str(year), state.verified_hash, old)
    return store


@pytest.mark.legacy_migration
def test_legacy_raw_removed_only_after_verified_ttl_and_under_housekeeping(
    tmp_path,
):
    target = _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )
    repo = _repo(tmp_path)
    assert repo.import_legacy_year(2025) is True
    _backdate_calendar_state(tmp_path, 2025)

    assert repo.read(2025) is not None
    assert repo.years() == [2025]
    assert target.exists()

    repo.housekeeping(2025)

    assert not target.exists()
    data = repo.read(2025)
    assert data is not None
    assert [item.date for item in data.holidays] == [date(2025, 12, 25)]


@pytest.mark.legacy_migration
def test_legacy_raw_within_ttl_is_preserved(tmp_path):
    target = _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )
    repo = _repo(tmp_path)
    assert repo.import_legacy_year(2025) is True

    assert repo.cleanup_legacy_files() == []
    assert target.exists()


@pytest.mark.legacy_migration
def test_legacy_raw_unverified_or_corrupt_is_preserved(tmp_path):
    valid = _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )
    corrupt = _legacy_file(tmp_path, 2024, {"invalid": True})
    repo = _repo(tmp_path)

    assert repo.cleanup_legacy_files() == []
    assert valid.exists()
    assert corrupt.exists()

    assert repo.import_legacy_year(2024) is False
    _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )
    assert repo.import_legacy_year(2025) is True
    _backdate_calendar_state(tmp_path, 2025)
    corrupt.write_text("{invalido", encoding="utf-8")
    repo.housekeeping(2025)
    assert not valid.exists()
    assert corrupt.exists()


@pytest.mark.legacy_migration
def test_legacy_raw_modified_after_verification_is_preserved(tmp_path):
    target = _legacy_file(
        tmp_path,
        2025,
        _legacy_payload(
            2025, [{"date": "2025-12-25", "name": "Natal"}]
        ),
    )
    repo = _repo(tmp_path)
    assert repo.import_legacy_year(2025) is True
    _backdate_calendar_state(tmp_path, 2025)
    modified = _legacy_payload(
        2025,
        [
            {"date": "2025-12-25", "name": "Natal"},
            {"date": "2025-12-24", "name": "Vespera"},
        ],
    )
    target.write_text(json.dumps(modified), encoding="utf-8")

    assert repo.cleanup_legacy_files() == []
    assert target.exists()
