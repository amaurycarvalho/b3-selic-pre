"""Testes de fábrica lazy, portas/repositórios, integração e documentação."""

from __future__ import annotations

from pathlib import Path

import pytest

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.application.m2.ports import M2Repository
from b3_selic_pre.application.market.ports import MarketRepository
from b3_selic_pre.application.reserves.ports import ReservesRepository
from b3_selic_pre.application.tesouro.ports import TesouroRepository
from b3_selic_pre.infrastructure.calendar import build_calendar_services
from b3_selic_pre.infrastructure.m2 import build_m2_services
from b3_selic_pre.infrastructure.market import build_market_services
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.factory import (
    PersistenceFactory,
    build_persistence_factory,
)
from b3_selic_pre.infrastructure.persistence.migrations import (
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRepository,
)
from b3_selic_pre.infrastructure.reserves import build_reserves_services

ROOT = Path(__file__).resolve().parents[1]


def _migrations():
    return (Migration(1, ("CREATE TABLE injected (id INTEGER)",)),)


def test_persistence_factory_is_lazy_and_migrates_on_first_use(tmp_path):
    database = Database(tmp_path / "lazy.db")
    factory = PersistenceFactory(database=database, migrations=_migrations())
    assert factory.initialized is False
    assert not database.path.exists()
    active = factory.database
    assert active is database
    assert factory.initialized is True
    assert database.path.exists()
    with database.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE name='injected'"
        ).fetchone()
    assert table == ("injected",)
    assert factory.initialize() is database


def test_persistence_factory_injects_and_resolves_repositories():
    fake = object()
    factory = build_persistence_factory(repositories={"market": fake})
    assert factory.repository("market") is fake
    other = object()
    factory.register_repository("tesouro", other)
    assert factory.repositories() == {"market": fake, "tesouro": other}
    with pytest.raises(PersistenceError):
        factory.repository("missing")
    with pytest.raises(PersistenceError):
        factory.register_repository("", other)


def test_existing_factories_accept_injected_repository(tmp_path):
    repository = object()
    calendar = build_calendar_services(
        cache_dir=tmp_path / "calendar", repository=repository
    )
    market = build_market_services(
        tmp_path / "market", repository=repository
    )
    reserves = build_reserves_services(
        tmp_path / "reserves", repository=repository
    )
    m2 = build_m2_services(tmp_path / "m2", repository=repository)
    assert calendar.repository is repository
    assert calendar.service.repository is repository
    assert market.repository is repository
    assert reserves.repository is repository
    assert m2.repository is repository


def test_existing_factories_keep_working_without_injected_repository(tmp_path):
    assert build_calendar_services(cache_dir=tmp_path / "c").repository is None
    for services in (
        build_market_services(tmp_path / "m"),
        build_reserves_services(tmp_path / "r"),
        build_m2_services(tmp_path / "x"),
    ):
        assert services.repository is not None
        assert services.repository.__class__.__name__ == "SqliteMarketRepository"


def test_base_repository_uses_central_connection_and_transaction(tmp_path):
    database = Database(tmp_path / "repo.db")
    apply_migrations(
        database,
        (Migration(1, ("CREATE TABLE items (value INTEGER NOT NULL)",)),),
    )
    repository = SqliteRepository(database)
    with repository.transaction() as connection:
        assert connection.in_transaction is True
        connection.execute("INSERT INTO items VALUES (?)", (7,))
    with repository.connection() as connection:
        rows = connection.execute("SELECT value FROM items").fetchall()
    assert rows == [(7,)]


def test_port_contracts_are_importable():
    for port in (
        TesouroRepository,
        MarketRepository,
        ReservesRepository,
        M2Repository,
    ):
        assert port.__name__.endswith("Repository")


def test_persistence_documentation_matches_implementation():
    persistence_doc = (ROOT / "docs" / "misc" / "persistence.md").read_text(
        encoding="utf-8"
    )
    for fragment in (
        "b3-selic-pre.db",
        "data_base()",
        "PRAGMA user_version",
        "integrity_check",
        "Connection.backup()",
        "market_series",
        "SQLITE_LIMIT",
        "diagnostico",
        "PersistenceFactory",
    ):
        assert fragment in persistence_doc
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/misc/persistence.md" in readme
    for path in ("CONTRIBUTING.md", "docs/misc/datasources.md"):
        assert "docs/misc/persistence.md" in (ROOT / path).read_text(
            encoding="utf-8"
        )
    cli_doc = (ROOT / "docs" / "misc" / "cli.md").read_text(encoding="utf-8")
    assert "diagnostico" in cli_doc
