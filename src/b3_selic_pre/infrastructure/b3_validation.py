"""Validação de entradas externas da B3 antes da persistência."""

from __future__ import annotations

import math
import re

from b3_selic_pre.domain.constants import MAX_B3_RATE_LENGTH

_RATE_PATTERN = re.compile(r"^[+-]?\d{1,4}(?:[.,]\d{1,6})?$")


def validate_rate_text(rate: object, context: str = "rate") -> str:
    """Validate the textual B3 rate format and size, returning the text."""
    if not isinstance(rate, str):
        raise TypeError(f"Campo {context} da B3 deve ser texto.")
    text = rate.strip()
    if not text or len(text) > MAX_B3_RATE_LENGTH:
        raise ValueError(f"Campo {context} da B3 fora do tamanho permitido.")
    if _RATE_PATTERN.fullmatch(text) is None:
        raise ValueError(f"Campo {context} da B3 com formato inválido.")
    return text


def normalize_rate_text(rate: object, context: str = "rate") -> str:
    """Accept JSON numeric rates while still validating format and size."""
    if isinstance(rate, bool) or rate is None:
        raise TypeError(f"Campo {context} da B3 deve ser número ou texto.")
    if isinstance(rate, (int, float)):
        if isinstance(rate, float) and not math.isfinite(rate):
            raise ValueError(f"Campo {context} da B3 não é finito.")
        rate = str(rate)
    return validate_rate_text(rate, context)


__all__ = ["normalize_rate_text", "validate_rate_text"]
