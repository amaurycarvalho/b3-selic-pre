"""Testes de schema, repositório e atomicidade do Tesouro Direto."""

from __future__ import annotations

import concurrent.futures
import sqlite3
import threading
from decimal import Decimal

import pytest

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.tesouro.ports import SourceMetadata
from b3_selic_pre.domain.models import (
    EstoqueMensalTitulo,
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import (
    DEFAULT_MIGRATIONS,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)

TABLES = {
    "source_metadata",
    "treasury_products",
    "treasury_sales",
    "treasury_redemptions",
    "treasury_coupons",
    "treasury_maturities",
    "treasury_inventory",
}


def _db(tmp_path):
    return Database(tmp_path / "tesouro.db")


def _metadata(key: str, digest: str = "hash-1") -> SourceMetadata:
    return SourceMetadata(
        source_key=key,
        dataset_name="dataset",
        resource_id="resource",
        checked_at="2026-10-20T00:00:00+00:00",
        imported_at="2026-10-20T00:00:01+00:00",
        row_count=1,
        content_sha256="content",
        import_sha256=digest,
        schema_version=1,
    )


def _sale(pu="15000.123456", data="2026-10-01", valor="30000.00"):
    return VendaTesouroDireto(
        "Tesouro Selic 2029",
        "2029-01-02",
        data,
        Decimal(pu),
        Decimal("2.00"),
        Decimal(valor),
    )


def test_migration_creates_schema_constraints_and_version(tmp_path):
    database = _db(tmp_path)
    assert apply_migrations(database, DEFAULT_MIGRATIONS) == 4
    with database.connection() as connection:
        version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            )
        }
    assert version == 4
    assert TABLES <= tables
    assert "idx_treasury_sales_date" in indexes
    assert "idx_treasury_inventory_month" in indexes
    with database.connection() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO source_metadata (source_key) "
                "VALUES ('invalida')"
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO treasury_inventory ("
                "product_id, source, mes, valor_estoque_e2"
                ") VALUES (999, 'ckan', '2026-09', 1)"
            )
        connection.execute(
            "INSERT INTO treasury_products (tipo_titulo, vencimento) "
            "VALUES ('Tesouro Selic 2029', '2029-01-02')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO treasury_inventory ("
                "product_id, source, mes, valor_estoque_e2"
                ") VALUES (1, 'outro', '2026-09', 1)"
            )


def test_repository_round_trip_preserves_decimals_and_duplicates(
    tmp_path,
):
    repo = SqliteTesouroRepository(_db(tmp_path))
    sales = [_sale(), _sale(), _sale(pu="15000.654321")]

    assert repo.replace_sales(sales, _metadata("vendas")) is True
    assert repo.has_sales() is True
    assert repo.read_sales() == sorted(
        sales,
        key=lambda item: (
            item.tipo_titulo,
            item.vencimento,
            item.pu,
        ),
    )
    assert repo.read_sales() and repo.read_sales()[0].pu == Decimal(
        "15000.123456"
    )
    metadata = repo.metadata("vendas")
    assert metadata is not None
    assert metadata.import_sha256 == "hash-1"
    assert metadata.content_sha256 == "content"
    assert repo.replace_sales(sales, _metadata("vendas")) is False


def test_repository_products_are_reused_between_sources(tmp_path):
    repo = SqliteTesouroRepository(_db(tmp_path))
    repo.replace_sales([_sale()], _metadata("vendas"))
    repo.replace_redemptions(
        [
            ResgateTesouroDireto(
                "recompra",
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-10-01",
                None,
                Decimal("2.00"),
                Decimal("20.00"),
            )
        ],
        _metadata("recompra"),
    )
    repo.replace_inventory_ckan(
        [
            EstoqueTesouroDireto(
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-09",
                Decimal("15000.123456"),
                Decimal("1.00"),
                Decimal("15000.12"),
            )
        ],
        _metadata("estoque"),
    )
    with repo.connection() as connection:
        rows = connection.execute(
            "SELECT COUNT(*) FROM treasury_products"
        ).fetchone()[0]
    assert rows == 1
    assert repo.read_redemptions()[0].pu is None
    assert repo.read_inventory_ckan()[0].pu == Decimal("15000.123456")
    assert repo.has_inventory_ckan() is True
    assert repo.has_inventory_btd() is False


def test_repository_resgates_and_inventory_filters_and_isolation(
    tmp_path,
):
    repo = SqliteTesouroRepository(_db(tmp_path))
    repo.replace_redemptions(
        [
            ResgateTesouroDireto(
                "recompra",
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-10-01",
                None,
                Decimal("2.00"),
                Decimal("20.00"),
            )
        ],
        _metadata("recompra"),
    )
    repo.replace_coupons(
        [
            ResgateTesouroDireto(
                "cupom",
                "Tesouro IPCA+ 2035",
                "2035-05-15",
                "2026-10-02",
                Decimal("3000.123456"),
                Decimal("1.00"),
                Decimal("3000.00"),
            )
        ],
        _metadata("cupom"),
    )
    repo.replace_maturities(
        [
            ResgateTesouroDireto(
                "vencimento",
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-10-03",
                Decimal("15000.123456"),
                Decimal("1.00"),
                Decimal("15000.00"),
            )
        ],
        _metadata("vencimento"),
    )
    assert len(repo.read_resgates()) == 3
    assert [
        item.tipo_resgate
        for item in repo.read_resgates(tipo_resgate="cupom")
    ] == ["cupom"]
    assert repo.read_coupons(titulo="ipca")[0].pu == Decimal(
        "3000.123456"
    )
    assert repo.read_maturities(inicio="2026-10-03", fim="2026-10-03")
    assert repo.read_resgates(inicio="2026-10-02", fim="2026-10-02")[0].tipo_resgate == "cupom"

    repo.replace_inventory_ckan(
        [
            EstoqueTesouroDireto(
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-08",
                Decimal("15000.123456"),
                Decimal("1.00"),
                Decimal("15000.12"),
            ),
            EstoqueTesouroDireto(
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-09",
                Decimal("15000.123456"),
                Decimal("2.00"),
                Decimal("30000.24"),
            ),
        ],
        _metadata("estoque"),
    )
    repo.replace_inventory_btd(
        [
            EstoqueMensalTitulo(
                "Tesouro IPCA+ 2035", "2026-10", Decimal("120000000.00")
            )
        ],
        _metadata("estoque-btd"),
    )
    assert [
        item.mes
        for item in repo.read_inventory_ckan(inicio="2026-09", fim="2026-09")
    ] == ["2026-09"]
    assert repo.read_inventory_btd()[0].mes == "2026-10"
    assert repo.has_inventory_btd() is True
    repo.replace_coupons(
        [
            ResgateTesouroDireto(
                "cupom",
                "Tesouro IPCA+ 2035",
                "2035-05-15",
                "2026-10-04",
                Decimal("3000.123456"),
                Decimal("1.00"),
                Decimal("3000.00"),
            )
        ],
        _metadata("cupom", "hash-2"),
    )
    assert len(repo.read_redemptions()) == 1
    assert len(repo.read_maturities()) == 1
    assert repo.read_coupons()[0].data_resgate == "2026-10-04"
    assert repo.metadata_all()


def test_read_resgates_orders_by_date_desc_then_financial_keys(tmp_path):
    repo = SqliteTesouroRepository(_db(tmp_path))

    def redemption(tipo, titulo, vencimento, data, pu, qty, valor):
        return ResgateTesouroDireto(
            tipo,
            titulo,
            vencimento,
            data,
            None if pu is None else Decimal(pu),
            Decimal(qty),
            Decimal(valor),
        )

    repo.replace_redemptions(
        [
            redemption(
                "recompra", "Tesouro Selic 2029", "2029-01-02",
                "2026-10-01", None, "2.00", "20.00",
            ),
            redemption(
                "recompra", "Tesouro Selic 2029", "2029-01-02",
                "2026-10-01", None, "3.00", "30.00",
            ),
            redemption(
                "recompra", "Tesouro IPCA+ 2035", "2035-05-15",
                "2026-10-01", None, "1.00", "10.00",
            ),
        ],
        _metadata("recompra"),
    )
    repo.replace_coupons(
        [
            redemption(
                "cupom", "Tesouro IPCA+ 2035", "2035-05-15",
                "2026-10-01", "3000.123456", "1.00", "3000.00",
            ),
            redemption(
                "cupom", "Tesouro IPCA+ 2035", "2035-05-15",
                "2026-10-02", "3000.123456", "1.00", "3000.00",
            ),
        ],
        _metadata("cupom"),
    )
    repo.replace_maturities(
        [
            redemption(
                "vencimento", "Tesouro Selic 2029", "2029-01-02",
                "2026-10-01", "15000.123456", "1.00", "15000.00",
            ),
        ],
        _metadata("vencimento"),
    )

    ordered = repo.read_resgates()
    assert [
        (
            item.tipo_resgate,
            item.tipo_titulo,
            item.vencimento,
            item.data_resgate,
            item.quantidade,
        )
        for item in ordered
    ] == [
        ("cupom", "Tesouro IPCA+ 2035", "2035-05-15", "2026-10-02", Decimal("1.00")),
        ("cupom", "Tesouro IPCA+ 2035", "2035-05-15", "2026-10-01", Decimal("1.00")),
        ("recompra", "Tesouro IPCA+ 2035", "2035-05-15", "2026-10-01", Decimal("1.00")),
        ("recompra", "Tesouro Selic 2029", "2029-01-02", "2026-10-01", Decimal("2.00")),
        ("recompra", "Tesouro Selic 2029", "2029-01-02", "2026-10-01", Decimal("3.00")),
        ("vencimento", "Tesouro Selic 2029", "2029-01-02", "2026-10-01", Decimal("1.00")),
    ]
    assert [
        item.vencimento for item in repo.read_redemptions()
    ] == ["2035-05-15", "2029-01-02", "2029-01-02"]
    assert [
        item.data_resgate
        for item in repo.read_redemptions(
            inicio="2026-10-01", fim="2026-10-01"
        )
    ] == ["2026-10-01"] * 3


def test_repository_rollback_preserves_previous_rows_on_failure(
    tmp_path,
):
    repo = SqliteTesouroRepository(_db(tmp_path))
    repo.replace_sales(
        [_sale(data="2026-10-01")], _metadata("vendas", "old")
    )
    invalid = [
        VendaTesouroDireto(
            "Tesouro Novo 2099",
            "2099-01-02",
            "2026-10-02",
            Decimal("10.1234567"),
            Decimal("1.00"),
            Decimal("10.00"),
        )
    ]
    with pytest.raises(PersistenceValidationError):
        repo.replace_sales(
            invalid, _metadata("vendas", "new")
        )
    rows = repo.read_sales()
    assert len(rows) == 1
    assert rows[0].tipo_titulo == "Tesouro Selic 2029"
    metadata = repo.metadata("vendas")
    assert metadata is not None
    assert metadata.import_sha256 == "old"
    with repo.connection() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM treasury_products"
        ).fetchone()[0]
    assert count == 1


def test_repository_rejects_scale_and_overflow_without_rounding(
    tmp_path,
):
    repo = SqliteTesouroRepository(_db(tmp_path))
    with pytest.raises(PersistenceValidationError):
        repo.replace_inventory_btd(
            [
                EstoqueMensalTitulo(
                    "Tesouro Selic 2029",
                    "2026-09",
                    Decimal("120000000.123"),
                )
            ],
            _metadata("estoque-btd"),
        )
    with pytest.raises(PersistenceValidationError):
        repo.replace_sales(
            [_sale(pu="999999999999999999.00")],
            _metadata("vendas"),
        )
    assert repo.has_sales() is False
    assert repo.has_inventory_btd() is False


def test_repository_concurrent_imports_serialize_without_duplicates(
    tmp_path,
):
    repo = SqliteTesouroRepository(_db(tmp_path))
    sales = [_sale(), _sale()]
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait()
        return repo.replace_sales(sales, _metadata("vendas"))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert sorted(results) == [False, True]
    assert len(repo.read_sales()) == 2


def test_repository_readers_see_old_or_new_state_never_partial(tmp_path):
    repo = SqliteTesouroRepository(_db(tmp_path))
    repo.replace_sales([_sale(data="2026-10-01")], _metadata("vendas", "a"))
    new_rows = [
        _sale(data="2026-10-02"),
        _sale(data="2026-10-03"),
        _sale(data="2026-10-04"),
    ]
    stop = threading.Event()
    first = threading.Event()
    seen: list[int] = []

    def reader():
        while not stop.is_set():
            seen.append(len(repo.read_sales()))
            first.set()

    thread = threading.Thread(target=reader)
    thread.start()
    assert first.wait(timeout=5)
    repo.replace_sales(new_rows, _metadata("vendas", "b"))
    stop.set()
    thread.join(timeout=5)

    assert seen
    assert set(seen) <= {1, 3}


def test_cli_action_lock_surrounds_short_repository_transaction(
    tmp_path,
):
    from types import SimpleNamespace
    from unittest import mock

    from b3_selic_pre.presentation import cli

    order: list[str] = []

    class FakeLock:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            order.append("lock-enter")
            return self

        def __exit__(self, *args):
            order.append("lock-exit")
            return False

    repo = SqliteTesouroRepository(_db(tmp_path))
    original = repo.replace_sales

    def tracked(records, metadata):
        order.append("transaction-start")
        result = original(records, metadata)
        order.append("transaction-end")
        return result

    repo.replace_sales = tracked

    def handler(args, client):
        repo.replace_sales([_sale()], _metadata("vendas"))
        return 0

    with mock.patch(
        "b3_selic_pre.presentation.cli.ActionLock", FakeLock
    ), mock.patch(
        "b3_selic_pre.infrastructure.tesouro_factory."
        "build_tesouro_services",
        return_value=SimpleNamespace(client=object()),
    ):
        code = cli._dispatch_tesouro(SimpleNamespace(), handler)

    assert code == 0
    assert order == [
        "lock-enter",
        "transaction-start",
        "transaction-end",
        "lock-exit",
    ]


def test_sales_date_range_query_plan_uses_index_range(tmp_path):
    repo = SqliteTesouroRepository(_db(tmp_path))
    repo.replace_sales([_sale()], _metadata("vendas"))
    with repo.connection() as connection:
        plan = connection.execute(
            "EXPLAIN QUERY PLAN "
            "SELECT p.tipo_titulo, p.vencimento, s.data_liquidacao, "
            "s.pu_e6, s.quantidade_e2, s.valor_e2 "
            "FROM treasury_sales s "
            "JOIN treasury_products p ON p.id = s.product_id "
            "WHERE s.data_liquidacao >= ? "
            "AND s.data_liquidacao <= ? "
            "ORDER BY s.data_liquidacao DESC, p.tipo_titulo ASC, "
            "p.vencimento ASC, s.pu_e6 ASC, s.quantidade_e2 ASC, "
            "s.valor_e2 ASC, s.occurrence ASC",
            ("2026-10-01", "2026-10-31"),
        ).fetchall()
    details = " ".join(str(row[-1]) for row in plan)
    assert "SEARCH" in details
    assert "data_liquidacao>=" in details or "data_liquidacao>" in details


def test_tesouro_filters_preserve_results_with_bounds(tmp_path):
    repo = SqliteTesouroRepository(_db(tmp_path))
    repo.replace_sales(
        [_sale(data="2026-10-01"), _sale(data="2026-10-15", pu="1.000000")],
        _metadata("vendas"),
    )
    assert len(repo.read_sales()) == 2
    assert [
        item.data_liquidacao
        for item in repo.read_sales(
            inicio="2026-10-10", fim="2026-10-20"
        )
    ] == ["2026-10-15"]
    assert [
        item.data_liquidacao
        for item in repo.read_sales(inicio="2026-10-10")
    ] == ["2026-10-15"]
    assert [
        item.data_liquidacao
        for item in repo.read_sales(fim="2026-10-10")
    ] == ["2026-10-01"]
