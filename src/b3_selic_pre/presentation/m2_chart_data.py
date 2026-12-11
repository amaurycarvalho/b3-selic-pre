"""Dados de gráfico headless da aba Monetário (M2)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from b3_selic_pre.application.m2.config import meses_janela
from b3_selic_pre.application.m2.indicators import (
    MILHARES_POR_TRILHAO,
    point_on_or_before,
)
from b3_selic_pre.application.m2.series import (
    accumulated_variation,
    normalize_base100,
    shift_months,
)
from b3_selic_pre.domain.m2 import ATIVO_M2, METODO_M2, UNIDADE_M2
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.presentation.m2_view_model import (
    EMPTY_MESSAGE,
    JANELA_LABELS,
    M2Options,
)

NAN = float("nan")


def _as_dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _items(payload: Mapping[str, object]) -> list[dict[str, Any]]:
    serie = _as_dict(payload.get("serie"))
    items = serie.get("itens")
    return [
        _as_dict(item)
        for item in (items if isinstance(items, list) else [])
    ]


def _quotes(payload: Mapping[str, object]) -> list[MarketQuote]:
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
                unidade=UNIDADE_M2,
                origem=str(item.get("origem") or ""),
                metodo=METODO_M2,
            )
        )
    return sorted(quotes, key=lambda quote: quote.data)


def _slice_window(
    quotes: list[MarketQuote], months: int
) -> list[MarketQuote]:
    if not quotes:
        return []
    latest = date.fromisoformat(quotes[-1].data)
    start = shift_months(latest, -months).isoformat()
    return [quote for quote in quotes if quote.data >= start]


def _yoy(quotes: list[MarketQuote], day: str) -> float:
    try:
        current = date.fromisoformat(day)
    except ValueError:
        return NAN
    target = point_on_or_before(quotes, shift_months(current, -12))
    latest = point_on_or_before(quotes, current)
    if target is None or latest is None or target.valor <= 0:
        return NAN
    return (latest.valor / target.valor - 1) * 100


@dataclass(frozen=True)
class M2ChartData:
    """Chart payload consumed only by the matplotlib renderer."""

    datas: tuple[str, ...] = ()
    valores: tuple[float, ...] = ()
    yoy: tuple[float, ...] = ()
    unidade: str = "R$ trilhões"
    janela: str = "1a"
    base100: bool = False
    nivel_atual: float | None = None
    var_12m: float | None = None
    acumulado: float | None = None
    latest_data_date: str | None = None
    vazio: bool = False
    mensagem: str = ""

    @property
    def janela_label(self: M2ChartData) -> str:
        """Return the human label of the selected window."""
        return JANELA_LABELS.get(self.janela, self.janela)


def _indicator(payload: Mapping[str, object], name: str) -> float | None:
    value = _as_dict(payload.get("indicadores")).get(name)
    return float(value) if isinstance(value, (int, float)) else None


def build_chart_data(
    payload: dict[str, Any],
    options: M2Options | None = None,
) -> M2ChartData:
    """Build chart data for the selected window and base-100 option."""
    options = options or M2Options()
    quotes = _quotes(payload)
    if not quotes:
        return M2ChartData(
            vazio=True,
            mensagem=EMPTY_MESSAGE,
            janela=options.janela,
            base100=options.base100,
        )
    windowed = _slice_window(quotes, meses_janela(options.janela))
    if not windowed:
        return M2ChartData(
            vazio=True,
            mensagem=EMPTY_MESSAGE,
            janela=options.janela,
            base100=options.base100,
        )
    if options.base100:
        normalized = normalize_base100(windowed)
        if not normalized:
            return M2ChartData(
                vazio=True,
                mensagem=EMPTY_MESSAGE,
                janela=options.janela,
                base100=True,
            )
        values = tuple(quote.valor for quote in normalized)
        unidade = "índice (100 no início)"
    else:
        values = tuple(
            quote.valor / MILHARES_POR_TRILHAO for quote in windowed
        )
        unidade = "R$ trilhões"
    return M2ChartData(
        datas=tuple(quote.data for quote in windowed),
        valores=values,
        yoy=tuple(_yoy(quotes, quote.data) for quote in windowed),
        unidade=unidade,
        janela=options.janela,
        base100=options.base100,
        nivel_atual=_indicator(payload, "nivel_atual"),
        var_12m=_indicator(payload, "var_12m"),
        acumulado=accumulated_variation(
            quotes, meses_janela(options.janela)
        ),
        latest_data_date=quotes[-1].data,
    )


__all__ = ["M2ChartData", "build_chart_data"]
