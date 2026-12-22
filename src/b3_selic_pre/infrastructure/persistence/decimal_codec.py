"""Conversão decimal exata para persistência, sem uso de ``float``."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, localcontext

from b3_selic_pre.infrastructure.persistence.decimal_scales import (
    FIELD_SCALE_REGISTRY,
    MARKET_SERIES_SCALES,
    ROUNDING_POLICY,
    SCALES,
    DecimalCodecError,
    FieldScale,
    require_decimal,
    scale_for,
    validate_scale,
)
from b3_selic_pre.infrastructure.persistence.decimal_text import (
    from_text,
    to_text,
)

INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1


def _check_int64(value: int) -> int:
    if value < INT64_MIN or value > INT64_MAX:
        raise DecimalCodecError(
            f"Valor fora do limite int64: {value}."
        )
    return value


def _decimal_parts(value: Decimal) -> tuple[bool, int, int]:
    sign, digits, exponent = value.as_tuple()
    coefficient = 0
    for digit in digits:
        coefficient = coefficient * 10 + digit
    return bool(sign), coefficient, int(exponent)


def to_scaled(value: Decimal | None, scale: int) -> int | None:
    """Convert ``Decimal`` to an exact int64 scaled by ``10**scale``."""
    validate_scale(scale)
    if value is None:
        return None
    decimal_value = require_decimal(value)
    sign, coefficient, exponent = _decimal_parts(decimal_value)
    if coefficient == 0:
        return 0
    target_exponent = exponent + scale
    scaled = _scaled_coefficient(coefficient, target_exponent)
    if sign:
        scaled = -scaled
    return _check_int64(scaled)


def _scaled_coefficient(coefficient: int, target_exponent: int) -> int:
    if target_exponent >= 0:
        if target_exponent > 19:
            raise DecimalCodecError("Overflow de int64 na conversão escalada.")
        return coefficient * 10**target_exponent
    divisor_power = -target_exponent
    if divisor_power >= len(str(coefficient)):
        raise DecimalCodecError(
            "Valor excede a escala definida sem arredondamento."
        )
    divisor = 10**divisor_power
    if coefficient % divisor:
        raise DecimalCodecError(
            "Valor excede a escala definida sem arredondamento."
        )
    return coefficient // divisor


def from_scaled(value: int | None, scale: int) -> Decimal | None:
    """Convert an exact scaled int64 back to ``Decimal``."""
    validate_scale(scale)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise DecimalCodecError("Valor escalado deve ser inteiro.")
    _check_int64(value)
    return _scaled_to_decimal(value, scale)


def _scaled_to_decimal(value: int, scale: int) -> Decimal:
    if scale == 0:
        return Decimal(value)
    sign = "-" if value < 0 else ""
    digits = str(abs(value)).rjust(scale + 1, "0")
    return Decimal(f"{sign}{digits[:-scale]}.{digits[-scale:]}")


def to_hybrid(
    value: Decimal | None, scale: int
) -> tuple[int | None, str | None]:
    """Encode a hybrid (scaled integer + canonical original text) pair."""
    return to_scaled(value, scale), to_text(value)


def from_hybrid(
    scaled: int | None,
    original: str | None,
    scale: int,
) -> Decimal | None:
    """Decode a hybrid pair and verify both representations agree."""
    if scaled is None and original is None:
        return None
    if scaled is None or original is None:
        raise DecimalCodecError("Estratégia híbrida inconsistente: nulo parcial.")
    from_scaled_value = from_scaled(scaled, scale)
    from_original_value = from_text(original)
    if from_scaled_value != from_original_value:
        raise DecimalCodecError(
            "Estratégia híbrida inconsistente entre escalado e original."
        )
    return from_original_value


def quantize_explicit(
    value: Decimal,
    scale: int,
    *,
    rounding: str,
) -> Decimal:
    """Round only when the caller supplies an explicit rounding mode."""
    validate_scale(scale)
    decimal_value = require_decimal(value)
    try:
        quantizer = Decimal(1).scaleb(-scale)
        with localcontext() as context:
            context.prec = max(64, len(decimal_value.as_tuple().digits) + 10)
            return decimal_value.quantize(quantizer, rounding=rounding)
    except (InvalidOperation, ValueError) as exc:
        raise DecimalCodecError(
            f"Arredondamento explícito inválido: {rounding!r}."
        ) from exc


__all__ = [
    "FIELD_SCALE_REGISTRY",
    "INT64_MAX",
    "INT64_MIN",
    "MARKET_SERIES_SCALES",
    "ROUNDING_POLICY",
    "SCALES",
    "DecimalCodecError",
    "FieldScale",
    "from_hybrid",
    "from_scaled",
    "from_text",
    "quantize_explicit",
    "scale_for",
    "to_hybrid",
    "to_scaled",
    "to_text",
    "validate_scale",
]
