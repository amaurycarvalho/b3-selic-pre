"""Apoio interno do cliente de taxas: erros e resumo de origem."""

from __future__ import annotations

import functools
from collections.abc import Callable

from b3_selic_pre.application.errors import CommunicationError
from b3_selic_pre.infrastructure import b3_client


def wrap_communication_errors(
    method: Callable[..., object],
) -> Callable[..., object]:
    """Translate network failures into the application communication error."""

    @functools.wraps(method)
    def wrapper(*args: object, **kwargs: object) -> object:
        try:
            return method(*args, **kwargs)
        except b3_client.COMMUNICATION_EXCEPTIONS as exc:
            raise CommunicationError(str(exc) or type(exc).__name__) from exc

    return wrapper


def notify_source(
    source_callback: Callable[[str], None] | None,
    cached_count: int,
    total: int,
) -> None:
    """Report the data provenance summary through ``source_callback``."""
    if not source_callback:
        return
    if cached_count == total:
        source_callback(f"Cache ({total} datas)")
    elif cached_count > 0:
        source_callback(f"Cache ({cached_count}/{total} datas) + B3")
    else:
        source_callback("Histórico B3")


__all__ = ["notify_source", "wrap_communication_errors"]
