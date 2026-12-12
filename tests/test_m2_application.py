"""Testes dos serviços de aplicação do agregado monetário M2."""

import json

from b3_selic_pre.application.m2.config import M2Config, meses_janela
from b3_selic_pre.application.m2.hashing import (
    points_hash,
    snapshot_hash,
)
from b3_selic_pre.application.m2.indicators import (
    compute_indicators,
    point_on_or_before,
    variation,
)
from b3_selic_pre.application.m2.parsing import (
    parse_m2_sgs,
    parse_value,
)
from b3_selic_pre.application.m2.payloads import (
    empty_payload,
    indicators_payload,
    m2_payload,
    series_payload,
)
from b3_selic_pre.application.m2.series import (
    accumulated_variation,
    filter_window,
    incremental_start,
    merge_points,
    merge_primary_fallback,
    normalize_base100,
    retained_points,
    shift_months,
    window_bounds,
)
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    UNIDADE_M2,
    UNIDADE_M2_INDICE,
)
from b3_selic_pre.domain.market import MarketQuote
from datetime import date


def _quote(
    day: str,
    value: float,
    source: str = FONTE_M2_PRIMARIA,
) -> MarketQuote:
    return MarketQuote(
        data=day,
        ativo=ATIVO_M2,
        valor=value,
        unidade=UNIDADE_M2,
        origem=source,
        metodo="oficial",
        extraido_em="2026-10-30T12:00:00+00:00",
    )


def _monthly(count: int, start: str = "2015-01-01") -> list[MarketQuote]:
    year, month = (int(part) for part in start.split("-")[:2])
    points: list[MarketQuote] = []
    value = 5_000_000_000.0
    for index in range(count):
        total = year * 12 + month - 1 + index
        current_year, month_index = divmod(total, 12)
        points.append(
            _quote(
                date(current_year, month_index + 1, 1).isoformat(),
                value + index * 10_000_000.0,
            )
        )
    return points


def test_config_defaults_and_mapping():
    default = M2Config()
    assert default.janela == "1a"
    assert default.sobreposicao_meses == 1
    assert default.retencao_anos == 12
    assert default.ttl_mes_corrente_dias == 7
    assert default.meses() == 12

    custom = M2Config.from_mapping(
        {
            "janela": "10a",
            "sobreposicao_meses": 2,
            "cache": {"retencao_anos": 15, "ttl_mes_corrente_dias": 3},
            "schema_version": 2,
        }
    )
    assert custom.janela == "10a"
    assert custom.meses() == 120
    assert custom.sobreposicao_meses == 2
    assert custom.retencao_anos == 15
    assert custom.ttl_mes_corrente_dias == 3
    assert custom.parametros()["schema_version"] == 2

    invalid = M2Config.from_mapping({"janela": "2a"})
    assert invalid.janela == "1a"
    assert meses_janela("10a") == 120
    assert meses_janela("invalida") == 12


def test_parse_m2_sgs_normalizes_dates_values_and_source():
    payload = json.dumps(
        [
            {"data": "01/10/2026", "valor": "7910949081"},
            {"data": "01/09/2026", "valor": "7876587639"},
            {"data": "invalida", "valor": "1"},
            {"data": "01/08/2026", "valor": "x"},
        ]
    )

    primary = parse_m2_sgs(payload, source=FONTE_M2_PRIMARIA)
    fallback = parse_m2_sgs(payload, source=FONTE_M2_FALLBACK)

    assert [point.data for point in primary] == ["2026-09-01", "2026-10-01"]
    assert primary[-1].valor == 7910949081
    assert primary[-1].origem == FONTE_M2_PRIMARIA
    assert primary[0].valor == 7876587639
    assert fallback[0].origem == FONTE_M2_FALLBACK
    assert parse_value("1.234,5") == 1234.5
    assert parse_value("n/a") is None


def test_merge_primary_wins_and_fallback_fills_gaps():
    fallback = [
        _quote("2026-08-01", 1.0, FONTE_M2_FALLBACK),
        _quote("2026-09-01", 2.0, FONTE_M2_FALLBACK),
    ]
    primary = [
        _quote("2026-09-01", 20.0),
        _quote("2026-10-01", 30.0),
    ]

    merged = merge_primary_fallback(primary, fallback)

    assert [point.data for point in merged] == [
        "2026-08-01",
        "2026-09-01",
        "2026-10-01",
    ]
    by_date = {point.data: point for point in merged}
    assert by_date["2026-08-01"].origem == FONTE_M2_FALLBACK
    assert by_date["2026-09-01"].valor == 20.0
    assert by_date["2026-09-01"].origem == FONTE_M2_PRIMARIA


def test_merge_revisions_and_retention_window():
    existing = [_quote("2010-01-01", 1.0), _quote("2026-09-01", 2.0)]
    incoming = [_quote("2026-09-01", 3.0), _quote("2026-10-01", 4.0)]

    merged = merge_points(existing, incoming)
    assert {point.data: point.valor for point in merged}["2026-09-01"] == 3.0
    assert merged[-1].data == "2026-10-01"

    retained = retained_points(_monthly(160), "2026-09-01")
    assert retained
    assert all(
        date.fromisoformat(point.data) >= date(2014, 9, 1)
        for point in retained
    )


def test_windows_incremental_and_base100():
    points = _monthly(30)
    assert shift_months(date(2026, 3, 31), -1) == date(2026, 2, 28)
    start, end = window_bounds(points, 12)
    assert start == "2016-06-01"
    assert end == "2017-06-01"
    assert len(filter_window(points, start, end)) == 13
    assert incremental_start("2026-10-01", 1) == "2026-09-01"

    base = normalize_base100(points)
    assert base[0].valor == 100.0
    assert base[0].unidade == UNIDADE_M2_INDICE
    assert base[-1].valor > 100.0
    assert normalize_base100([_quote("2026-10-01", 0.0)]) == []


def test_accumulated_and_indicators():
    points = _monthly(25)
    accumulated = accumulated_variation(points, 12)
    assert accumulated is not None
    assert accumulated > 0

    indicators = compute_indicators(points)
    assert indicators.nivel_atual is not None
    assert abs(indicators.nivel_atual - points[-1].valor / 1e9) < 1e-9
    assert indicators.var_1m is not None
    assert indicators.var_12m is not None
    assert indicators.referencia == points[-1].data

    assert variation(points, date.fromisoformat(points[-1].data), 12) is not None
    assert point_on_or_before(points, date(2015, 6, 1)).data == "2015-06-01"


def test_insufficient_history_and_hashing():
    single = [_quote("2026-10-01", 1.0)]
    indicators = compute_indicators(single)
    assert indicators.nivel_atual == 1e-9
    assert indicators.var_1m is None
    assert indicators.var_12m is None
    assert compute_indicators([]).vazio

    points = _monthly(20)
    assert points_hash(points) == points_hash(list(reversed(points)))
    changed = list(points)
    changed[-1] = _quote(changed[-1].data, changed[-1].valor + 1)
    assert points_hash(points) != points_hash(changed)

    config = M2Config()
    assert snapshot_hash(points, config) == snapshot_hash(points, config)
    assert snapshot_hash(points, config) != snapshot_hash(changed, config)
    assert snapshot_hash(points, M2Config(schema_version=2)) != snapshot_hash(
        points, config
    )


def test_payloads_contract_and_empty_state():
    points = _monthly(5)
    indicators = compute_indicators(points)
    window = {"inicio": points[0].data, "fim": points[-1].data}

    serie = series_payload(points, window)
    assert serie["ativo"] == ATIVO_M2
    assert serie["unidade"] == UNIDADE_M2
    assert len(serie["itens"]) == 5

    indicators_data = indicators_payload(indicators)
    assert indicators_data["unidade"] == "BRL_trilhoes"
    assert "nivel_atual" in indicators_data

    payload = m2_payload(
        points, indicators, window, "Fontes de mercado", "2026-10-30T00:00:00"
    )
    assert payload["series"][ATIVO_M2]["itens"] == serie["itens"]
    assert payload["latest_data_date"] == points[-1].data

    empty = empty_payload(window)
    assert empty["serie"]["itens"] == []
    assert empty["indicadores"] == {}
