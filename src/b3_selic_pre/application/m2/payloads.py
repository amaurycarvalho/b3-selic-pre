"""Payloads estruturados da série e dos indicadores do M2."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from b3_selic_pre.application.m2.parsing import sort_points
from b3_selic_pre.application.m2.series import normalize_base100, shift_months
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
    UNIDADE_M2_INDICE,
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


def _items(serie: object) -> list[dict[str, object]]:
    items = serie.get("itens") if isinstance(serie, dict) else None
    return [
        item for item in (items if isinstance(items, list) else [])
        if isinstance(item, dict)
    ]


def _in_window(
    item: dict[str, object], inicio: str | None, fim: str | None
) -> bool:
    day = str(item.get("data"))
    if inicio is not None and day < inicio:
        return False
    return not (fim is not None and day > fim)


def _window(
    payload: Mapping[str, object],
    items: list[dict[str, object]],
    inicio: str | None,
    fim: str | None,
) -> dict[str, str]:
    window = dict(payload.get("janela") or {})
    window["inicio"] = inicio or str(items[0].get("data"))
    window["fim"] = fim or str(items[-1].get("data"))
    return window


def _filtered_serie(
    serie: object,
    items: list[dict[str, object]],
    window: dict[str, str],
) -> dict[str, object]:
    if isinstance(serie, dict):
        return {**serie, "itens": items, "janela": window}
    return series_payload([], window)


def filter_payload_window(
    payload: Mapping[str, object],
    inicio: str | None = None,
    fim: str | None = None,
) -> dict[str, Any] | None:
    """Filter the serialized M2 series by an inclusive date window."""
    serie = payload.get("serie")
    items = [
        item for item in _items(serie) if _in_window(item, inicio, fim)
    ]
    if not items:
        return None
    window = _window(payload, items, inicio, fim)
    filtered_serie = _filtered_serie(serie, items, window)
    return {
        **payload,
        "janela": window,
        "serie": filtered_serie,
        "series": {ATIVO_M2: filtered_serie},
    }


def _quotes_from_items(
    items: Sequence[Mapping[str, object]],
) -> list[MarketQuote]:
    quotes: list[MarketQuote] = []
    for item in items:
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


def base100_payload(
    payload: Mapping[str, object],
) -> dict[str, Any] | None:
    """Return the payload with its series normalized to 100 at the first point."""
    serie = payload.get("serie")
    normalized = normalize_base100(_quotes_from_items(_items(serie)))
    if not normalized:
        return None
    window = payload.get("janela")
    window = dict(window) if isinstance(window, Mapping) else {}
    filtered_serie = {
        **(serie if isinstance(serie, dict) else {}),
        "itens": [quote_payload(point) for point in normalized],
        "janela": window,
        "unidade": UNIDADE_M2_INDICE,
    }
    return {
        **payload,
        "serie": filtered_serie,
        "series": {ATIVO_M2: filtered_serie},
    }


def missing_dates(
    payload: Mapping[str, object], inicio: str, fim: str
) -> list[str]:
    """List monthly dates without data between two ISO dates."""
    present = {
        str(item.get("data")) for item in _items(payload.get("serie"))
    }
    try:
        start = date.fromisoformat(inicio)
        end = date.fromisoformat(fim)
    except (TypeError, ValueError):
        return []
    current = date(start.year, start.month, 1)
    if current < start:
        current = shift_months(current, 1)
    missing: list[str] = []
    while current <= end:
        if current.isoformat() not in present:
            missing.append(current.isoformat())
        current = shift_months(current, 1)
    return missing


__all__ = [
    "ORIGEM_M2",
    "base100_payload",
    "empty_payload",
    "filter_payload_window",
    "indicators_payload",
    "m2_payload",
    "missing_dates",
    "quote_payload",
    "series_payload",
]
