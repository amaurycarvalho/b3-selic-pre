"""Housekeeping dos arquivos brutos de taxas verificados no SQLite."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import date, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.cache_payload import (
    is_valid_entry,
    load_payload,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DEFAULT_TTL_DAYS,
    DOMAIN_RATES,
    RawRetentionStore,
    database_of,
)


def _valid_raw_file(path: Path) -> bool:
    payload = load_payload(path, read_only=True)
    return payload is not None and is_valid_entry(payload)


def record_verified(
    path: Path, date_str: str, repository: object | None
) -> None:
    """Record verification of one persisted raw file, when possible."""
    database = database_of(repository)
    if database is None or not path.is_file():
        return
    RawRetentionStore(database).record_file(DOMAIN_RATES, date_str, path)


def housekeeping(
    cache_dir: object,
    max_age_days: int | None = None,
    *,
    repository: object | None = None,
    lock_path: str | Path | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Remove verified raw files whose grace TTL elapsed."""
    database = database_of(repository)
    if database is None:
        return []
    glob = getattr(cache_dir, "glob", None)
    if not callable(glob):
        return []
    store = RawRetentionStore(database)
    days = DEFAULT_TTL_DAYS if max_age_days is None else max_age_days
    removed: list[str] = []
    lock = (
        action_lock(path=lock_path)
        if lock_path is not None
        else nullcontext()
    )
    with lock:
        for path in glob("*.json"):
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


__all__ = ["housekeeping", "record_verified"]
