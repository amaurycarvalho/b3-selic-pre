"""Testes da fábrica de serviços do Tesouro Direto."""

from __future__ import annotations

from pathlib import Path

from b3_selic_pre.application.tesouro import (
    RepositoryTesouroSeriesProvider,
    TesouroSeriesProvider,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.tesouro_factory import (
    build_tesouro_services,
)


def test_tesouro_factory_accepts_injected_repository(tmp_path):
    repository = object()
    services = build_tesouro_services(
        tmp_path, repository=repository
    )

    assert services.repository is repository
    assert services.client.repository is repository
    assert services.btd_client.repository is repository
    assert services.importer is not None
    assert isinstance(services.provider, RepositoryTesouroSeriesProvider)
    assert services.provider_factory is TesouroSeriesProvider
    assert callable(services.precompute)
    assert services.series_provider is services.provider
    assert services.series_service is services.provider


def test_tesouro_factory_builds_lazy_sqlite_repository(tmp_path):
    database = Database(tmp_path / "tesouro.db")
    services = build_tesouro_services(tmp_path, database=database)

    assert isinstance(services.repository, SqliteTesouroRepository)
    assert services.client.repository is services.repository
    assert services.btd_client.repository is services.repository
    assert database.path.exists() is False


def test_tesouro_factory_accepts_injected_calendar(tmp_path):
    calendar = object()
    services = build_tesouro_services(
        tmp_path, calendar=calendar
    )

    assert services.calendar is calendar
    assert services.client.cache_dir == Path(tmp_path)
    assert services.btd_client is not None
