"""Parsing e validação de valores decimais do Tesouro Direto."""

from __future__ import annotations

import unicodedata
from decimal import Decimal, InvalidOperation

from b3_selic_pre.application.tesouro._errors import TesouroDataError

TESOURO_DECIMAL_SCALE = 2
TESOURO_PU_SCALE = 6
_INT64_MAX = 2**63 - 1
_TESOURO_DECIMAL_MAX_LENGTH = 64


def _normalized_column(column: str) -> str:
    decomposed = unicodedata.normalize("NFKD", column)
    without_marks = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return " ".join(without_marks.casefold().split())


def scale_for_column(column: str) -> int:
    """Return the decimal scale prescribed for a Tesouro CSV column."""
    if _normalized_column(column) == "pu":
        return TESOURO_PU_SCALE
    return TESOURO_DECIMAL_SCALE


def _max_for_scale(scale: int) -> Decimal:
    return Decimal(_INT64_MAX) / (Decimal(10) ** scale)


def parse_decimal(
    value: str,
    line: int,
    column: str,
    scale: int | None = None,
) -> Decimal:
    """Parse a Brazilian decimal and reject non-finite/scale/limit."""
    raw = value.strip()
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    if not raw or len(raw) > _TESOURO_DECIMAL_MAX_LENGTH:
        raise _invalid(line, column, value)
    try:
        number = Decimal(raw)
    except (InvalidOperation, ValueError) as exc:
        raise _invalid(line, column, value) from exc
    _validate_number(
        number,
        line,
        column,
        value,
        scale if scale is not None else scale_for_column(column),
    )
    return number


def _invalid(line: int, column: str, value: str) -> TesouroDataError:
    return TesouroDataError(
        f"Linha {line}, coluna '{column}': valor inválido '{value}'."
    )


def _validate_number(
    number: Decimal,
    line: int,
    column: str,
    original: str,
    scale: int,
) -> None:
    if not number.is_finite():
        raise TesouroDataError(
            f"Linha {line}, coluna '{column}': valor não finito '{original}'."
        )
    exponent = number.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -scale:
        raise TesouroDataError(
            f"Linha {line}, coluna '{column}': valor fora da escala "
            f"'{original}'."
        )
    if abs(number) > _max_for_scale(scale):
        raise TesouroDataError(
            f"Linha {line}, coluna '{column}': valor fora do limite "
            f"'{original}'."
        )


__all__ = [
    "TESOURO_DECIMAL_SCALE",
    "TESOURO_PU_SCALE",
    "parse_decimal",
    "scale_for_column",
]
