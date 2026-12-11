"""Validação dos argumentos das tools MCP do agregado M2."""

from __future__ import annotations

from b3_selic_pre.application.m2.config import JANELAS
from b3_selic_pre.presentation.mcp.protocol import InvalidParams


def m2_janela(args: dict[str, object]) -> str:
    """Return the validated M2 window."""
    value = args.get("janela", "1a")
    if value not in JANELAS:
        raise InvalidParams(
            "janela deve ser '6m', '1a', '3a', '5a' ou '10a'"
        )
    return str(value)


def m2_format(args: dict[str, object]) -> str:
    """Return the validated M2 export format."""
    value = args.get("formato", "csv")
    if value not in ("csv", "json"):
        raise InvalidParams("formato deve ser 'csv' ou 'json'")
    return str(value)


def m2_base100(args: dict[str, object]) -> bool:
    """Return the validated base-100 option."""
    value = args.get("base100", False)
    if not isinstance(value, bool):
        raise InvalidParams("base100 deve ser um booleano")
    return value


__all__ = ["m2_base100", "m2_format", "m2_janela"]
