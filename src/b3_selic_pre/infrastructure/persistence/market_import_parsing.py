"""Parsing validado das expectativas Focus brutas (v1 e v2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.catalog import SOURCE_BCB_FOCUS
from b3_selic_pre.application.market.ports import FocusExpectationRecord
from b3_selic_pre.infrastructure.persistence.market_import_base import (
    fetched_at,
    parse_decimal,
    parse_publication,
    require_dict,
    require_list,
    validate_wrapper,
)

STATISTIC_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("mediana", ("mediana", "Mediana", "median")),
    ("minimo", ("minimo", "Minimo", "minimum")),
    ("maximo", ("maximo", "Maximo", "maximum")),
)


def focus_value(row: dict[str, Any], keys: tuple[str, ...]) -> object | None:
    """Return the first present Focus key."""
    for key in keys:
        if key in row:
            return row[key]
    return None


def focus_year(row: dict[str, Any]) -> int:
    """Parse a Focus reference year."""
    raw = focus_value(
        row,
        (
            "ano",
            "Ano",
            "reference_year",
            "ReferenceYear",
            "DataReferencia",
        ),
    )
    if isinstance(raw, bool):
        raise PersistenceValidationError("Ano Focus inválido.")
    try:
        return int(str(raw))
    except (TypeError, ValueError) as exc:
        raise PersistenceValidationError(
            f"Ano Focus inválido: {raw!r}."
        ) from exc


def focus_records(
    payload: dict[str, Any],
    fetched: str,
) -> list[FocusExpectationRecord]:
    """Parse and validate every Focus expectation statistic."""
    validate_wrapper(payload, "documento Focus")
    rows = require_list(payload.get("expectations"), "expectations")
    records: list[FocusExpectationRecord] = []
    for raw in rows:
        row = require_dict(raw, "expectativa Focus")
        year = focus_year(row)
        indicator_raw = focus_value(
            row, ("indicador", "Indicador", "indicator", "Indicator")
        )
        indicator = (
            indicator_raw
            if isinstance(indicator_raw, str) and indicator_raw.strip()
            else "Câmbio"
        )
        publication = parse_publication(
            focus_value(
                row,
                (
                    "data_publicacao",
                    "publication_date",
                    "Data",
                    "data",
                ),
            )
        )
        records.extend(
            _row_focus_records(
                row, year, indicator, publication, fetched
            )
        )
    return records


def _row_focus_records(
    row: dict[str, Any],
    year: int,
    indicator: str,
    publication: str,
    fetched: str,
) -> list[FocusExpectationRecord]:
    records: list[FocusExpectationRecord] = []
    for statistic, keys in STATISTIC_KEYS:
        raw_value = focus_value(row, keys)
        if raw_value is None:
            continue
        records.append(
            FocusExpectationRecord(
                indicator=indicator,
                reference_year=year,
                publication_date=publication,
                statistic=statistic,
                source_key=SOURCE_BCB_FOCUS,
                value=parse_decimal(raw_value, statistic),
                fetched_at=fetched,
            )
        )
    if not records:
        raise PersistenceValidationError(
            "Expectativa Focus sem estatísticas."
        )
    return records


def focus_fetched_at(
    document: dict[str, Any], payload: dict[str, Any]
) -> str:
    """Resolve Focus extraction timestamp without inferring publication."""
    for source in (payload, document):
        value = fetched_at(source)
        if value:
            return value
    return datetime.now().astimezone().isoformat(timespec="seconds")


def legacy_or_direct_payload(document: dict[str, Any]) -> dict[str, Any]:
    """Return the Focus payload from v1 wrapper or direct document."""
    payload = document.get("payload")
    if isinstance(payload, dict):
        return payload
    if "expectations" in document:
        return document
    raise PersistenceValidationError(
        "Documento Focus sem payload válido."
    )


__all__ = [
    "STATISTIC_KEYS",
    "focus_fetched_at",
    "focus_records",
    "focus_value",
    "focus_year",
    "legacy_or_direct_payload",
]
