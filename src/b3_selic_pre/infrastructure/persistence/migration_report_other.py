"""Varredura de calendário e Tesouro no relatório de migração."""

from __future__ import annotations

from pathlib import Path

from b3_selic_pre.application.tesouro.ports import SOURCE_KEYS
from b3_selic_pre.infrastructure.cache_payload import load_payload
from b3_selic_pre.infrastructure.calendar.storage import decode_year
from b3_selic_pre.infrastructure.persistence.migration_report_scan import (
    entry_report,
)
from b3_selic_pre.infrastructure.persistence.migration_report_snapshot import (
    DbSnapshot,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_CALENDAR,
    DOMAIN_TESOURO,
    file_sha256,
)
from b3_selic_pre.infrastructure.tesouro_btd_cache import CACHE_FILENAME
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache


def _calendar_entry(
    path: Path, snapshot: DbSnapshot
) -> dict[str, object]:
    try:
        year = int(path.stem)
    except ValueError:
        year = 0
    data = load_payload(path, read_only=True)
    decoded = (
        decode_year(data, year)
        if data is not None and year > 0
        else None
    )
    present = year in snapshot.calendar_years
    if decoded is None:
        state = "invalid"
        reason = "arquivo legado inválido ou schema desconhecido"
    elif present:
        state, reason = "already_present", "ano já persistido no SQLite"
    else:
        state, reason = (
            "legacy",
            "ano legado válido pendente de migração",
        )
    key = path.stem
    return entry_report(
        "calendar",
        key,
        state,
        reason,
        present=present,
        verified=snapshot.verified(DOMAIN_CALENDAR, key, path),
        legacy=True,
        audit=snapshot.audit.get(("calendar", key)),
    )


def scan_calendar(
    cache_root: Path, snapshot: DbSnapshot
) -> list[dict[str, object]]:
    """Scan legacy calendar JSON files without modifying them."""
    directory = cache_root / "calendar" / "holidays"
    if not directory.exists():
        return []
    return [
        _calendar_entry(path, snapshot)
        for path in sorted(directory.glob("*.json"))
    ]


def _tesouro_path(cache_root: Path, source_key: str) -> Path:
    if source_key == "estoque-btd":
        return cache_root / "tesouro" / CACHE_FILENAME
    return TesouroCache(cache_root / "tesouro", resource=source_key).csv_path


def _tesouro_entry(
    cache_root: Path, source_key: str, snapshot: DbSnapshot
) -> dict[str, object] | None:
    path = _tesouro_path(cache_root, source_key)
    if not path.is_file():
        return None
    digest = file_sha256(path)
    meta_hash, has_rows = snapshot.treasury_meta.get(
        source_key, (None, False)
    )
    matches = bool(digest and meta_hash == digest and has_rows)
    if matches:
        state = "already_present"
        reason = "dados persistidos com hash compatível"
    elif meta_hash is None or not has_rows:
        state, reason = "pending", "arquivo bruto ainda não importado"
    else:
        state = "conflict"
        reason = "hash bruto diverge dos metadados persistidos"
    stamp_key = (
        "estoque-btd"
        if source_key == "estoque-btd"
        else f"{source_key}:csv"
    )
    return entry_report(
        "tesouro",
        source_key,
        state,
        reason,
        present=matches,
        verified=snapshot.verified(DOMAIN_TESOURO, stamp_key, path),
        audit=snapshot.audit.get(("tesouro", source_key)),
    )


def scan_tesouro(
    cache_root: Path, snapshot: DbSnapshot
) -> list[dict[str, object]]:
    """Scan raw Tesouro files against persisted metadata hashes."""
    entries: list[dict[str, object]] = []
    for source_key in SOURCE_KEYS:
        item = _tesouro_entry(cache_root, source_key, snapshot)
        if item is not None:
            entries.append(item)
    return entries


__all__ = ["scan_calendar", "scan_tesouro"]
