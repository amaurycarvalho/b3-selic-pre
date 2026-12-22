"""Equivalência entre séries legadas e consultas ao repositório."""

from __future__ import annotations

from decimal import Decimal

from b3_selic_pre.application.tesouro import (
    BUCKET_DIARIO,
    BUCKET_MENSAL,
    BUCKET_SEMANAL,
    DIMENSAO_FAMILIA,
    DIMENSAO_PRODUTO,
    FAMILIAS,
    METRICA_ESTOQUE_PCT,
    RepositoryTesouroSeriesProvider,
    SeriesKey,
    build_series_snapshots,
    merge_estoque,
)
from b3_selic_pre.application.tesouro.ports import SourceMetadata
from b3_selic_pre.domain.models import (
    EstoqueMensalTitulo,
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)


def _meta(key):
    return SourceMetadata(source_key=key, import_sha256=f"h-{key}")


def _sale(titulo, data, valor, vencimento="2029-01-02"):
    return VendaTesouroDireto(
        titulo,
        vencimento,
        data,
        Decimal("10.123456"),
        Decimal("1.00"),
        Decimal(valor),
    )


def _recompra(titulo, data, valor, tipo="recompra"):
    pu = None if tipo == "recompra" else Decimal("10.123456")
    return ResgateTesouroDireto(
        tipo,
        titulo,
        "2029-01-02",
        data,
        pu,
        Decimal("1.00"),
        Decimal(valor),
    )


def _ckan(titulo, mes, valor):
    return EstoqueTesouroDireto(
        titulo,
        "2029-01-02",
        mes,
        Decimal("10.123456"),
        Decimal("1.00"),
        Decimal(valor),
    )


def _btd(titulo, mes, valor):
    return EstoqueMensalTitulo(titulo, mes, Decimal(valor))


def _seed_repo(tmp_path, vendas, resgates, ckan, btd):
    repo = SqliteTesouroRepository(
        Database(tmp_path / "series.db")
    )
    repo.replace_sales(vendas, _meta("vendas"))
    recompras = [item for item in resgates if item.tipo_resgate == "recompra"]
    cupons = [item for item in resgates if item.tipo_resgate == "cupom"]
    maturities = [
        item for item in resgates if item.tipo_resgate == "vencimento"
    ]
    repo.replace_redemptions(recompras, _meta("recompra"))
    repo.replace_coupons(cupons, _meta("cupom"))
    repo.replace_maturities(maturities, _meta("vencimento"))
    repo.replace_inventory_ckan(ckan, _meta("estoque"))
    repo.replace_inventory_btd(btd, _meta("estoque-btd"))
    return repo


def _data():
    vendas = [
        _sale("Tesouro Selic 2029", "2022-01-03", "10"),
        _sale("Tesouro Selic 2029", "2026-09-30", "60"),
        _sale("Tesouro IPCA+ 2035", "2026-10-02", "40"),
        _sale("Tesouro Selic 2029", "2026-10-02", "60"),
    ]
    resgates = [
        _recompra("Tesouro Selic 2029", "2026-09-30", "5"),
        _recompra("Tesouro IPCA+ 2035", "2026-10-02", "20"),
        _recompra("Tesouro Selic 2029", "2026-10-02", "999", "cupom"),
        _recompra("Tesouro IPCA+ 2035", "2026-10-02", "999", "vencimento"),
    ]
    ckan = [
        _ckan("Tesouro Selic 2029", "2023-10", "10"),
        _ckan("Tesouro Selic 2029", "2026-09", "60"),
        _ckan("Tesouro IPCA+ 2035", "2026-09", "40"),
        _ckan("Tesouro Selic 2029", "2026-10", "70"),
        _ckan("Tesouro IPCA+ 2035", "2026-10", "30"),
    ]
    btd = [
        _btd("Tesouro Selic 2029", "2026-10", "999"),
        _btd("Tesouro Selic 2029", "2026-11", "100"),
        _btd("Tesouro IPCA+ 2035", "2026-11", "50"),
    ]
    return vendas, resgates, ckan, btd


def test_repository_series_matches_legacy_builders_exactly(tmp_path):
    vendas, resgates, ckan, btd = _data()
    repo = _seed_repo(tmp_path, vendas, resgates, ckan, btd)
    merged = merge_estoque(ckan, btd)
    legacy = build_series_snapshots(vendas, resgates, merged)
    actual = RepositoryTesouroSeriesProvider(repo).load().snapshots

    assert set(actual) == set(legacy)
    for name in ("estoque", "demanda", "fluxo"):
        assert actual[name] == legacy[name]
    demand_periods = {
        point.period
        for point in actual["demanda"].points
    }
    assert "2022-01-03" not in demand_periods
    assert max(demand_periods) == "2026-10-02"
    stock_periods = {
        point.period for point in actual["estoque"].points
    }
    assert "2023-10" not in stock_periods
    assert "2026-11" in stock_periods
    assert actual["estoque"].latest_data_date == "2026-11"


def test_repository_provider_serves_all_windows_like_legacy(tmp_path):
    vendas, resgates, ckan, btd = _data()
    repo = _seed_repo(tmp_path, vendas, resgates, ckan, btd)
    loaded = RepositoryTesouroSeriesProvider(repo).load()
    legacy = build_series_snapshots(
        vendas, resgates, merge_estoque(ckan, btd)
    )
    from b3_selic_pre.application.tesouro import (
        CachedTesouroSeriesProvider,
    )

    cached = CachedTesouroSeriesProvider(
        estoque=legacy["estoque"].points,
        demanda=legacy["demanda"].points,
        fluxo=legacy["fluxo"].points,
    )
    windows = (
        ("2026-09-18", "2026-10-02", BUCKET_DIARIO),
        ("2026-07-02", "2026-10-02", BUCKET_SEMANAL),
        ("2025-10-02", "2026-10-02", BUCKET_MENSAL),
        ("2023-10-02", "2026-10-02", BUCKET_MENSAL),
        ("2026-11-01", "2026-11-30", BUCKET_MENSAL),
    )
    keys = [
        (DIMENSAO_FAMILIA, family) for family in FAMILIAS
    ] + [
        (DIMENSAO_PRODUTO, "Tesouro Selic 2029"),
        (DIMENSAO_PRODUTO, "Tesouro IPCA+ 2035"),
    ]
    for start, end, bucket in windows:
        for dimension, key in keys:
            series_key = SeriesKey(dimension, key)
            assert loaded.provider.fetch(
                series_key, start, end, bucket
            ) == cached.fetch(series_key, start, end, bucket)
    stock = loaded.provider.fetch(
        SeriesKey(DIMENSAO_PRODUTO, "Tesouro Selic 2029"),
        "2026-10-01",
        "2026-10-31",
        BUCKET_MENSAL,
    )
    total = next(
        point.total
        for point in stock
        if point.metric == METRICA_ESTOQUE_PCT
    )
    assert total == Decimal("100")


def test_btd_rounding_tolerance_is_within_documented_limit(tmp_path):
    vendas = [_sale("Tesouro Selic 2029", "2026-10-02", "10")]
    legacy_btd = [
        _btd("Tesouro Selic 2029", "2026-11", "100000000.123456"),
        _btd("Tesouro IPCA+ 2035", "2026-11", "50000000.654321"),
    ]
    rounded_btd = [
        _btd("Tesouro Selic 2029", "2026-11", "100000000.12"),
        _btd("Tesouro IPCA+ 2035", "2026-11", "50000000.65"),
    ]
    repo = _seed_repo(
        tmp_path, vendas, [], [], rounded_btd
    )
    actual = RepositoryTesouroSeriesProvider(repo).load()
    legacy = build_series_snapshots(vendas, [], legacy_btd)

    def pct(snapshot):
        return {
            point.key: point.value
            for point in snapshot.points
            if point.period == "2026-11"
            and point.dimension == DIMENSAO_PRODUTO
            and point.metric == METRICA_ESTOQUE_PCT
        }

    actual_pct = pct(actual.snapshots["estoque"])
    legacy_pct = pct(legacy["estoque"])
    assert set(actual_pct) == set(legacy_pct)
    for key, value in actual_pct.items():
        assert abs(value - legacy_pct[key]) <= Decimal("0.01")


def test_provider_reloads_when_origin_hash_changes(tmp_path):
    vendas = [_sale("Tesouro Selic 2029", "2026-10-02", "10")]
    ckan = [_ckan("Tesouro Selic 2029", "2026-09", "60")]
    repo = _seed_repo(
        tmp_path,
        vendas,
        [],
        ckan,
        [_btd("Tesouro Selic 2029", "2026-10", "100")],
    )
    provider = RepositoryTesouroSeriesProvider(repo)
    first = provider.load().snapshots["estoque"]
    repo.replace_inventory_btd(
        [_btd("Tesouro Selic 2029", "2026-10", "250")],
        SourceMetadata(
            source_key="estoque-btd", import_sha256="novo"
        ),
    )
    second = provider.load().snapshots["estoque"]

    assert first != second
    assert any(
        point.period == "2026-10"
        and point.value == Decimal("250")
        for point in second.points
    )


def test_repository_overlay_uses_ckan_for_coincident_month(tmp_path):
    vendas = [_sale("Tesouro Selic 2029", "2026-10-02", "10")]
    ckan = [
        _ckan("Tesouro Selic 2029", "2026-10", "70"),
        _ckan("Tesouro IPCA+ 2035", "2026-10", "30"),
    ]
    btd = [
        _btd("Tesouro Selic 2029", "2026-10", "999"),
        _btd("Tesouro Selic 2029", "2026-11", "120"),
    ]
    repo = _seed_repo(tmp_path, vendas, [], ckan, btd)
    loaded = RepositoryTesouroSeriesProvider(repo).load()
    points = loaded.snapshots["estoque"].points
    october = {
        point.key: point.value
        for point in points
        if point.period == "2026-10"
        and point.dimension == DIMENSAO_PRODUTO
        and point.metric == METRICA_ESTOQUE_PCT
    }
    assert october["Tesouro Selic 2029"] == Decimal("70")
    assert october["Tesouro IPCA+ 2035"] == Decimal("30")
    november = {
        point.key: point.total
        for point in points
        if point.period == "2026-11"
        and point.dimension == DIMENSAO_PRODUTO
        and point.metric == METRICA_ESTOQUE_PCT
    }
    assert november == {"Tesouro Selic 2029": Decimal("120")}


class _SpyRepo:
    """Wrap a real repository recording read calls."""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []

    def metadata_all(self):
        return self.inner.metadata_all()

    def _record(self, name, **kwargs):
        self.calls.append((name, kwargs))
        return getattr(self.inner, name)(**kwargs)

    def read_sales(self, **kwargs):
        return self._record("read_sales", **kwargs)

    def read_resgates(self, **kwargs):
        return self._record("read_resgates", **kwargs)

    def read_redemptions(self, **kwargs):
        return self._record("read_redemptions", **kwargs)

    def read_inventory_ckan(self, **kwargs):
        return self._record("read_inventory_ckan", **kwargs)

    def read_inventory_btd(self, **kwargs):
        return self._record("read_inventory_btd", **kwargs)


def _meta_with_date(key, last_data_date):
    return SourceMetadata(
        source_key=key,
        import_sha256=f"h-{key}",
        last_data_date=last_data_date,
    )


def _seed_dated_repo(tmp_path):
    repo = SqliteTesouroRepository(Database(tmp_path / "dated.db"))
    repo.replace_sales(
        [
            _sale("Tesouro Selic 2029", "2023-01-03", "99"),
            _sale("Tesouro Selic 2029", "2026-12-18", "10"),
        ],
        _meta_with_date("vendas", "2026-12-18"),
    )
    repo.replace_redemptions(
        [_recompra("Tesouro Selic 2029", "2026-12-17", "5")],
        _meta_with_date("recompra", "2026-12-17"),
    )
    repo.replace_inventory_ckan(
        [
            _ckan("Tesouro Selic 2029", "2022-10", "99"),
            _ckan("Tesouro Selic 2029", "2026-10", "70"),
        ],
        _meta_with_date("estoque", "2026-10"),
    )
    repo.replace_inventory_btd(
        [_btd("Tesouro IPCA+ 2035", "2026-10", "30")],
        _meta_with_date("estoque-btd", "2026-10"),
    )
    return repo


def test_provider_loads_only_requested_sources_and_caches_snapshots(tmp_path):
    repo = _SpyRepo(_seed_dated_repo(tmp_path))
    provider = RepositoryTesouroSeriesProvider(repo)

    stock = provider.load_for(("estoque",))
    assert set(stock.snapshots) == {"estoque"}
    assert [name for name, _ in repo.calls] == [
        "read_inventory_ckan",
        "read_inventory_btd",
    ]
    assert repo.calls[0][1]["inicio"] == "2023-10"
    assert repo.calls[1][1]["inicio"] == "2023-10"

    repo.calls.clear()
    demand = provider.load_for(("demanda", "fluxo"))
    assert set(demand.snapshots) == {"demanda", "fluxo"}
    names = [name for name, _ in repo.calls]
    assert names.count("read_sales") == 1
    assert names.count("read_redemptions") == 1
    assert repo.calls[0][1]["inicio"] == "2023-12-18"

    repo.calls.clear()
    again = provider.load_for(("demanda", "fluxo"))
    assert repo.calls == []
    assert again.snapshots["demanda"] == demand.snapshots["demanda"]
    assert again.snapshots["fluxo"] == demand.snapshots["fluxo"]


def test_provider_reuses_raw_sales_when_switching_to_apetite(tmp_path):
    repo = _SpyRepo(_seed_dated_repo(tmp_path))
    provider = RepositoryTesouroSeriesProvider(repo)

    general = provider.load_for(("estoque", "demanda"))
    assert set(general.snapshots) == {"estoque", "demanda"}
    assert [name for name, _ in repo.calls].count("read_sales") == 1

    repo.calls.clear()
    apetite = provider.load_for(("demanda", "fluxo"))
    assert set(apetite.snapshots) == {"demanda", "fluxo"}
    assert [name for name, _ in repo.calls] == ["read_redemptions"]
    assert apetite.snapshots["demanda"] == general.snapshots["demanda"]

    repo.calls.clear()
    repo.inner.replace_sales(
        [_sale("Tesouro Selic 2029", "2026-12-19", "20")],
        SourceMetadata(
            source_key="vendas",
            import_sha256="novo",
            last_data_date="2026-12-19",
        ),
    )
    provider.load_for(("demanda",))
    assert [name for name, _ in repo.calls] == ["read_sales"]
