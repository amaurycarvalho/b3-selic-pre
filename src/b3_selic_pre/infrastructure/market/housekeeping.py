"""Retenção de três anos do cache bruto e derivado de mercado."""

from __future__ import annotations

import logging
import shutil
from datetime import date, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.market.precompute_cache import (
    MarketPrecomputeCache,
)
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache
from b3_selic_pre.infrastructure.persistence.market_retention import (
    cleanup_market_raw_dir,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    database_of,
    market_domain_for_source,
)

RETENTION_YEARS = 3

logger = logging.getLogger(__name__)


def domain_for_market_source(source: str) -> str:
    """Return the retention domain of a market raw source."""
    return market_domain_for_source(source)


def run_raw_housekeeping_dir(
    raw_dir: Path,
    database: object,
    *,
    now: datetime | None = None,
) -> list[str]:
    """Remove verified raw market files whose grace TTL elapsed."""
    return cleanup_market_raw_dir(raw_dir, database, now=now)


def run_raw_housekeeping(
    cache: MarketRawCache,
    reference: str | None = None,
    *,
    database: object | None = None,
) -> list[str]:
    """Remove verified raw files whose grace TTL elapsed."""
    if database is None:
        return []
    return run_raw_housekeeping_dir(cache.raw_dir, database)


def run_verified_raw_housekeeping(
    cache_dir: str | Path,
    repository: object,
    *,
    now: datetime | None = None,
) -> list[str]:
    """Run raw housekeeping using the repository database verification."""
    database = database_of(repository)
    if database is None:
        return []
    raw_dir = Path(cache_dir) / "raw"
    return run_raw_housekeeping_dir(raw_dir, database, now=now)


def shift_years(value: date, years: int) -> date:
    """Shift a date by whole years, clamping February 29."""
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def cutoff(reference: str, years: int = RETENTION_YEARS) -> date | None:
    """Return the retention cutoff relative to a reference date."""
    try:
        parsed = date.fromisoformat(reference)
    except (TypeError, ValueError):
        return None
    return shift_years(parsed, -years)


def expired(
    data_date: str, reference: str, years: int = RETENTION_YEARS
) -> bool:
    """Return whether ``data_date`` is older than the retention window."""
    limit = cutoff(reference, years)
    try:
        parsed = date.fromisoformat(data_date)
    except (TypeError, ValueError):
        return False
    if limit is None:
        return False
    return parsed < limit


def _remove(path: Path) -> bool:
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        return True
    except OSError:
        logger.warning("Não foi possível remover %s do cache de mercado.", path)
        return False


def run_precompute_housekeeping(
    cache: MarketPrecomputeCache, reference: str
) -> list[str]:
    """Remove derived/precomputed keys older than the retention window."""
    manifest = cache.load_manifest()
    if manifest is None:
        return []
    entries = manifest.get("keys")
    if not isinstance(entries, dict):
        return []
    kept: dict[str, object] = {}
    removed: list[str] = []
    for key, raw in sorted(entries.items()):
        entry = raw if isinstance(raw, dict) else {}
        latest = str(entry.get("latest_data_date") or "")
        if latest and expired(latest, reference):
            _remove(cache.derived_path(key).parent)
            _remove(cache.artifact_path(key).parent)
            removed.append(key)
        else:
            kept[key] = raw
    if removed:
        manifest["keys"] = kept
        cache.write_manifest(manifest)
    return removed


def run_housekeeping(
    cache_dir: str | Path,
    reference: str,
    *,
    repository: object | None = None,
    database: object | None = None,
) -> dict[str, list[str]]:
    """Run raw and precompute housekeeping for the market cache."""
    raw = MarketRawCache(cache_dir)
    precompute = MarketPrecomputeCache(cache_dir)
    db = database if database is not None else database_of(repository)
    return {
        "raw": run_raw_housekeeping(raw, reference, database=db),
        "precomputed": run_precompute_housekeeping(precompute, reference),
    }


__all__ = [
    "RETENTION_YEARS",
    "cutoff",
    "domain_for_market_source",
    "expired",
    "run_housekeeping",
    "run_precompute_housekeeping",
    "run_raw_housekeeping",
    "run_raw_housekeeping_dir",
    "run_verified_raw_housekeeping",
    "shift_years",
]
