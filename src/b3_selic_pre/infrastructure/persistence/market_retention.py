"""Housekeeping dos arquivos brutos de mercado já verificados no SQLite."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.raw_retention import (
    RawRetentionStore,
    database_of,
    market_domain_for_source,
)

logger = logging.getLogger(__name__)


def _valid_json_object(path: Path) -> bool:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    return isinstance(data, dict)


def cleanup_market_raw_dir(
    raw_dir: Path,
    database: object,
    *,
    now: datetime | None = None,
    ttl_overrides: Mapping[str, int] | None = None,
) -> list[str]:
    """Remove verified raw market files whose grace TTL elapsed."""
    if not raw_dir.exists():
        return []
    store = RawRetentionStore(database)
    removed: list[str] = []
    for source_dir in sorted(raw_dir.glob("*")):
        if not source_dir.is_dir():
            continue
        domain = market_domain_for_source(source_dir.name)
        override = (
            ttl_overrides.get(domain)
            if ttl_overrides is not None
            else None
        )
        for target in sorted(source_dir.glob("*.json")):
            key = target.relative_to(raw_dir).as_posix()
            try:
                if store.cleanup_file(
                    domain,
                    key,
                    target,
                    override_days=override,
                    validate=_valid_json_object,
                    now=now or datetime.now(UTC),
                ):
                    removed.append(str(target))
            except Exception as exc:
                logger.warning(
                    "Falha no housekeeping do bruto %s: %s", target, exc
                )
    return removed


def cleanup_market_raw(
    raw_dir: Path,
    repository: object | None,
    *,
    now: datetime | None = None,
    ttl_overrides: Mapping[str, int] | None = None,
) -> list[str]:
    """Clean raw market files using the repository database, if present."""
    database = database_of(repository)
    if database is None:
        return []
    return cleanup_market_raw_dir(
        raw_dir, database, now=now, ttl_overrides=ttl_overrides
    )


__all__ = ["cleanup_market_raw", "cleanup_market_raw_dir"]
