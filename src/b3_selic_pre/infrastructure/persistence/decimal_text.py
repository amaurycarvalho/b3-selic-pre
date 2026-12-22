"""Conversão entre ``Decimal`` e texto canônico em ponto fixo."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, localcontext

from b3_selic_pre.infrastructure.persistence.decimal_scales import (
    DecimalCodecError,
    require_decimal,
)


def _decimal_parts(value: Decimal) -> tuple[bool, int, int]:
    sign, digits, exponent = value.as_tuple()
    coefficient = 0
    for digit in digits:
        coefficient = coefficient * 10 + digit
    return bool(sign), coefficient, int(exponent)


def to_text(value: Decimal | None) -> str | None:
    """Convert ``Decimal`` to a canonical fixed-point text representation."""
    if value is None:
        return None
    decimal_value = require_decimal(value)
    sign, coefficient, exponent = _decimal_parts(decimal_value)
    if coefficient == 0:
        return "0"
    digits = str(coefficient).rstrip("0") if exponent < 0 else str(coefficient)
    exponent += len(str(coefficient)) - len(digits)
    text = _fixed_point(digits, exponent)
    return f"-{text}" if sign else text


def _fixed_point(digits: str, exponent: int) -> str:
    if exponent >= 0:
        return digits + "0" * exponent
    point = len(digits) + exponent
    if point > 0:
        return f"{digits[:point]}.{digits[point:]}"
    return f"0.{'0' * (-point)}{digits}"


def from_text(value: str | None) -> Decimal | None:
    """Parse canonical text into a finite ``Decimal``."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise DecimalCodecError("Texto decimal inválido.")
    try:
        with localcontext() as context:
            context.prec = max(64, len(value) + 10)
            parsed = Decimal(value.strip())
    except (InvalidOperation, ValueError) as exc:
        raise DecimalCodecError(f"Texto decimal inválido: {value!r}.") from exc
    return require_decimal(parsed)


__all__ = ["from_text", "to_text"]
