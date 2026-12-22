"""Índice e lacunas do cache bruto de mercado."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _directory_stamp(directory: Path) -> tuple[int, int, int] | None:
    try:
        stat = directory.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size


def _source_directories(
    cache: MarketRawCache, fonte: str | None
) -> list[Path]:
    if fonte is not None:
        return [cache.raw_dir / fonte]
    if not cache.raw_dir.exists():
        return []
    return sorted(
        path for path in cache.raw_dir.iterdir() if path.is_dir()
    )


def _scan_last_date(directories: list[Path]) -> str | None:
    dates: list[str] = []
    for directory in directories:
        if not directory.exists():
            continue
        for target in directory.iterdir():
            if target.suffix != ".json":
                continue
            if _parse_date(target.stem) is not None:
                dates.append(target.stem)
    return max(dates) if dates else None


def last_date(cache: MarketRawCache, fonte: str | None = None) -> str | None:
    """Return the newest valid date, optionally for one source."""
    directories = _source_directories(cache, fonte)
    key = (
        fonte,
        tuple((str(path), _directory_stamp(path)) for path in directories),
    )
    memo = getattr(cache, "_last_date_cache", None)
    if isinstance(memo, dict) and key in memo:
        return memo[key]
    result = _scan_last_date(directories)
    if isinstance(memo, dict):
        memo.clear()
        memo[key] = result
    return result


def _business_day(
    current: date, calendar: object | None
) -> bool:
    if calendar is None:
        return current.weekday() < 5
    return calendar.calendar_for(current.year).is_business_day(current)


def missing_dates(
    cache: MarketRawCache, fonte: str, inicio: str, fim: str
) -> list[str]:
    """Return business days in the window without a cache entry."""
    start = _parse_date(inicio)
    end = _parse_date(fim)
    if start is None or end is None or start > end:
        return []
    calendar = getattr(cache, "calendar", None)
    missing: list[str] = []
    current = start
    while current <= end:
        if _business_day(current, calendar) and not cache.path(
            fonte, current.isoformat()
        ).exists():
            missing.append(current.isoformat())
        current += timedelta(days=1)
    return missing
