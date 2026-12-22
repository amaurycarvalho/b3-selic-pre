"""Parsing validado dos arquivos por data e snapshots de mercado."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.catalog import (
    series_for_source,
    source_label,
)
from b3_selic_pre.application.market.ports import MarketObservation
from b3_selic_pre.domain.reserves import FONTE_RESERVAS
from b3_selic_pre.infrastructure.persistence.market_import_base import (
    fetched_at,
    parse_date,
    parse_decimal,
    require_dict,
    validate_wrapper,
)


def date_files(directory: Path) -> list[Path]:
    """Return valid dated JSON files in deterministic order."""
    if not directory.exists():
        return []
    files: list[Path] = []
    for path in sorted(directory.glob("*.json")):
        try:
            parsed = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if parsed.isoformat() == path.stem:
            files.append(path)
    return files


def date_observation(
    source_key: str,
    path: Path,
    payload: dict[str, Any],
) -> MarketObservation:
    """Validate one dated raw file as a market observation."""
    definition = series_for_source(source_key)
    validate_wrapper(payload, str(path))
    _validate_date_source(source_key, path, payload)
    value = parse_decimal(payload.get("valor"), "valor")
    unit = payload.get("unidade")
    method = payload.get("metodo")
    return MarketObservation(
        series_id=definition.series_id,
        reference_date=parse_date(path.stem),
        source_key=source_key,
        value=value,
        unit=unit if isinstance(unit, str) and unit else definition.unit,
        method=(
            method
            if isinstance(method, str) and method
            else definition.method
        ),
        fetched_at=fetched_at(payload),
    )


def _validate_date_source(
    source_key: str,
    path: Path,
    payload: dict[str, Any],
) -> None:
    declared_source = payload.get("fonte")
    if isinstance(declared_source, str) and declared_source != source_key:
        raise PersistenceValidationError(
            f"Fonte {declared_source!r} não coincide com {source_key!r} "
            f"em {path}."
        )
    raw_date = payload.get("data")
    if not isinstance(raw_date, str):
        raise PersistenceValidationError(
            f"Data ausente no cache bruto {path}."
        )
    if raw_date != path.stem:
        raise PersistenceValidationError(
            f"Data {raw_date!r} não coincide com o arquivo {path.name}."
        )
    if "valor" not in payload:
        raise PersistenceValidationError(f"Valor ausente em {path}.")


def snapshot_label(
    source_key: str, payload: dict[str, Any]
) -> str:
    """Return the snapshot display origin."""
    source = payload.get("source")
    if isinstance(source, str) and source:
        return source
    if source_key == "bcb_sgs_13621":
        return FONTE_RESERVAS
    return source_label(source_key)


def snapshot_observation(
    source_key: str,
    payload: dict[str, Any],
    point: object,
    origin: str,
) -> MarketObservation:
    """Validate one snapshot point as a market observation."""
    definition = series_for_source(source_key)
    item = require_dict(point, f"ponto de {source_key}")
    raw_date = item.get("date", item.get("data"))
    if not isinstance(raw_date, str):
        raise PersistenceValidationError(
            f"Ponto sem data em {source_key}."
        )
    raw_value = item.get("value", item.get("valor"))
    if raw_value is None:
        raise PersistenceValidationError(
            f"Ponto sem valor em {source_key}."
        )
    unit = payload.get("unit", payload.get("unidade"))
    method = payload.get("method", payload.get("metodo"))
    fetched = fetched_at(payload)
    return MarketObservation(
        series_id=definition.series_id,
        reference_date=parse_date(raw_date),
        source_key=source_key,
        value=parse_decimal(raw_value, "value"),
        unit=unit if isinstance(unit, str) and unit else definition.unit,
        method=(
            method
            if isinstance(method, str) and method
            else definition.method
        ),
        fetched_at=fetched or origin,
    )


__all__ = [
    "date_files",
    "date_observation",
    "snapshot_label",
    "snapshot_observation",
]
