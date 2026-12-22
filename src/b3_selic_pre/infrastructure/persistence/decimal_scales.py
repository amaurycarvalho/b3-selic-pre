"""Registro central de escalas e política de arredondamento decimal."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

ROUNDING_POLICY = "reject"


class DecimalCodecError(ValueError):
    """Valor decimal inválido para conversão de persistência."""


def require_decimal(value: object) -> Decimal:
    """Require a finite ``Decimal`` and reject ``float`` or other types."""
    if isinstance(value, float) or not isinstance(value, Decimal):
        raise DecimalCodecError(
            "Valor decimal deve ser Decimal; float não é permitido."
        )
    if not value.is_finite():
        raise DecimalCodecError("Valor decimal não finito é proibido.")
    return value


@dataclass(frozen=True)
class FieldScale:
    """Scale and rounding policy registered for a persisted field."""

    scale: int
    rounding: str = ROUNDING_POLICY


FIELD_SCALE_REGISTRY: dict[str, FieldScale] = {
    "tesouro.venda.pu": FieldScale(6),
    "tesouro.venda.quantidade": FieldScale(2),
    "tesouro.venda.valor": FieldScale(2),
    "tesouro.resgate.pu": FieldScale(6),
    "tesouro.resgate.quantidade": FieldScale(2),
    "tesouro.resgate.valor": FieldScale(2),
    "tesouro.estoque.pu": FieldScale(6),
    "tesouro.estoque.quantidade": FieldScale(2),
    "tesouro.estoque.valor_estoque": FieldScale(2),
    "tesouro.estoque_btd.valor_estoque": FieldScale(2),
    "b3_selic_rates.rate": FieldScale(2),
}

MARKET_SERIES_SCALES: dict[str, FieldScale] = {
    "usd_brl": FieldScale(4),
    "dol_front": FieldScale(7),
    "xau_usd": FieldScale(12),
    "gold_brl_g": FieldScale(4),
    "reserves_usd": FieldScale(2),
    "m2": FieldScale(2),
}

SCALES = FIELD_SCALE_REGISTRY


def validate_scale(scale: int) -> int:
    """Return a valid non-negative integer scale or raise."""
    if isinstance(scale, bool) or not isinstance(scale, int) or scale < 0:
        raise DecimalCodecError(f"Escala decimal inválida: {scale!r}.")
    return scale


def scale_for(field: str, series: str | None = None) -> int:
    """Resolve the registered scale for a field or a market series."""
    if field == "market_series":
        return _market_series_scale(series)
    entry = FIELD_SCALE_REGISTRY.get(field)
    if entry is None:
        raise DecimalCodecError(
            f"Campo sem escala registrada: {field!r}."
        )
    return validate_scale(entry.scale)


def _market_series_scale(series: str | None) -> int:
    if not isinstance(series, str) or not series:
        raise DecimalCodecError(
            "Escala ausente para market_series: informe a série."
        )
    entry = MARKET_SERIES_SCALES.get(series)
    if entry is None:
        raise DecimalCodecError(
            f"Série de mercado sem escala registrada: {series!r}."
        )
    return validate_scale(entry.scale)


__all__ = [
    "FIELD_SCALE_REGISTRY",
    "MARKET_SERIES_SCALES",
    "ROUNDING_POLICY",
    "SCALES",
    "DecimalCodecError",
    "FieldScale",
    "require_decimal",
    "scale_for",
    "validate_scale",
]
