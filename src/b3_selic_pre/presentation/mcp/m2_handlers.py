"""Handlers MCP das tools do agregado monetário M2."""

from __future__ import annotations

from datetime import date

from b3_selic_pre.application import mcp_services
from b3_selic_pre.application.m2.config import meses_janela
from b3_selic_pre.application.m2.export import series_csv_from_payload
from b3_selic_pre.application.m2.payloads import (
    base100_payload,
    filter_payload_window,
    missing_dates,
)
from b3_selic_pre.application.m2.series import (
    accumulated_variation,
    shift_months,
)
from b3_selic_pre.application.market.export import format_market_json
from b3_selic_pre.domain.m2 import ATIVO_M2, METODO_M2, UNIDADE_M2
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.presentation.mcp import m2_tool_inputs as m2_inputs
from b3_selic_pre.presentation.mcp import market_tool_inputs as market_inputs
from b3_selic_pre.presentation.mcp import tool_inputs as inputs
from b3_selic_pre.presentation.mcp.context import ToolContext
from b3_selic_pre.presentation.monetario_tab import M2TabController


def _controller(ctx: ToolContext) -> M2TabController:
    services = getattr(ctx, "m2_services", None)
    if services is None:
        raise mcp_services.DomainError(
            "cache_vazio",
            "Não há leitor de cache do M2 disponível.",
            "Reinicie o servidor MCP para preparar o leitor do M2.",
        )
    return M2TabController(services)


def _payload(ctx: ToolContext) -> dict[str, object]:
    payload = _controller(ctx).load_cache_only()
    if not _items(payload):
        raise mcp_services.DomainError(
            "sem_dados",
            "Não há dados de M2 em cache.",
            "Execute `b3-selic-pre m2 --atualizar` para preparar o cache.",
        )
    return payload


def _items(payload: dict[str, object]) -> list[dict[str, object]]:
    serie = payload.get("serie")
    items = serie.get("itens") if isinstance(serie, dict) else None
    return [
        item for item in (items if isinstance(items, list) else [])
        if isinstance(item, dict)
    ]


def _quotes(payload: dict[str, object]) -> list[MarketQuote]:
    quotes: list[MarketQuote] = []
    for item in _items(payload):
        day = item.get("data")
        value = item.get("valor")
        if not isinstance(day, str) or not isinstance(value, (int, float)):
            continue
        quotes.append(
            MarketQuote(
                data=day,
                ativo=ATIVO_M2,
                valor=float(value),
                unidade=str(item.get("unidade") or UNIDADE_M2),
                origem=str(item.get("origem") or ""),
                metodo=str(item.get("metodo") or METODO_M2),
                extraido_em=str(item.get("extraido_em") or ""),
            )
        )
    return quotes


def _default_window(
    payload: dict[str, object], janela: str
) -> tuple[str | None, str | None]:
    latest = payload.get("latest_data_date")
    if not isinstance(latest, str) or not latest:
        items = _items(payload)
        latest = str(items[-1].get("data")) if items else None
    if latest is None:
        return None, None
    try:
        start = shift_months(
            date.fromisoformat(latest), -meses_janela(janela)
        )
    except ValueError:
        return None, None
    return start.isoformat(), latest


def _window(
    args: dict[str, object], payload: dict[str, object]
) -> tuple[str | None, str | None]:
    inicio = market_inputs.market_date(args, "inicio")
    fim = market_inputs.market_date(args, "fim")
    if inicio is not None and fim is not None and inicio > fim:
        raise mcp_services.DomainError(
            "periodo_invalido",
            "inicio não pode ser maior que fim.",
            "Informe um período com inicio <= fim.",
        )
    if inicio is None and fim is None:
        return _default_window(payload, m2_inputs.m2_janela(args))
    return inicio, fim


def _filtered(
    args: dict[str, object], payload: dict[str, object]
) -> tuple[dict[str, object], str | None, str | None]:
    inicio, fim = _window(args, payload)
    filtered = filter_payload_window(payload, inicio, fim)
    if filtered is None:
        raise mcp_services.DomainError(
            "sem_dados",
            "Não há série de M2 em cache para a janela solicitada.",
            "Execute `b3-selic-pre m2 --atualizar` para atualizar o cache.",
        )
    return filtered, inicio, fim


def _base100(
    filtered: dict[str, object],
) -> dict[str, object]:
    normalized = base100_payload(filtered)
    if normalized is None:
        raise mcp_services.DomainError(
            "sem_dados",
            "Não foi possível normalizar a série de M2 para base 100.",
            "Verifique se o primeiro ponto da janela é maior que zero.",
        )
    return normalized


def _indicators(
    args: dict[str, object], payload: dict[str, object]
) -> dict[str, object]:
    indicators = payload.get("indicadores")
    result = dict(indicators) if isinstance(indicators, dict) else {}
    if not result:
        return {}
    try:
        janela = m2_inputs.m2_janela(args)
        filtered, _, _ = _filtered(args, payload)
        accumulated = accumulated_variation(
            _quotes(filtered), meses_janela(janela)
        )
    except mcp_services.DomainError:
        accumulated = None
    if accumulated is not None:
        result["acumulado_janela"] = accumulated
        result["acumulado"] = accumulated
    return result


def m2_serie(
    args: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    """Handle the ``m2_serie`` read-only cache tool."""
    payload = _payload(ctx)
    filtered, _, _ = _filtered(args, payload)
    if m2_inputs.m2_base100(args):
        filtered = _base100(filtered)
    page, next_cursor = mcp_services.paginate(
        _items(filtered), inputs.cursor(args), inputs.limite(args)
    )
    result: dict[str, object] = {
        "janela": filtered.get("janela"),
        "itens": page,
    }
    if next_cursor is not None:
        result["nextCursor"] = next_cursor
    return result


def m2_indicadores(
    args: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    """Handle the ``m2_indicadores`` read-only cache tool."""
    result = _indicators(args, _payload(ctx))
    if not result:
        raise mcp_services.DomainError(
            "sem_dados",
            "Não há indicadores de M2 disponíveis no cache.",
            "Execute `b3-selic-pre m2 --atualizar` para preparar o cache.",
        )
    return result


def m2_exportar(
    args: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    """Handle the ``m2_exportar`` tool without writing files."""
    payload = _payload(ctx)
    filtered, inicio, fim = _filtered(args, payload)
    if m2_inputs.m2_base100(args):
        filtered = _base100(filtered)
    window = filtered.get("janela")
    window = window if isinstance(window, dict) else {}
    missing = missing_dates(
        filtered,
        inicio or str(window.get("inicio", "")),
        fim or str(window.get("fim", "")),
    )
    if m2_inputs.m2_format(args) == "json":
        return {
            "nome": "m2.json",
            "content_type": "application/json",
            "conteudo": format_market_json(filtered),
            "datas_indisponiveis": missing,
        }
    return {
        "nome": "m2-serie.csv",
        "content_type": "text/csv",
        "conteudo": series_csv_from_payload(filtered),
        "datas_indisponiveis": missing,
    }


__all__ = ["m2_exportar", "m2_indicadores", "m2_serie"]
