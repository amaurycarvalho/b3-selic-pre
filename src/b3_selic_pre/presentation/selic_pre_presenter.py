"""Apresentação headless das mensagens de carga da aba SELIC Pré."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from b3_selic_pre.application.selic_pre.load import (
    LoadStatus,
    SelicPreLoadResult,
)

OLD_DATE_MESSAGE = (
    "Data muito antiga. O histórico disponível cobre apenas os últimos "
    "30 dias. Informe uma data mais recente."
)


@dataclass(frozen=True)
class SelicPreStatus:
    """Mensagem textual e tipo visual para a barra de status."""

    text: str
    msg_type: str


def _clock(timestamp: str | None) -> str:
    if timestamp is not None:
        return timestamp
    return datetime.now(UTC).strftime("%H:%M:%S")


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _cache_label(result: SelicPreLoadResult) -> str:
    parsed = _parse_timestamp(result.cache_timestamp)
    if parsed is not None:
        return (
            f"{parsed.date().isoformat()} às {parsed.strftime('%H:%M:%S')}"
        )
    if result.cache_timestamp:
        return f"{result.reference_date} ({result.cache_timestamp})"
    return result.reference_date


def _loaded_status(
    result: SelicPreLoadResult, source: str, timestamp: str | None
) -> SelicPreStatus:
    if not result.records:
        return SelicPreStatus(
            "Nenhum registro encontrado para a data informada.", "info"
        )
    effective_source = result.source or source
    text = (
        f"{len(result.records)} registro(s) carregado(s)  |  "
        f"{effective_source}  |  {_clock(timestamp)}"
    )
    return SelicPreStatus(text, "success")


def _old_date_status(result: SelicPreLoadResult) -> SelicPreStatus:
    if result.suggestion:
        text = (
            f"{OLD_DATE_MESSAGE} Sugestão: a data {result.suggestion} "
            "está em cache."
        )
    else:
        text = OLD_DATE_MESSAGE
    return SelicPreStatus(text, "warning")


def _error_text(result: SelicPreLoadResult) -> str:
    return result.error or "falha de conexão"


def _stale_cache_status(result: SelicPreLoadResult) -> SelicPreStatus:
    text = (
        f"Erro de conexão: {_error_text(result)}. "
        f"Exibindo cache existente de {_cache_label(result)}; "
        "pode haver defasagem nos dados."
    )
    return SelicPreStatus(text, "error")


def _offline_status(result: SelicPreLoadResult) -> SelicPreStatus:
    if result.status == LoadStatus.OFFLINE_STALE_CACHE:
        return _stale_cache_status(result)
    if result.status == LoadStatus.OFFLINE_SUGGESTION and result.suggestion:
        text = (
            f"Erro de conexão: {_error_text(result)}. "
            f"Sugestão de data em cache anterior: {result.suggestion}."
        )
        return SelicPreStatus(text, "error")
    text = f"Erro de conexão: {_error_text(result)}."
    return SelicPreStatus(text, "error")


def present_load_result(
    result: SelicPreLoadResult,
    *,
    source: str = "",
    timestamp: str | None = None,
) -> SelicPreStatus:
    """Build the statusbar message and type for one load result."""
    if result.status in (LoadStatus.CACHED, LoadStatus.FETCHED):
        return _loaded_status(result, source, timestamp)
    if result.status == LoadStatus.OLD_DATE:
        return _old_date_status(result)
    return _offline_status(result)


__all__ = ["OLD_DATE_MESSAGE", "SelicPreStatus", "present_load_result"]
