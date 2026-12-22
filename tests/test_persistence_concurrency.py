"""Testes de timeout, recuperação e concorrência de leitores/escritores."""

from __future__ import annotations

import concurrent.futures
import multiprocessing
import os
import time
from pathlib import Path

import pytest

from b3_selic_pre.application.errors import PersistenceBusyError
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.transaction import transaction

_MIGRATIONS = (
    Migration(1, ("CREATE TABLE items (value INTEGER NOT NULL)",)),
)


def _database(tmp_path: Path, timeout: int = 5000) -> Database:
    database = Database(
        tmp_path / "database.db", busy_timeout_ms=timeout
    )
    apply_migrations(database, _MIGRATIONS)
    return database


def test_busy_timeout_raises_explicit_persistence_error(tmp_path):
    database = _database(tmp_path, timeout=50)
    holder = database.connect()
    try:
        holder.execute("BEGIN IMMEDIATE")
        holder.execute("INSERT INTO items VALUES (?)", (1,))
        started = time.monotonic()
        with pytest.raises(PersistenceBusyError):
            with transaction(database) as connection:
                connection.execute("INSERT INTO items VALUES (?)", (2,))
        assert time.monotonic() - started >= 0.04
    finally:
        holder.execute("ROLLBACK")
        holder.close()


def _abrupt_writer(path: str) -> None:
    database = Database(path, busy_timeout_ms=5000)
    connection = database.connect()
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("INSERT INTO items VALUES (?)", (999,))
    os._exit(1)


def test_recovers_after_unexpected_termination_during_write(tmp_path):
    path = tmp_path / "database.db"
    database = Database(path)
    apply_migrations(database, _MIGRATIONS)
    method = "fork" if "fork" in multiprocessing.get_all_start_methods() else None
    if method is None:
        pytest.skip("multiprocessing fork indisponível")
    process = multiprocessing.get_context(method).Process(
        target=_abrupt_writer, args=(str(path),)
    )
    process.start()
    process.join(timeout=10)
    assert process.exitcode == 1
    with transaction(database) as connection:
        connection.execute("INSERT INTO items VALUES (?)", (5,))
    with database.connection() as connection:
        rows = connection.execute("SELECT value FROM items").fetchall()
    assert rows == [(5,)]


def test_concurrent_writers_serialize_and_readers_see_consistent_data(
    tmp_path,
):
    database = _database(tmp_path)
    total_writers = 4
    per_writer = 10
    barrier = __import__("threading").Barrier(total_writers)

    def write(worker: int) -> None:
        barrier.wait()
        for index in range(per_writer):
            with transaction(database) as connection:
                connection.execute(
                    "INSERT INTO items VALUES (?)",
                    (worker * 100 + index,),
                )

    def read_snapshot() -> list[int]:
        with database.connection() as connection:
            rows = connection.execute(
                "SELECT value FROM items ORDER BY value"
            ).fetchall()
        values = [row[0] for row in rows]
        assert values == sorted(values)
        return values

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=total_writers + 2
    ) as executor:
        writers = [executor.submit(write, worker) for worker in range(total_writers)]
        readers = [executor.submit(read_snapshot) for _ in range(8)]
        for future in writers:
            future.result()
        for future in readers:
            future.result()
    with database.connection() as connection:
        count = connection.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    assert count == total_writers * per_writer


def test_concurrent_readers_and_writers_across_all_domains(tmp_path):
    from tests.persistence_all_domains import (
        assert_all_domains,
        seed_all_domains,
    )
    from b3_selic_pre.application.market.ports import MarketObservation
    from b3_selic_pre.infrastructure.persistence.repositories import (
        SqliteMarketRepository,
        SqliteRateRepository,
    )
    from decimal import Decimal

    database = Database(tmp_path / "all-domains.db")
    seed_all_domains(database)
    barrier = __import__("threading").Barrier(3)

    def write() -> None:
        barrier.wait()
        market = SqliteMarketRepository(database)
        rates = SqliteRateRepository(database)
        for index in range(5):
            market.write_observations(
                [
                    MarketObservation(
                        "usd_brl",
                        f"2026-11-{index + 1:02d}",
                        "bcb_sgs_1",
                        Decimal("5.4000"),
                        "BRL/USD",
                        "oficial",
                        "2026-11-01T12:00:00+00:00",
                    )
                ]
            )
            from b3_selic_pre.domain.models import RateRecord
            rates.replace_curve(
                f"2026-11-{index + 1:02d}",
                [RateRecord(day252=1, day360=3, rate="13,65")],
                source="GetList",
                fetched_at="2026-11-01T12:00:00+00:00",
            )

    def read() -> None:
        barrier.wait()
        market = SqliteMarketRepository(database)
        for _ in range(5):
            rows = market.read_observations("usd_brl")
            assert rows
            assert market.read_focus_expectations()
            with database.connection() as connection:
                assert connection.execute(
                    "SELECT COUNT(*) FROM holidays"
                ).fetchone()[0] >= 2

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(write),
            executor.submit(read),
            executor.submit(read),
        ]
        for future in futures:
            future.result()
    assert_all_domains(database)
    assert len(SqliteMarketRepository(database).read_observations("usd_brl")) == 6
