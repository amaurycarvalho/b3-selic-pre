"""Testes das tools MCP do agregado M2, somente leitura."""

from datetime import date

import pytest

from b3_selic_pre.application.mcp_services import DomainError
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.infrastructure.m2 import build_m2_services
from b3_selic_pre.presentation.mcp import m2_handlers as handlers
from b3_selic_pre.presentation.mcp import tools
from b3_selic_pre.presentation.mcp.catalog import TOOL_DEFINITIONS
from b3_selic_pre.presentation.mcp.context import ToolContext
from b3_selic_pre.presentation.mcp.protocol import InvalidParams
from b3_selic_pre.presentation.monetario_tab import M2TabController


class FakeSource:
    def __init__(self, points):
        self.points = points

    def fetch_series(self, inicio, fim):
        return [point for point in self.points if inicio <= point.data <= fim]


class BrokenSource:
    def fetch_series(self, *args, **kwargs):
        raise AssertionError("rede não permitida")


class _Clock:
    def __call__(self):
        from datetime import datetime

        return datetime.fromisoformat("2026-10-30T12:00:00+00:00")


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


def _monthly(count=25, start="2024-10-01", base=5_000_000_000.0):
    year, month = (int(part) for part in start.split("-")[:2])
    points = []
    for index in range(count):
        total = year * 12 + month - 1 + index
        current_year, month_index = divmod(total, 12)
        points.append(
            _quote(
                date(current_year, month_index + 1, 1).isoformat(),
                base + index * 10_000_000.0,
            )
        )
    return points


def _setup(tmp_path, points=None):
    services = build_m2_services(
        tmp_path,
        primary=FakeSource(points if points is not None else _monthly()),
        fallback=FakeSource([]),
    )
    controller = M2TabController(services, now=_Clock())
    controller.refresh(force=True)
    context = ToolContext(
        cache=None,
        settings_factory=lambda: None,
        m2_services=services,
    )
    return services, controller, context


def test_catalog_lists_m2_tools_as_read_only():
    names = {tool["name"] for tool in TOOL_DEFINITIONS}
    assert {"m2_serie", "m2_indicadores", "m2_exportar"} <= names
    for tool in TOOL_DEFINITIONS:
        if str(tool["name"]).startswith("m2_"):
            annotations = tool["annotations"]
            assert annotations["readOnlyHint"] is True
            assert annotations["openWorldHint"] is False
            assert annotations["idempotentHint"] is True


def test_m2_serie_filters_window_and_has_provenance(tmp_path):
    _, _, ctx = _setup(tmp_path)

    result = handlers.m2_serie({}, ctx)

    assert result["itens"]
    assert result["janela"]["fim"] == "2026-10-01"
    first = result["itens"][0]
    assert {
        "data",
        "valor",
        "unidade",
        "origem",
        "metodo",
        "extraido_em",
    } <= set(first)


def test_m2_serie_three_years_and_pagination(tmp_path):
    _, _, ctx = _setup(tmp_path)

    twelve = handlers.m2_serie({"limite": 500}, ctx)
    three = handlers.m2_serie({"janela": "3a", "limite": 500}, ctx)
    page = handlers.m2_serie({"limite": 3}, ctx)

    assert len(twelve["itens"]) < len(three["itens"])
    assert len(page["itens"]) == 3
    assert page["nextCursor"]


def test_m2_serie_base100(tmp_path):
    _, _, ctx = _setup(tmp_path)

    result = handlers.m2_serie({"base100": True}, ctx)

    assert result["itens"][0]["valor"] == 100.0
    assert result["itens"][0]["unidade"] == "indice_base_100"
    assert result["itens"][-1]["valor"] > 100.0


def test_m2_serie_invalid_inputs(tmp_path):
    _, _, ctx = _setup(tmp_path)

    with pytest.raises(DomainError):
        handlers.m2_serie(
            {"inicio": "2026-12-31", "fim": "2026-01-01"}, ctx
        )
    with pytest.raises(InvalidParams):
        handlers.m2_serie({"janela": "2a"}, ctx)
    with pytest.raises(InvalidParams):
        handlers.m2_serie({"base100": "sim"}, ctx)


def test_m2_indicadores_returns_metrics_and_accumulated(tmp_path):
    _, _, ctx = _setup(tmp_path)

    result = handlers.m2_indicadores({}, ctx)

    assert result["nivel_atual"] is not None
    assert result["var_1m"] is not None
    assert result["var_12m"] is not None
    assert result["acumulado_janela"] is not None
    assert result["acumulado"] == result["acumulado_janela"]


def test_m2_indicadores_sem_dados(tmp_path):
    services, _, _ = _setup(tmp_path, points=[])
    ctx = ToolContext(
        cache=None,
        settings_factory=lambda: None,
        m2_services=services,
    )

    with pytest.raises(DomainError) as exc:
        handlers.m2_indicadores({}, ctx)
    assert exc.value.motivo == "sem_dados"


def test_m2_exportar_csv_json_and_missing_dates(tmp_path):
    points = [
        _quote("2026-07-01", 350.0),
        _quote("2026-08-01", 360.0),
        _quote("2026-10-01", 370.0),
    ]
    _, _, ctx = _setup(tmp_path, points=points)

    csv = handlers.m2_exportar(
        {"inicio": "2026-07-01", "fim": "2026-10-01"}, ctx
    )
    as_json = handlers.m2_exportar({"formato": "json"}, ctx)

    assert csv["nome"] == "m2-serie.csv"
    assert csv["content_type"] == "text/csv"
    assert csv["conteudo"].startswith("DATA;VALOR;UNIDADE;ORIGEM;METODO")
    assert csv["datas_indisponiveis"] == ["2026-09-01"]
    assert as_json["nome"] == "m2.json"
    assert as_json["content_type"] == "application/json"
    assert '"indicadores"' in as_json["conteudo"]


def test_m2_exportar_sem_dados(tmp_path):
    services, _, _ = _setup(tmp_path, points=[])
    ctx = ToolContext(
        cache=None,
        settings_factory=lambda: None,
        m2_services=services,
    )

    with pytest.raises(DomainError) as exc:
        handlers.m2_exportar({}, ctx)
    assert exc.value.motivo == "sem_dados"


def test_m2_tools_are_registered_and_do_not_write_or_use_network(
    tmp_path,
):
    services, _, ctx = _setup(tmp_path)
    services.primary = BrokenSource()
    services.fallback = BrokenSource()
    before = sorted(
        path.relative_to(tmp_path) for path in tmp_path.rglob("*")
    )

    assert tools.call_tool("m2_serie", {}, ctx)["itens"]
    assert tools.call_tool("m2_indicadores", {}, ctx)["nivel_atual"]
    assert tools.call_tool("m2_exportar", {}, ctx)["conteudo"]

    after = sorted(
        path.relative_to(tmp_path) for path in tmp_path.rglob("*")
    )
    assert before == after
