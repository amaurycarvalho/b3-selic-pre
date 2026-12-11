"""Parsing e normalização dos pontos do BCB SGS do M2."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import datetime

from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote


def _parse_br(value: str) -> str:
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat()


def parse_value(value: object) -> float | None:
    """Parse a BCB numeric string with Brazilian or plain separators."""
    if value is None:
        return None
    text = str(value).strip()
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        parsed = float(text)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _rows(payload: object) -> list[object]:
    if isinstance(payload, (bytes, str)):
        try:
            decoded = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
            return []
        return decoded if isinstance(decoded, list) else []
    return list(payload) if isinstance(payload, list) else []


def sort_points(points: Sequence[MarketQuote]) -> list[MarketQuote]:
    """Return valid, finite points sorted by date."""
    valid = [
        point
        for point in points
        if point.data and math.isfinite(point.valor)
    ]
    return sorted(valid, key=lambda point: point.data)


def parse_m2_sgs(
    payload: object,
    source: str = FONTE_M2_PRIMARIA,
    extraido_em: str = "",
) -> list[MarketQuote]:
    """Parse an SGS M2 JSON fixture into quotes in thousands of reais."""
    quotes: list[MarketQuote] = []
    for row in _rows(payload):
        if not isinstance(row, Mapping):
            continue
        raw_date = row.get("data")
        valor = parse_value(row.get("valor"))
        if not isinstance(raw_date, str) or valor is None:
            continue
        try:
            day = _parse_br(raw_date)
        except ValueError:
            continue
        quotes.append(
            MarketQuote(
                data=day,
                ativo=ATIVO_M2,
                valor=valor,
                unidade=UNIDADE_M2,
                origem=source,
                metodo=METODO_M2,
                extraido_em=extraido_em,
            )
        )
    return sort_points(quotes)


__all__ = ["parse_m2_sgs", "parse_value", "sort_points"]
