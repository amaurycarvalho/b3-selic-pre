"""Payloads estruturados da série e dos indicadores do M2."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from b3_selic_pre.application.m2.parsing import sort_points
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
    M2Indicators,
)
from b3_selic_pre.domain.market import MarketQuote

ORIGEM_M2 = f"{FONTE_M2_PRIMARIA} + {FONTE_M2_FALLBACK}"


def quote_payload(quote: MarketQuote) -> dict[str, object]:
    """Serialize one M2 point with its provenance."""
    return {
        "data": quote.data,
        "ativo": quote.ativo,
        "valor": quote.valor,
        "unidade": quote.unidade,
        "origem": quote.origem,
        "metodo": quote.metodo,
        "extraido_em": quote.extraido_em,
    }


def series_payload(
    points: Sequence[MarketQuote],
    janela: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Serialize the M2 series, preserving the raw thousands of reais."""
    ordered = sort_points(points)
    window = dict(janela or {})
    if not window and ordered:
        window = {"inicio": ordered[0].data, "fim": ordered[-1].data}
    latest = ordered[-1] if ordered else None
    return {
        "ativo": ATIVO_M2,
        "unidade": UNIDADE_M2,
        "origem": ORIGEM_M2,
        "metodo": METODO_M2,
        "extraido_em": latest.extraido_em if latest else "",
        "janela": window,
        "itens": [quote_payload(point) for point in ordered],
    }


def indicators_payload(
    indicators: M2Indicators,
) -> dict[str, object]:
    """Serialize only the metrics that were computed."""
    payload: dict[str, object] = {"unidade": indicators.unidade}
    for name in ("nivel_atual", "var_1m", "var_12m"):
        value = getattr(indicators, name)
        if value is not None:
            payload[name] = value
    if indicators.referencia is not None:
        payload["data_referencia"] = indicators.referencia
    return payload


def m2_payload(
    points: Sequence[MarketQuote],
    indicators: M2Indicators,
    janela: Mapping[str, str],
    origem: str,
    gerado_em: str,
    latest_data_date: str | None = None,
) -> dict[str, Any]:
    """Build the complete payload shared by GUI, CLI and MCP."""
    ordered = sort_points(points)
    serie = series_payload(ordered, janela)
    latest = latest_data_date or (ordered[-1].data if ordered else None)
    return {
        "janela": dict(janela),
        "serie": serie,
        "series": {ATIVO_M2: serie},
        "indicadores": indicators_payload(indicators),
        "origem": origem,
        "gerado_em": gerado_em,
        "latest_data_date": latest,
    }


def empty_payload(janela: Mapping[str, str]) -> dict[str, Any]:
    """Build the empty state that guides the user to update the cache."""
    return {
        "janela": dict(janela),
        "serie": series_payload([], janela),
        "series": {ATIVO_M2: series_payload([], janela)},
        "indicadores": {},
        "origem": "Cache",
        "gerado_em": "",
        "latest_data_date": None,
    }


__all__ = [
    "ORIGEM_M2",
    "empty_payload",
    "indicators_payload",
    "m2_payload",
    "quote_payload",
    "series_payload",
]
