"""Housekeeping dos arquivos brutos de taxas verificados no SQLite."""

from __future__ import annotations

import logging
from contextlib import nullcontext
from datetime import date, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.cache_payload import (
    is_valid_entry,
    load_payload,
)
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    RateHistoryImporter,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DEFAULT_TTL_DAYS,
    DOMAIN_RATES,
    RawRetentionStore,
    database_of,
)

logger = logging.getLogger(__name__)


def _valid_raw_file(path: Path) -> bool:
    payload = load_payload(path, read_only=True)
    return payload is not None and is_valid_entry(payload)


def _has_rate_contract(repository: object | None) -> bool:
    return repository is not None and hasattr(repository, "replace_curve")


def _default_lock_path(cache_dir: object) -> str | Path | None:
    if not isinstance(cache_dir, (str, Path)):
        return None
    path = Path(cache_dir)
    return path.parent / f".{path.name}-rates.lock"


def _resolve_lock_path(
    cache_dir: object,
    repository: object | None,
    bridge: object | None,
    lock_path: str | Path | None,
) -> str | Path | None:
    if lock_path is not None:
        return lock_path
    if bridge is not None:
        return getattr(bridge, "lock_path", None)
    if _has_rate_contract(repository):
        return _default_lock_path(cache_dir)
    return None


def _sync_rates(
    cache_dir: object,
    repository: object | None,
    bridge: object | None,
) -> bool:
    if not _has_rate_contract(repository):
        return True
    try:
        if bridge is not None:
            bridge.sync_locked(repository)  # type: ignore[attr-defined]
        else:
            RateHistoryImporter(
                repository, cache_dir  # type: ignore[arg-type]
            ).import_all()
    except Exception as exc:
        logger.warning(
            "Falha ao importar o cache bruto de taxas no housekeeping: %s", exc
        )
        return False
    return True


def record_verified(
    path: Path, date_str: str, repository: object | None
) -> None:
    """Record verification of one persisted raw file, when possible."""
    database = database_of(repository)
    if database is None or not path.is_file():
        return
    RawRetentionStore(database).record_file(DOMAIN_RATES, date_str, path)


def _cleanup_rates(
    glob: object,
    store: RawRetentionStore,
    days: int,
    now: datetime | None,
) -> list[str]:
    removed: list[str] = []
    for path in glob("*.json"):  # type: ignore[operator]
        try:
            parsed = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if parsed.isoformat() != path.stem:
            continue
        if store.cleanup_file(
            DOMAIN_RATES,
            path.stem,
            path,
            override_days=days,
            validate=_valid_raw_file,
            now=now,
        ):
            removed.append(path.stem)
    return removed


def housekeeping(
    cache_dir: object,
    max_age_days: int | None = None,
    *,
    repository: object | None = None,
    bridge: object | None = None,
    lock_path: str | Path | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Backfill pending rates and remove verified raw files past TTL."""
    database = database_of(repository)
    if database is None:
        return []
    glob = getattr(cache_dir, "glob", None)
    if not callable(glob):
        return []
    store = RawRetentionStore(database)
    days = DEFAULT_TTL_DAYS if max_age_days is None else max_age_days
    resolved_lock = _resolve_lock_path(
        cache_dir, repository, bridge, lock_path
    )
    lock = (
        action_lock(path=resolved_lock)
        if resolved_lock is not None
        else nullcontext()
    )
    with lock:
        if not _sync_rates(cache_dir, repository, bridge):
            return []
        return _cleanup_rates(glob, store, days, now)


__all__ = ["housekeeping", "record_verified"]
