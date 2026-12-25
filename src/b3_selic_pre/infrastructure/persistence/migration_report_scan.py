"""Varredura por domínio do relatório de migração somente leitura."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from b3_selic_pre.application.market.catalog import LEGACY_GOLD_SOURCE
from b3_selic_pre.infrastructure.cache_payload import load_payload
from b3_selic_pre.infrastructure.persistence.migration_report_snapshot import (
    DbSnapshot,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    load_entry as load_v2_rate_entry,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    rate_cache_files,
)
from b3_selic_pre.infrastructure.persistence.rates_legacy_adapter import (
    load_legacy_entry as load_v1_rate_entry,
)
from b3_selic_pre.infrastructure.persistence.rates_legacy_adapter import (
    looks_like_legacy_v1,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_RATES,
    market_domain_for_source,
)


def is_json_object(path: Path) -> bool:
    """Return whether ``path`` contains a JSON object."""
    try:
        return isinstance(
            json.loads(path.read_text(encoding="utf-8")), dict
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False


def entry_report(
    domain: str,
    key: str,
    state: str,
    reason: str,
    *,
    present: bool,
    verified: bool,
    legacy: bool = False,
    audit: dict[str, str] | None = None,
) -> dict[str, object]:
    """Build one audit report entry merging persisted audit reasons."""
    return {
        "domain": domain,
        "key": key,
        "state": audit["status"] if audit else state,
        "reason": audit["reason"] if audit else reason,
        "present_in_sqlite": present,
        "verified": verified,
        "legacy": legacy,
        "audit_status": audit["status"] if audit else None,
    }


def _rate_reason(data: dict | None, legacy: bool) -> str:
    if data is None:
        return "arquivo ausente ou JSON inválido"
    if legacy:
        return "entrada legada v1 inválida"
    if data.get("schema_version") == 2:
        return "entrada v2 inválida ou incompleta"
    return "schema ou formato desconhecido"


def _rate_entry(
    path: Path,
    snapshot: DbSnapshot,
) -> dict[str, object]:
    data = load_payload(path, read_only=True)
    legacy = bool(data and looks_like_legacy_v1(data))
    entry = load_v2_rate_entry(path)
    if entry is None and legacy:
        entry = load_v1_rate_entry(path)
    present = path.stem in snapshot.rates_dates
    if entry is None:
        state, reason = "invalid", _rate_reason(data, legacy)
    elif present:
        state, reason = "already_present", "curva já persistida no SQLite"
    elif legacy:
        state = "legacy"
        reason = "entrada legada v1 válida pendente de migração"
    else:
        state, reason = "pending", "entrada v2 válida pendente de importação"
    return entry_report(
        "rates",
        path.stem,
        state,
        reason,
        present=present,
        verified=snapshot.verified(DOMAIN_RATES, path.stem, path),
        legacy=legacy,
        audit=snapshot.audit.get(("rates", path.stem)),
    )


def scan_rates(
    cache_root: Path, snapshot: DbSnapshot
) -> list[dict[str, object]]:
    """Scan raw rate cache files without modifying them."""
    directory = cache_root / "rates"
    return [
        _rate_entry(path, snapshot)
        for path in rate_cache_files(directory)
    ]


def _market_parts(
    raw_dir: Path, path: Path
) -> tuple[str, str] | None:
    parts = path.relative_to(raw_dir).parts
    if not parts:
        return None
    return parts[0], path.relative_to(raw_dir).as_posix()


def _market_status(
    source: str, valid: bool, present: bool
) -> tuple[str, str]:
    if not valid:
        return "invalid", "arquivo JSON corrompido ou schema inválido"
    if source == "bcb_focus":
        return (
            ("already_present", "expectativas já persistidas")
            if present
            else ("pending", "documento Focus pendente de importação")
        )
    if present:
        return "already_present", "fonte já importada no SQLite"
    return "pending", "arquivo bruto válido pendente de importação"


def _later_than_state(
    path: Path, source: str, snapshot: DbSnapshot
) -> bool:
    if source not in snapshot.market_states:
        return False
    last = snapshot.market_states.get(source)
    if not last:
        return False
    try:
        file_date = date.fromisoformat(path.stem)
        last_date = date.fromisoformat(last)
    except ValueError:
        return False
    return file_date > last_date


def _market_entry(
    raw_dir: Path,
    path: Path,
    snapshot: DbSnapshot,
) -> dict[str, object] | None:
    parts = _market_parts(raw_dir, path)
    if parts is None:
        return None
    source, relative = parts
    if source == LEGACY_GOLD_SOURCE:
        return None
    present = source in snapshot.market_states or (
        source == "bcb_focus" and snapshot.focus_present
    )
    if _later_than_state(path, source, snapshot):
        present = False
    state, reason = _market_status(
        source, is_json_object(path), present
    )
    return entry_report(
        "market",
        relative,
        state,
        reason,
        present=present,
        verified=snapshot.verified(
            market_domain_for_source(source), relative, path
        ),
        audit=snapshot.audit.get(("market", relative)),
    )


def scan_market(
    cache_root: Path, snapshot: DbSnapshot
) -> list[dict[str, object]]:
    """Scan raw market cache files without modifying them."""
    raw_dir = cache_root / "market" / "raw"
    if not raw_dir.exists():
        return []
    entries: list[dict[str, object]] = []
    for path in sorted(raw_dir.glob("*/*.json")):
        item = _market_entry(raw_dir, path, snapshot)
        if item is not None:
            entries.append(item)
    return entries


__all__ = [
    "entry_report",
    "is_json_object",
    "scan_market",
    "scan_rates",
]
