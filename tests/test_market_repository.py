"""Testes do schema de mercado, repositório SQLite e Focus."""

from __future__ import annotations

import concurrent.futures
import sqlite3
from decimal import Decimal

import pytest

from b3_selic_pre.application.errors import (
    PersistenceError,
    PersistenceValidationError,
)
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketImportState,
    MarketObservation,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    DEFAULT_MIGRATIONS,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteMarketRepository,
)


def _db(tmp_path):
    return Database(tmp_path / "market.db")


def _repo(tmp_path):
    return SqliteMarketRepository(_db(tmp_path))


def _obs(
    series="usd_brl",
    day="2026-10-30",
    source="bcb_sgs_1",
    value="5.4321",
    unit="BRL/USD",
    method="oficial",
    fetched="2026-10-30T12:00:00+00:00",
):
    return MarketObservation(
        series, day, source, Decimal(value), unit, method, fetched
    )


def _focus(
    year=2027,
    publication="2026-10-30",
    statistic="mediana",
    value="5.5",
    indicator="Câmbio",
    fetched="2026-10-30T12:00:00+00:00",
):
    return FocusExpectationRecord(
        indicator,
        year,
        publication,
        statistic,
        "bcb_focus",
        Decimal(value),
        fetched,
    )


def test_migration_2_is_additive_idempotent_and_creates_market_schema(tmp_path):
    database = _db(tmp_path)
    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 4
    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 4
    with database.connection() as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO market_observations ("
                "series_id, reference_date, source_key, value_scaled, "
                "unit, method, fetched_at, imported_at"
                ") VALUES ('unknown', '2026-10-30', 'bcb_sgs_1', 1, "
                "'u', 'm', 'f', 'i')"
            )
        connection.execute(
            "INSERT INTO market_series ("
            "series_id, name, unit, periodicity, method, scale"
            ") VALUES ('usd_brl', 'Dólar', 'BRL/USD', 'diaria', "
            "'oficial', 4)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO market_series ("
                "series_id, name, unit, periodicity, method, scale"
                ") VALUES ('neg', 'x', 'u', 'p', 'm', -1)"
            )
    assert {
        "market_series",
        "market_observations",
        "focus_expectations",
        "market_import_state",
    } <= tables
    assert version == 4


def test_catalog_is_upserted_and_sources_are_validated(tmp_path):
    repo = _repo(tmp_path)
    catalog = repo.catalog()
    assert {item.series_id for item in catalog} == {
        "usd_brl",
        "dol_front",
        "xau_usd",
        "gold_brl_g",
        "reserves_usd",
        "m2",
    }
    assert repo.series_definition("usd_brl").scale == 4
    assert repo.series_definition("unknown") is None
    with pytest.raises(PersistenceValidationError):
        repo.write_observations([_obs(series="unknown")])
    with pytest.raises(PersistenceValidationError):
        repo.write_observations([_obs(source="unknown")])
    with pytest.raises(PersistenceValidationError):
        repo.write_observations([_obs(source="yahoo_gc_f")])


def test_round_trip_scale_revision_and_source_separation(tmp_path):
    repo = _repo(tmp_path)
    observations = [
        _obs(series="usd_brl", source="bcb_sgs_1", value="5.4321"),
        _obs(series="usd_brl", source="b3_bdi", value="5.43"),
        _obs(
            series="xau_usd",
            source="yahoo_gc_f",
            value="2800.800048828125",
            unit="USD/oz",
        ),
        _obs(
            series="reserves_usd",
            source="bcb_sgs_13621",
            value="364540",
            unit="USD_milhoes",
        ),
        _obs(
            series="m2",
            source="bcb_sgs_27810",
            value="7910949081",
            unit="BRL_mil",
        ),
        _obs(
            series="m2",
            source="bcb_sgs_27842",
            value="7910000000",
            unit="BRL_mil",
        ),
    ]
    assert repo.write_observations(observations) == len(observations)
    usd = repo.read_observations("usd_brl")
    assert {item.source_key for item in usd} == {"bcb_sgs_1", "b3_bdi"}
    assert repo.read_observations(
        "xau_usd"
    )[0].value == Decimal("2800.800048828125")
    assert repo.read_observations(
        "usd_brl", source_key="bcb_sgs_1"
    )[0].value == Decimal("5.4321")
    assert len(repo.read_observations("m2")) == 2
    assert repo.read_reserves()[0].value == Decimal("364540")

    repo.write_observations(
        [_obs(series="usd_brl", value="5.5000", fetched="later")]
    )
    revised = repo.read_observations(
        "usd_brl", source_key="bcb_sgs_1"
    )
    assert len(revised) == 1
    assert revised[0].value == Decimal("5.5000")
    assert revised[0].fetched_at == "later"
    assert repo.read_observations("usd_brl", source_key="b3_bdi")


def test_scale_overflow_and_non_finite_are_rejected(tmp_path):
    repo = _repo(tmp_path)
    for value in ("5.12345", "NaN", "Infinity"):
        with pytest.raises(PersistenceValidationError):
            repo.write_observations([_obs(value=value)])
    with pytest.raises(PersistenceValidationError):
        repo.write_observations([_obs(day="30/10/2026")])


def test_write_is_atomic_and_previous_data_survives_validation_failure(
    tmp_path,
):
    repo = _repo(tmp_path)
    repo.write_observations([_obs()])
    with pytest.raises(PersistenceValidationError):
        repo.write_observations(
            [_obs(day="2026-10-31", value="5.2"), _obs(value="5.12345")]
        )
    assert [
        item.reference_date for item in repo.read_observations("usd_brl")
    ] == ["2026-10-30"]


def test_import_state_skips_unchanged_and_preserves_history(tmp_path):
    repo = _repo(tmp_path)
    first = [_obs(day="2026-10-29"), _obs(day="2026-10-30")]
    assert repo.import_observations("bcb_sgs_1", first) is True
    state = repo.import_state("bcb_sgs_1")
    assert state is not None
    assert state.last_reference_date == "2026-10-30"
    assert repo.import_observations("bcb_sgs_1", first) is False
    assert repo.import_state("bcb_sgs_1").imported_at == state.imported_at

    incremental = [_obs(day="2026-10-30", value="5.5000")]
    assert repo.import_observations("bcb_sgs_1", incremental) is True
    rows = repo.read_observations("usd_brl", source_key="bcb_sgs_1")
    assert [item.reference_date for item in rows] == [
        "2026-10-29",
        "2026-10-30",
    ]
    assert rows[-1].value == Decimal("5.5000")
    assert repo.has_source("bcb_sgs_1") is True
    assert repo.has_source("b3_bdi") is False
    repo.set_import_state(
        MarketImportState("b3_bdi", "hash", "2026-10-30T00:00:00+00:00")
    )
    assert {item.source_key for item in repo.import_states()} >= {
        "bcb_sgs_1",
        "b3_bdi",
    }


def test_focus_history_and_latest_publication_selection(tmp_path):
    repo = _repo(tmp_path)
    rows = [
        _focus(publication="2026-10-01", value="5.1"),
        _focus(publication="2026-10-30", value="5.7"),
        _focus(publication="2026-10-01", statistic="minimo", value="5.0"),
        _focus(publication="2026-10-30", statistic="minimo", value="5.2"),
        _focus(publication="", value="4.9", indicator="Outro"),
    ]
    assert repo.write_focus_expectations(rows) == len(rows)
    assert len(repo.read_focus_expectations(indicator="Câmbio")) == 4
    latest = repo.latest_focus_expectations("Câmbio")
    by_stat = {item.statistic: item for item in latest}
    assert by_stat["mediana"].value == Decimal("5.7")
    assert by_stat["mediana"].publication_date == "2026-10-30"
    assert by_stat["minimo"].value == Decimal("5.2")
    legacy = repo.read_focus_expectations(indicator="Outro")
    assert legacy[0].publication_date == ""
    with pytest.raises(PersistenceValidationError):
        repo.write_focus_expectations(
            [_focus(statistic="invalida")]
        )
    with pytest.raises(PersistenceValidationError):
        repo.write_focus_expectations(
            [_focus(publication="30/10/2026")]
        )


def test_focus_import_state_is_idempotent(tmp_path):
    repo = _repo(tmp_path)
    rows = [_focus(), _focus(statistic="minimo", value="5.0")]
    assert repo.upsert_focus_expectations(rows) is True
    assert repo.upsert_focus_expectations(rows) is False
    assert len(repo.read_focus_expectations()) == 2
    assert repo.import_state("bcb_focus") is not None


def test_concurrent_writers_and_readers_stay_consistent(tmp_path):
    repo = _repo(tmp_path)
    repo.write_observations([_obs(day="2026-10-01")])

    def write(day):
        repo.import_observations(
            "bcb_sgs_1", [_obs(day=day, value="5.4321")]
        )

    def read():
        return len(repo.read_observations("usd_brl"))

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        writes = [
            executor.submit(write, f"2026-10-{day:02d}")
            for day in range(2, 8)
        ]
        reads = [executor.submit(read) for _ in range(6)]
        for future in writes:
            future.result()
        counts = [future.result() for future in reads]
    assert all(count >= 1 for count in counts)
    assert len(repo.read_observations("usd_brl")) == 7


def test_repository_errors_are_persistence_errors(tmp_path):
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory", encoding="utf-8")
    repo = SqliteMarketRepository(Database(blocker / "market.db"))
    with pytest.raises(PersistenceError):
        repo.read_observations("usd_brl")


def test_latest_observation_uses_limit_and_preserves_source_tiebreak(
    tmp_path,
):
    repo = _repo(tmp_path)
    repo.write_observations(
        [
            _obs(day="2026-10-29", source="bcb_sgs_1"),
            _obs(day="2026-10-30", source="b3_bdi", value="5.1"),
            _obs(day="2026-10-30", source="bcb_sgs_1", value="5.2"),
        ]
    )

    def fail(*args, **kwargs):
        raise AssertionError("histórico completo não deve ser lido")

    original = repo.read_observations
    repo.read_observations = fail
    try:
        latest = repo.latest_observation("usd_brl")
        bounded = repo.latest_observation("usd_brl", fim="2026-10-29")
        filtered = repo.latest_observation(
            "usd_brl", source_key="b3_bdi", fim="2026-10-30"
        )
    finally:
        repo.read_observations = original
    assert latest is not None
    assert latest.reference_date == "2026-10-30"
    assert latest.source_key == "bcb_sgs_1"
    assert bounded is not None
    assert bounded.reference_date == "2026-10-29"
    assert filtered is not None
    assert filtered.source_key == "b3_bdi"
    assert filtered.reference_date == "2026-10-30"


def test_observation_date_range_query_plan_uses_range_scan(tmp_path):
    repo = _repo(tmp_path)
    repo.write_observations(
        [_obs(day=f"2026-10-{day:02d}") for day in range(1, 29)]
    )
    with repo.connection() as connection:
        plan = connection.execute(
            "EXPLAIN QUERY PLAN "
            "SELECT series_id, reference_date, source_key, value_scaled, "
            "unit, method, fetched_at FROM market_observations "
            "WHERE series_id = ? "
            "AND reference_date >= ? AND reference_date <= ? "
            "AND source_key >= ? AND source_key <= ? "
            "ORDER BY reference_date ASC, source_key ASC",
            ("usd_brl", "2026-10-05", "2026-10-10", "", "\U0010ffff"),
        ).fetchall()
    details = " ".join(str(row[-1]) for row in plan)
    assert "SEARCH" in details
    assert "reference_date>=" in details or "reference_date>" in details
