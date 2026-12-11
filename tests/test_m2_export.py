"""Testes dos formatadores e filtros de exportação do M2."""

from b3_selic_pre.application.m2.export import (
    JSON_FILENAME,
    SERIES_FILENAME,
    SERIES_HEADER,
    format_series_csv,
    json_artifact_from_payload,
    series_artifact,
    series_artifact_from_payload,
    series_csv_from_payload,
)
from b3_selic_pre.application.m2.indicators import compute_indicators
from b3_selic_pre.application.m2.payloads import (
    base100_payload,
    filter_payload_window,
    m2_payload,
    missing_dates,
)
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
    UNIDADE_M2_INDICE,
)
from b3_selic_pre.domain.market import MarketQuote


def _quote(day, value):
    return MarketQuote(
        data=day,
        ativo=ATIVO_M2,
        valor=value,
        unidade=UNIDADE_M2,
        origem=FONTE_M2_PRIMARIA,
        metodo=METODO_M2,
        extraido_em="2026-10-30T12:00:00+00:00",
    )


def _payload():
    points = [
        _quote("2026-07-01", 100.0),
        _quote("2026-08-01", 110.0),
        _quote("2026-10-01", 130.0),
    ]
    window = {"inicio": "2026-07-01", "fim": "2026-10-01"}
    return m2_payload(
        points,
        compute_indicators(points),
        window,
        "Fontes de mercado",
        "2026-10-30T12:00:00",
    )


def test_format_series_csv_and_artifacts():
    payload = _payload()
    points = [
        _quote("2026-07-01", 100.0),
        _quote("2026-08-01", 110.0),
    ]

    text = format_series_csv(points)

    assert text.splitlines()[0] == ";".join(SERIES_HEADER)
    assert text.splitlines()[1] == (
        "2026-07-01;100;BRL_mil;BCB SGS 27810;oficial"
    )
    assert series_artifact(points).name == SERIES_FILENAME
    assert series_artifact_from_payload(payload).name == SERIES_FILENAME
    assert json_artifact_from_payload(payload).name == JSON_FILENAME
    assert series_csv_from_payload(payload).startswith(
        ";".join(SERIES_HEADER)
    )


def test_filter_payload_window_and_missing_dates():
    payload = _payload()

    filtered = filter_payload_window(
        payload, "2026-08-01", "2026-10-01"
    )

    assert filtered is not None
    assert filtered["janela"] == {
        "inicio": "2026-08-01",
        "fim": "2026-10-01",
    }
    assert [
        item["data"] for item in filtered["serie"]["itens"]
    ] == ["2026-08-01", "2026-10-01"]
    assert missing_dates(filtered, "2026-08-01", "2026-10-01") == [
        "2026-09-01"
    ]
    assert filter_payload_window(payload, "2025-01-01", "2025-12-31") is None


def test_base100_payload_normalizes_first_point_and_unit():
    payload = _payload()

    normalized = base100_payload(payload)

    assert normalized is not None
    items = normalized["serie"]["itens"]
    assert items[0]["valor"] == 100.0
    assert items[-1]["valor"] > 100.0
    assert normalized["serie"]["unidade"] == UNIDADE_M2_INDICE
    assert normalized["series"][ATIVO_M2] == normalized["serie"]
    assert normalized["indicadores"] == payload["indicadores"]


def test_base100_payload_returns_none_when_base_is_zero():
    payload = _payload()
    payload["serie"]["itens"][0]["valor"] = 0.0

    assert base100_payload(payload) is None
