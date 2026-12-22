"""Testes de importação incremental, reconstrução e integração dos clientes."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from b3_selic_pre.application.errors import (
    CommunicationError,
    PersistenceError,
)
from b3_selic_pre.application.tesouro import TesouroDataError
from b3_selic_pre.domain.models import EstoqueMensalTitulo
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.tesouro_btd import TesouroBtdClient
from b3_selic_pre.infrastructure.tesouro_btd_cache import TesouroBtdCache
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache
from b3_selic_pre.infrastructure.tesouro_cached_client import (
    TesouroDiretoClient,
)
from b3_selic_pre.infrastructure.tesouro_client import (
    TesouroDownload,
    TesouroResource,
)
from b3_selic_pre.infrastructure.tesouro_importer import TesouroImporter

HEADER = (
    "Tipo Titulo;Vencimento do Titulo;Data de Liquidacao da Venda;"
    "PU;Quantidade;Valor"
)
VENDAS = (
    HEADER
    + "\nTesouro Selic 2029;02/01/2029;01/10/2026;"
    "15000,123456;2,00;30000,00\n"
).encode()
RECOMPRA_HEADER = (
    "Tipo Titulo;Vencimento do Titulo;Data Resgate;Quantidade;Valor"
)
RECOMPRA = (
    RECOMPRA_HEADER
    + "\nTesouro Selic 2029;02/01/2029;01/10/2026;2,00;20000,00\n"
).encode()
ESTOQUE = (
    "Tipo Titulo;Vencimento do Titulo;Mes Estoque;PU;Quantidade;"
    "Valor Estoque\n"
    "Tesouro Selic 2029;02/01/2029;09/2026;15000,123456;2,00;30000,00\n"
).encode()
NOW = datetime.now(UTC)


def _metadata(**overrides):
    data = {
        "schema_version": 1,
        "dataset_name": "dataset",
        "dataset_id": "dataset-id",
        "resource_id": "resource-id",
        "resource_url": "https://example.test/file.csv",
        "etag": "etag",
        "last_modified": "2026-10-16T10:29:05",
        "downloaded_at": (NOW - timedelta(hours=1)).isoformat(),
        "checked_at": NOW.isoformat(),
        "size_bytes": 10,
        "sha256": "abc",
        "row_count": 1,
        "first_data_date": "2026-10-01",
        "last_data_date": NOW.date().isoformat(),
    }
    data.update(overrides)
    return data


class FakeSource:
    def __init__(self, data=VENDAS):
        self.data = data

    def discover(self):
        return TesouroResource(
            "vendas-do-tesouro-direto",
            "dataset-id",
            "resource-id",
            "https://example.test/vendas.csv",
            "lm",
        )

    def download(self, resource, etag=None, last_modified=None):
        return TesouroDownload(200, self.data, "etag", "lm")


def _repo(tmp_path):
    return SqliteTesouroRepository(Database(tmp_path / "tesouro.db"))


def _seeded_cache(tmp_path):
    cache = TesouroCache(tmp_path)
    cache.save(VENDAS, _metadata())
    TesouroCache(tmp_path, resource="recompra").save(
        RECOMPRA, _metadata(last_data_date="2026-10-01")
    )
    TesouroCache(tmp_path, resource="estoque").save(
        ESTOQUE, _metadata(last_data_date="2026-09")
    )
    return cache


def test_empty_database_is_rebuilt_from_raw_cache_without_network(
    tmp_path,
):
    repo = _repo(tmp_path)
    _seeded_cache(tmp_path)
    importer = TesouroImporter(repo, str(tmp_path))

    assert importer.import_resource("vendas") is True
    assert importer.import_resource("recompra") is True
    assert importer.import_resource("estoque") is True
    assert len(repo.read_sales()) == 1
    assert repo.read_sales()[0].pu == Decimal("15000.123456")
    assert len(repo.read_redemptions()) == 1
    assert repo.read_inventory_ckan()[0].mes == "2026-09"
    metadata = repo.metadata("vendas")
    assert metadata is not None
    assert metadata.row_count == 1
    assert metadata.import_sha256 is not None
    assert metadata.first_data_date == "2026-10-01"


def test_unchanged_hash_does_not_reimport_or_reparse(tmp_path):
    repo = _repo(tmp_path)
    _seeded_cache(tmp_path)
    importer = TesouroImporter(repo, str(tmp_path))
    assert importer.import_resource("vendas") is True
    before = repo.metadata("vendas")
    assert before is not None

    assert importer.import_resource("vendas") is False
    after = repo.metadata("vendas")
    assert after == before
    assert repo.read_sales()[0].pu == Decimal("15000.123456")


def test_changed_hash_replaces_only_that_origin(tmp_path):
    repo = _repo(tmp_path)
    cache = _seeded_cache(tmp_path)
    importer = TesouroImporter(repo, str(tmp_path))
    for key in ("vendas", "recompra", "estoque"):
        importer.import_resource(key)
    new_csv = (
        HEADER
        + "\nTesouro Selic 2029;02/01/2029;01/10/2026;"
        "15000,123456;2,00;30000,00\n"
        "Tesouro IPCA+ 2035;15/05/2035;02/10/2026;"
        "3000,000001;1,00;3000,00\n"
    ).encode()
    cache.save(new_csv, _metadata(row_count=2))

    assert importer.import_resource("vendas") is True
    assert len(repo.read_sales()) == 2
    assert len(repo.read_redemptions()) == 1
    assert len(repo.read_inventory_ckan()) == 1


def test_validation_error_preserves_data_and_raw_file(tmp_path):
    repo = _repo(tmp_path)
    cache = _seeded_cache(tmp_path)
    importer = TesouroImporter(repo, str(tmp_path))
    importer.import_resource("vendas")
    invalid = (
        HEADER
        + "\nTesouro Selic 2029;02/01/2029;01/10/2026;"
        "15000,1234567;2,00;30000,00\n"
    ).encode()
    cache.save(invalid, _metadata(sha256="changed"))

    with pytest.raises(TesouroDataError):
        importer.import_resource("vendas")
    assert cache.csv_path.read_bytes() == invalid
    assert len(repo.read_sales()) == 1
    metadata = repo.metadata("vendas")
    assert metadata is not None
    assert metadata.import_sha256 != "abc"


def test_absent_raw_cache_is_treated_as_absent_origin(tmp_path):
    repo = _repo(tmp_path)
    importer = TesouroImporter(repo, str(tmp_path))
    assert importer.import_resource("vendas") is False
    assert repo.has_sales() is False
    client = TesouroDiretoClient(
        cache=TesouroCache(tmp_path), repository=repo
    )
    assert client.read_cached_vendas() is None
    assert client.read_cached_estoque() is None


def test_imported_btd_cache_has_provenance_and_is_idempotent(tmp_path):
    repo = _repo(tmp_path)
    cache = TesouroBtdCache(tmp_path)
    cache.save(
        (
            EstoqueMensalTitulo(
                "Tesouro Selic 2029", "2026-09", Decimal("120000000.00")
            ),
        ),
        {
            "reference_month": "2026-09",
            "published_at": "2026-10-29",
            "page_url": "https://example.test/btd",
            "attachment_url": "https://example.test/anexo.xlsx",
            "sha256": "a" * 64,
            "size_bytes": 123,
            "checked_at": NOW.isoformat(),
        },
    )
    importer = TesouroImporter(repo, str(tmp_path))
    assert importer.import_btd() is True
    metadata = repo.metadata("estoque-btd")
    assert metadata is not None
    assert metadata.reference_month == "2026-09"
    assert metadata.published_at == "2026-10-29"
    assert metadata.page_url == "https://example.test/btd"
    assert metadata.attachment_url == "https://example.test/anexo.xlsx"
    assert metadata.content_sha256 == "a" * 64
    assert metadata.import_sha256 is not None
    assert metadata.size_bytes == 123
    assert importer.import_btd() is False
    assert repo.read_inventory_btd()[0].valor_estoque == Decimal(
        "120000000.00"
    )


def test_noisy_btd_cache_is_normalized_explicitly_on_import(tmp_path):
    repo = _repo(tmp_path)
    cache = TesouroBtdCache(tmp_path)
    cache.save(
        (
            EstoqueMensalTitulo(
                "Tesouro Selic 2029", "2026-09", Decimal("120000000.00")
            ),
        ),
        {
            "reference_month": "2026-09",
            "published_at": "2026-10-29",
            "page_url": "p",
            "attachment_url": "a",
            "sha256": "a" * 64,
            "size_bytes": 123,
            "checked_at": NOW.isoformat(),
        },
    )
    importer = TesouroImporter(repo, str(tmp_path))
    importer.import_btd()
    payload = json.loads(cache.path.read_text(encoding="utf-8"))
    payload["records"][0]["valor_estoque"] = "44846463.280000002000000"
    cache.path.write_text(json.dumps(payload), encoding="utf-8")

    assert importer.import_btd() is True
    assert repo.read_inventory_btd()[0].valor_estoque == Decimal(
        "44846463.28"
    )
    assert importer.import_btd() is False


def test_client_fetch_saves_raw_and_imports_repository(tmp_path):
    repo = _repo(tmp_path)
    client = TesouroDiretoClient(
        cache=TesouroCache(tmp_path),
        source=FakeSource(),
        repository=repo,
    )
    sales, _metadata_result, origin = client.fetch_vendas(force=True)

    assert origin == "Tesouro Transparente"
    assert len(sales) == 1
    assert repo.has_sales() is True
    assert TesouroCache(tmp_path).read()[0] == VENDAS


class FailingRepository:
    def metadata(self, key):
        return None

    def has_source(self, key):
        return False

    def replace_sales(self, records, metadata):
        raise PersistenceError("disco cheio")


def test_client_persistence_failure_is_distinct_and_preserves_raw(
    tmp_path,
):
    cache = TesouroCache(tmp_path)
    client = TesouroDiretoClient(
        cache=cache,
        source=FakeSource(),
        repository=FailingRepository(),
    )
    with pytest.raises(PersistenceError) as exc:
        client.fetch_vendas(force=True)
    assert not isinstance(exc.value, CommunicationError)
    assert cache.csv_path.read_bytes() == VENDAS


class FailingBtdRepo:
    def metadata(self, key):
        return None

    def has_inventory_btd(self):
        return False

    def replace_inventory_btd(self, records, metadata):
        raise PersistenceError("disco cheio")


def test_btd_persistence_failure_preserves_raw_cache(tmp_path):
    from tests.btd_fixtures import xlsx_bytes

    class Source:
        def discover(self):
            from b3_selic_pre.infrastructure.tesouro_btd_types import (
                BtdEdition,
            )

            return BtdEdition(
                "2026-09", "2026-10-29", "p", "a"
            )

        def download(self, edition):
            return xlsx_bytes()

    cache = TesouroBtdCache(tmp_path)
    client = TesouroBtdClient(
        cache=cache,
        source=Source(),
        repository=FailingBtdRepo(),
    )
    with pytest.raises(PersistenceError):
        client.refresh(force=True)
    assert cache.path.exists()
    assert cache.read() is not None
