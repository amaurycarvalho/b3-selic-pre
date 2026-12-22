"""Testes headless de loaders e pré-cálculo apoiados no repositório."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from b3_selic_pre.application.tesouro import (
    DIMENSAO_PRODUTO,
    METRICA_ESTOQUE_PCT,
    RepositoryTesouroSeriesProvider,
    SeriesKey,
    build_estoque_snapshot,
)
from b3_selic_pre.domain.models import (
    EstoqueMensalTitulo,
    EstoqueTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache
from b3_selic_pre.infrastructure.tesouro_importer import (
    TesouroImporter,
    TesouroRepositoryPrecompute,
)
from b3_selic_pre.presentation.tesouro_chart_data import (
    KIND_APETITE,
    KIND_ESTOQUE,
    KIND_VISAO_GERAL,
)
from b3_selic_pre.presentation.tesouro_loaders import (
    cache_available,
    make_loader,
)
from b3_selic_pre.presentation.tesouro_precompute import TesouroPrecompute
from b3_selic_pre.presentation.tesouro_series_loader import (
    series_available,
    series_data,
)

NOW = datetime.now(UTC).isoformat()
HEADER = (
    "Tipo Titulo;Vencimento do Titulo;Data de Liquidacao da Venda;"
    "PU;Quantidade;Valor"
)
VENDAS = (
    HEADER
    + "\nTesouro Selic 2029;02/01/2029;01/10/2026;"
    "15000,123456;2,00;30000,00\n"
).encode()
ESTOQUE = (
    "Tipo Titulo;Vencimento do Titulo;Mes Estoque;PU;Quantidade;"
    "Valor Estoque\n"
    "Tesouro Selic 2029;02/01/2029;09/2026;15000,123456;2,00;30000,00\n"
).encode()


def _metadata(**overrides):
    data = {
        "schema_version": 1,
        "dataset_name": "dataset",
        "dataset_id": "dataset-id",
        "resource_id": "resource-id",
        "resource_url": "https://example.test/file.csv",
        "etag": "etag",
        "last_modified": "2026-10-16T10:29:05",
        "downloaded_at": NOW,
        "checked_at": NOW,
        "size_bytes": 10,
        "sha256": "abc",
        "row_count": 1,
        "first_data_date": "2026-09",
        "last_data_date": "2026-10-01",
    }
    data.update(overrides)
    return data


class NoNetworkClient:
    def __init__(self):
        self.calls = []

    def fetch_vendas(self, force=False, source_callback=None):
        self.calls.append("fetch_vendas")
        raise AssertionError("rede não deveria ser acessada")

    def fetch_estoque(self, force=False, source_callback=None):
        self.calls.append("fetch_estoque")
        raise AssertionError("rede não deveria ser acessada")

    def fetch_resgates(self, force=False, source_callback=None):
        self.calls.append("fetch_resgates")
        raise AssertionError("rede não deveria ser acessada")


def _seed(tmp_path):
    repo = SqliteTesouroRepository(
        Database(tmp_path / "tesouro.db")
    )
    importer = TesouroImporter(repo, str(tmp_path))
    TesouroCache(tmp_path).save(VENDAS, _metadata())
    TesouroCache(tmp_path, resource="estoque").save(
        ESTOQUE, _metadata(last_data_date="2026-09")
    )
    from b3_selic_pre.infrastructure.tesouro_btd_cache import (
        TesouroBtdCache,
    )

    TesouroBtdCache(tmp_path).save(
        (
            EstoqueMensalTitulo(
                "Tesouro Selic 2029", "2026-10", Decimal("120000000.00")
            ),
        ),
        {
            "reference_month": "2026-10",
            "published_at": "2026-11-01",
            "page_url": "p",
            "attachment_url": "a",
            "sha256": "a" * 64,
            "size_bytes": 10,
            "checked_at": NOW,
        },
    )
    importer.import_resource("vendas")
    importer.import_resource("estoque")
    importer.import_btd()
    return repo, importer


def test_series_data_reads_repository_without_raw_cache_or_network(
    tmp_path,
):
    repo, _importer = _seed(tmp_path)
    provider = RepositoryTesouroSeriesProvider(repo)
    client = NoNetworkClient()

    assert cache_available(
        client, KIND_ESTOQUE, series_provider=provider
    )
    assert series_available(
        None, KIND_VISAO_GERAL, series_provider=provider
    )
    data = make_loader(
        client,
        KIND_ESTOQUE,
        series_provider=provider,
        repository=repo,
    )(True, False)

    assert data is not None
    assert data.provider is not None
    assert data.latest_data_date == "2026-10"
    assert data.titles == ("Tesouro Selic 2029",)
    assert client.calls == []
    assert not (tmp_path / "analytics").exists()


def test_series_data_accepts_repository_keyword(tmp_path):
    repo, _importer = _seed(tmp_path)
    data = series_data(None, KIND_ESTOQUE, repository=repo)

    assert data is not None
    assert data.provider is not None
    assert data.latest_data_date == "2026-10"


def test_missing_repository_data_imports_raw_cache_once(tmp_path):
    repo = SqliteTesouroRepository(
        Database(tmp_path / "tesouro.db")
    )
    TesouroCache(tmp_path).save(VENDAS, _metadata())
    TesouroCache(tmp_path, resource="estoque").save(
        ESTOQUE, _metadata(last_data_date="2026-09")
    )
    from b3_selic_pre.infrastructure.tesouro_cached_client import (
        TesouroDiretoClient,
    )

    client = TesouroDiretoClient(
        cache=TesouroCache(tmp_path), repository=repo
    )
    provider = RepositoryTesouroSeriesProvider(repo)
    loader = make_loader(
        client,
        KIND_ESTOQUE,
        series_provider=provider,
        repository=repo,
    )
    first = loader(True, False)
    second = loader(True, False)

    assert first is not None
    assert second is not None
    assert repo.has_inventory_ckan() is True
    assert not (tmp_path / "analytics").exists()


def test_repository_precompute_imports_only_affected_sources(
    tmp_path,
):
    repo = SqliteTesouroRepository(
        Database(tmp_path / "tesouro.db")
    )
    TesouroCache(tmp_path).save(VENDAS, _metadata())
    TesouroCache(tmp_path, resource="estoque").save(
        ESTOQUE, _metadata(last_data_date="2026-09")
    )
    importer = TesouroImporter(repo, str(tmp_path))
    precompute = TesouroRepositoryPrecompute(importer)

    precompute(KIND_ESTOQUE, object())
    assert repo.has_inventory_ckan() is True
    assert repo.has_sales() is False
    precompute(KIND_APETITE, object())
    assert repo.has_sales() is True
    assert not (tmp_path / "analytics").exists()


def test_presentation_precompute_can_delegate_to_repository(tmp_path):
    calls = []
    precompute = TesouroPrecompute(
        repository_precompute=lambda kind, data: calls.append(kind)
    )
    precompute(KIND_ESTOQUE, object())

    assert calls == [KIND_ESTOQUE]


def test_stock_series_snapshot_uses_repository_btd_latest(tmp_path):
    repo, _importer = _seed(tmp_path)
    loaded = RepositoryTesouroSeriesProvider(repo).load()
    stock = loaded.snapshots["estoque"]

    assert stock.latest_data_date == "2026-10"
    points = loaded.provider.fetch(
        SeriesKey(DIMENSAO_PRODUTO, "Tesouro Selic 2029"),
        "2026-10-01",
        "2026-10-31",
        "mensal",
    )
    assert any(point.metric == METRICA_ESTOQUE_PCT for point in points)
    ckan_only = [
        EstoqueTesouroDireto(
            "Tesouro Selic 2029",
            "2029-01-02",
            "2026-09",
            Decimal("15000.123456"),
            Decimal("2.00"),
            Decimal("30000.00"),
        )
    ]
    assert build_estoque_snapshot(ckan_only) is not None
