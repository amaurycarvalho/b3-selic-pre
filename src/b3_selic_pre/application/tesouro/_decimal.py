"""Parsing e validação de valores decimais do Tesouro Direto."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from b3_selic_pre.application.tesouro._errors import TesouroDataError

TESOURO_DECIMAL_SCALE = 2
_TESOURO_DECIMAL_MAX = Decimal("92233720368547758.07")
_TESOURO_DECIMAL_MAX_LENGTH = 64


def parse_decimal(value: str, line: int, column: str) -> Decimal:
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
    _validate_number(number, line, column, value)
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
) -> None:
    if not number.is_finite():
        raise TesouroDataError(
            f"Linha {line}, coluna '{column}': valor não finito '{original}'."
        )
    exponent = number.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -TESOURO_DECIMAL_SCALE:
        raise TesouroDataError(
            f"Linha {line}, coluna '{column}': valor fora da escala "
            f"'{original}'."
        )
    if abs(number) > _TESOURO_DECIMAL_MAX:
        raise TesouroDataError(
            f"Linha {line}, coluna '{column}': valor fora do limite "
            f"'{original}'."
        )


__all__ = ["TESOURO_DECIMAL_SCALE", "parse_decimal"]
