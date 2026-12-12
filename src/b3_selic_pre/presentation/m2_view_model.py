"""View-model headless da aba Monetário (agregado M2)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from b3_selic_pre.application.m2.config import JANELAS, meses_janela
from b3_selic_pre.application.m2.series import accumulated_variation
from b3_selic_pre.domain.m2 import ATIVO_M2, METODO_M2, UNIDADE_M2
from b3_selic_pre.domain.market import MarketQuote

STATUS_INFO = "info"
STATUS_WARNING = "warning"
STATUS_SUCCESS = "success"
EMPTY_MESSAGE = (
    "Sem dados de M2 em cache. Use Atualizar para buscar o BCB SGS 27810."
)
JANELA_LABELS = {
    "6m": "6 meses",
    "1a": "1 ano",
    "3a": "3 anos",
    "5a": "5 anos",
    "10a": "10 anos",
}


@dataclass
class M2Options:
    """Opções de visualização da aba Monetário."""

    janela: str = "1a"
    base100: bool = False

    def set_janela(self: M2Options, value: str) -> None:
        """Select one of the supported monthly windows."""
        if value in JANELAS:
            self.janela = value

    def set_base100(self: M2Options, value: bool) -> None:
        """Toggle the normalized base-100 visualization."""
        self.base100 = bool(value)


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
    return quotes


def _format_percent(value: object) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    return f"{value:.1f}%"


def _format_trillion(value: object) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    return f"R$ {value:.2f} tri"


@dataclass
class M2ViewModel:
    """Estado derivado do payload do M2 para a GUI."""

    payload: dict[str, Any]
    options: M2Options = field(default_factory=M2Options)
    status_text: str = ""
    status_kind: str = STATUS_INFO
    empty_message: str | None = None
    source_errors: tuple[str, ...] = ()
    acumulado_janela: float | None = None

    @property
    def has_data(self: M2ViewModel) -> bool:
        """Return whether the series has items."""
        return bool(_items(self.payload))

    @property
    def indicators(self: M2ViewModel) -> dict[str, Any]:
        """Return the serialized M2 indicators."""
        return _as_dict(self.payload.get("indicadores"))

    @property
    def latest_data_date(self: M2ViewModel) -> str | None:
        """Return the newest data date in the payload."""
        value = self.payload.get("latest_data_date")
        return value if isinstance(value, str) else None

    @property
    def window(self: M2ViewModel) -> tuple[str, str]:
        """Return the payload window as a pair."""
        window = _as_dict(self.payload.get("janela"))
        return str(window.get("inicio", "")), str(window.get("fim", ""))


def _status_text(
    view: M2ViewModel,
    source_errors: tuple[str, ...],
) -> str:
    indicators = view.indicators
    parts = [
        f"Fonte: {view.payload.get('source') or view.payload.get('origem') or 'BCB SGS 27810'}",
        f"Último dado: {view.latest_data_date or '-'}",
    ]
    level = _format_trillion(indicators.get("nivel_atual"))
    if level:
        parts.append(f"Nível: {level}")
    yoy = _format_percent(indicators.get("var_12m"))
    if yoy:
        parts.append(f"YoY: {yoy}")
    mom = _format_percent(indicators.get("var_1m"))
    if mom:
        parts.append(f"Mês: {mom}")
    accumulated = _format_percent(view.acumulado_janela)
    if accumulated:
        parts.append(
            f"Janela {JANELA_LABELS[view.options.janela]}: {accumulated}"
        )
    if view.options.base100:
        parts.append("Base 100")
    if source_errors:
        parts.append(f"Fontes com falha: {', '.join(source_errors)}")
    return " • ".join(parts)


def build_view_model(
    payload: dict[str, Any],
    options: M2Options | None = None,
    source_errors: tuple[str, ...] = (),
) -> M2ViewModel:
    """Build the GUI view-model from an M2 payload."""
    options = options or M2Options()
    if not _items(payload):
        return M2ViewModel(
            payload=payload,
            options=options,
            status_text=EMPTY_MESSAGE,
            status_kind=STATUS_WARNING,
            empty_message=EMPTY_MESSAGE,
            source_errors=source_errors,
        )
    view = M2ViewModel(
        payload=payload,
        options=options,
        source_errors=source_errors,
        acumulado_janela=accumulated_variation(
            _quotes(payload), meses_janela(options.janela)
        ),
    )
    view.status_text = _status_text(view, source_errors)
    view.status_kind = STATUS_WARNING if source_errors else STATUS_SUCCESS
    return view


__all__ = [
    "EMPTY_MESSAGE",
    "JANELA_LABELS",
    "STATUS_INFO",
    "STATUS_SUCCESS",
    "STATUS_WARNING",
    "M2Options",
    "M2ViewModel",
    "build_view_model",
]
