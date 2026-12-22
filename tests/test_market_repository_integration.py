"""Testes de leitura repository-first e isolamento de falhas de persistência."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.application.market.forecast import FocusExpectation
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketObservation,
)
from b3_selic_pre.domain.market import (
    ATIVO_OURO,
    ATIVO_USD,
    UNIDADE_OURO,
    UNIDADE_USD,
    MarketQuote,
)
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.reserves import FONTE_RESERVAS, UNIDADE_RESERVAS
from b3_selic_pre.infrastructure.m2 import build_m2_services
from b3_selic_pre.infrastructure.market import build_market_services
from b3_selic_pre.infrastructure.reserves import build_reserves_services
from b3_selic_pre.presentation.market_tab import MarketTabController
from b3_selic_pre.presentation.monetario_tab import M2TabController
from b3_selic_pre.presentation.reserves_tab import ReservesTabController


class _Clock:
    def __init__(self, value="2026-10-30T12:00:00+00:00"):
        self.value = datetime.fromisoformat(value)

    def __call__(self):
        return self.value


def _obs(
    series,
    day,
    value,
    source,
    unit,
    method="oficial",
    fetched="2026-10-30T12:00:00+00:00",
):
    return MarketObservation(
        series, day, source, Decimal(value), unit, method, fetched
    )


def _payload_seed(repository):
    repository.write_observations(
        [
            _obs("usd_brl", "2026-10-01", "5.0", "bcb_sgs_1", "BRL/USD"),
            _obs("usd_brl", "2026-10-30", "5.4", "bcb_sgs_1", "BRL/USD"),
            _obs(
                "xau_usd",
                "2026-10-01",
                "2000.0",
                "yahoo_gc_f",
                "USD/oz",
                fetched="2026-10-01T12:00:00+00:00",
            ),
            _obs(
                "xau_usd",
                "2026-10-30",
                "2100.0",
                "yahoo_gc_f",
                "USD/oz",
            ),
            _obs("dol_front", "2026-10-30", "5.5", "dol_front", "BRL/USD"),
        ]
    )


def test_market_repository_first_derives_gold_and_focus_without_network(
    tmp_path,
):
    services = build_market_services(
        tmp_path,
        sgs=object(),
        focus=object(),
        b3=object(),
        gold=object(),
    )
    assert not (tmp_path / "b3-selic-pre.db").exists()
    _payload_seed(services.repository)
    services.repository.upsert_focus_expectations(
        [
            FocusExpectationRecord(
                "Câmbio",
                2027,
                "2026-10-30",
                "mediana",
                "bcb_focus",
                Decimal("5.8"),
                "2026-10-30T12:00:00+00:00",
            )
        ]
    )
    controller = MarketTabController(services, now=_Clock())

    payload = controller.load_cache_only()

    assert payload["series"]["usd"]["itens"]
    assert payload["series"]["ouro"]["itens"]
    gold = payload["series"]["ouro"]
    assert gold["metodo"] == "derivado"
    assert all(item["metodo"] == "derivado" for item in gold["itens"])
    assert payload["indicadores"]["premio_termo"] is not None
    assert payload["indicadores"]["premio_dol"] is not None
    assert payload["previsao"]["usd"]["cenario"] == "Cenário de mercado"
    assert services.repository.read_observations("gold_brl_g") == []
    assert controller._focus()[0].mediana == 5.8
    assert controller._dol().valor == 5.5


def test_market_usd_falls_back_to_b3_and_gold_marks_stale_read_time(
    tmp_path,
):
    services = build_market_services(
        tmp_path, sgs=object(), focus=object(), b3=object(), gold=object()
    )
    services.repository.write_observations(
        [
            _obs("usd_brl", "2026-10-15", "5.3", "b3_bdi", "BRL/USD"),
            _obs("usd_brl", "2026-10-30", "5.4", "b3_bdi", "BRL/USD"),
            _obs(
                "xau_usd",
                "2026-10-20",
                "2000.0",
                "yahoo_gc_f",
                "USD/oz",
                fetched="2026-10-20T12:00:00+00:00",
            ),
        ]
    )
    controller = MarketTabController(
        services, now=_Clock("2026-10-30T18:00:00+00:00")
    )

    payload = controller.load_cache_only()

    usd = payload["series"]["usd"]["itens"]
    assert usd[-1]["origem"] == "B3 BDI"
    gold = payload["series"]["ouro"]["itens"]
    assert gold[-1]["metodo"] == "cache_defasado"
    assert gold[-1]["defasado"] is True
    assert gold[-1]["defasagem_horas"] is not None
    assert services.repository.read_observations("gold_brl_g") == []


def test_market_focus_uses_latest_publication_per_year(tmp_path):
    services = build_market_services(
        tmp_path, sgs=object(), focus=object(), b3=object(), gold=object()
    )
    services.repository.upsert_focus_expectations(
        [
            FocusExpectationRecord(
                "Câmbio",
                2027,
                "2026-10-01",
                "mediana",
                "bcb_focus",
                Decimal("5.1"),
                "t1",
            ),
            FocusExpectationRecord(
                "Câmbio",
                2027,
                "2026-10-30",
                "mediana",
                "bcb_focus",
                Decimal("5.9"),
                "t2",
            ),
        ]
    )
    controller = MarketTabController(services, now=_Clock())

    expectations = controller._focus()

    assert len(expectations) == 1
    assert expectations[0].mediana == 5.9
    assert expectations[0].publication_date == "2026-10-30"


def test_reserves_repository_first_and_refresh_persistence_failure(
    tmp_path,
):
    services = build_reserves_services(
        tmp_path, source=object()
    )
    services.repository.write_observations(
        [
            _obs(
                "reserves_usd",
                "2026-10-29",
                "364540.0",
                "bcb_sgs_13621",
                "USD_milhoes",
            ),
            _obs(
                "reserves_usd",
                "2026-10-30",
                "365000.0",
                "bcb_sgs_13621",
                "USD_milhoes",
            ),
        ]
    )
    controller = ReservesTabController(services, now=_Clock())
    payload = controller.load_cache_only()
    assert [item["valor"] for item in payload["serie"]["itens"]] == [
        364540.0,
        365000.0,
    ]

    class FakeSource:
        def fetch_series(self, inicio, fim):
            return [
                MarketQuote(
                    "2026-10-31",
                    "reservas",
                    366000.0,
                    UNIDADE_RESERVAS,
                    FONTE_RESERVAS,
                    "oficial",
                    "2026-10-31T12:00:00+00:00",
                )
            ]

    controller.services.source = FakeSource()

    def fail(*args, **kwargs):
        raise PersistenceError("banco bloqueado")

    original = services.repository.import_observations
    services.repository.import_observations = fail
    try:
        refreshed = controller.refresh()
    finally:
        services.repository.import_observations = original

    assert refreshed["serie"]["itens"]
    assert refreshed["erros_persistencia"]
    assert refreshed["erro_persistencia"] == "banco bloqueado"
    assert refreshed["erros_fontes"] == []
    assert (tmp_path / "raw" / "bcb_sgs_13621" / "snapshot.json").exists()


def test_m2_repository_first_keeps_both_sources_and_primary_precedence(
    tmp_path,
):
    services = build_m2_services(
        tmp_path, primary=object(), fallback=object()
    )
    services.repository.write_observations(
        [
            _obs(
                "m2",
                "2026-09-01",
                "100.0",
                "bcb_sgs_27842",
                "BRL_mil",
            ),
            _obs(
                "m2",
                "2026-10-01",
                "300.0",
                "bcb_sgs_27810",
                "BRL_mil",
            ),
            _obs(
                "m2",
                "2026-10-01",
                "999.0",
                "bcb_sgs_27842",
                "BRL_mil",
            ),
        ]
    )
    controller = M2TabController(services, now=_Clock())

    payload = controller.load_cache_only()

    by_date = {item["data"]: item for item in payload["serie"]["itens"]}
    assert by_date["2026-09-01"]["origem"] == "BCB SGS 27842"
    assert by_date["2026-10-01"]["valor"] == 300.0
    assert by_date["2026-10-01"]["origem"] == "BCB SGS 27810"
    sources = {
        item.source_key
        for item in services.repository.read_observations("m2")
    }
    assert sources == {"bcb_sgs_27810", "bcb_sgs_27842"}


def test_m2_refresh_persistence_failure_preserves_raw_and_result(tmp_path):
    class FakeSource:
        def fetch_series(self, inicio, fim):
            return [
                MarketQuote(
                    "2026-10-01",
                    ATIVO_M2,
                    300.0,
                    UNIDADE_M2,
                    FONTE_M2_PRIMARIA,
                    METODO_M2,
                    "2026-10-30T12:00:00+00:00",
                )
            ]

    class Empty:
        def fetch_series(self, inicio, fim):
            return []

    services = build_m2_services(
        tmp_path, primary=FakeSource(), fallback=Empty()
    )
    controller = M2TabController(services, now=_Clock())

    def fail(*args, **kwargs):
        raise PersistenceError("disco cheio")

    services.repository.import_observations = fail
    result = controller.refresh(force=True)

    assert result["serie"]["itens"]
    assert result["erros_persistencia"]
    assert result["erros_fontes"] == []
    assert (
        tmp_path / "raw" / "bcb_sgs_27810" / "snapshot.json"
    ).exists()


def test_market_refresh_persistence_failure_preserves_raw_and_result(
    tmp_path,
):
    class FakeSgs:
        def fetch_series(self, inicio, fim):
            return [
                MarketQuote(
                    "2026-10-30",
                    ATIVO_USD,
                    5.4,
                    UNIDADE_USD,
                    "BCB SGS 1",
                    "oficial",
                    "2026-10-30T12:00:00+00:00",
                )
            ]

    class Empty:
        def fetch_historical_exchange(self, inicio, fim):
            return []

        def fetch_dol(self, ticker, inicio, fim):
            return []

        def fetch_expectations(self):
            return []

        def fetch_series(self):
            return []

    services = build_market_services(
        tmp_path,
        sgs=FakeSgs(),
        b3=Empty(),
        focus=Empty(),
        gold=Empty(),
    )
    controller = MarketTabController(services, now=_Clock())

    def fail(*args, **kwargs):
        raise PersistenceError("banco ocupado")

    services.repository.import_observations = fail
    result = controller.refresh()

    assert result["series"]["usd"]["itens"]
    assert result["erros_persistencia"]
    assert result["erros_fontes"] == []
    assert (tmp_path / "raw" / "bcb_sgs_1" / "2026-10-30.json").exists()


def test_factories_mount_lazy_repository_and_bridge_by_default(tmp_path):
    for factory, dirname in (
        (build_market_services, "m"),
        (build_reserves_services, "r"),
        (build_m2_services, "x"),
    ):
        services = factory(tmp_path / dirname)
        assert services.repository.__class__.__name__ == "SqliteMarketRepository"
        assert services.bridge is not None
        assert services.importer is not None
        assert not (tmp_path / dirname / "b3-selic-pre.db").exists()


def test_market_bridge_reuses_signature_and_detects_real_changes(
    tmp_path, monkeypatch
):
    from b3_selic_pre.domain.market import UNIDADE_USD, ATIVO_USD
    from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache
    import b3_selic_pre.infrastructure.persistence.market_bridge as mb

    raw = MarketRawCache(tmp_path)
    quote = MarketQuote(
        "2026-10-30",
        ATIVO_USD,
        5.4,
        UNIDADE_USD,
        "BCB SGS 1",
        "oficial",
        "2026-10-30T12:00:00+00:00",
    )
    raw.write_quote("bcb_sgs_1", quote)
    services = build_market_services(
        tmp_path, sgs=object(), focus=object(), b3=object(), gold=object()
    )
    bridge = services.bridge
    calls = []
    real = mb._raw_signature

    def counted(raw_dir):
        calls.append(1)
        return real(raw_dir)

    monkeypatch.setattr(mb, "_raw_signature", counted)
    assert bridge.ensure_ready(services.repository) is True
    assert calls == [1]
    assert bridge.ensure_ready(services.repository) is True
    assert calls == [1]

    raw.write_quote(
        "bcb_sgs_1",
        MarketQuote(
            "2026-10-31",
            ATIVO_USD,
            5.5,
            UNIDADE_USD,
            "BCB SGS 1",
            "oficial",
            "2026-10-31T12:00:00+00:00",
        ),
    )
    assert bridge.ensure_ready(services.repository) is True
    assert calls == [1, 1]
    assert [
        item.reference_date
        for item in services.repository.read_observations("usd_brl")
    ] == ["2026-10-30", "2026-10-31"]
