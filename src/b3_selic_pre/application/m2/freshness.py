"""Regra pura de frescor mensal do snapshot do M2."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from b3_selic_pre.application.m2.config import TTL_MES_CORRENTE_DIAS


def _parse_cached_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def snapshot_is_fresh(
    payload: dict[str, object] | None,
    latest: str | None,
    now: datetime,
    ttl_days: int = TTL_MES_CORRENTE_DIAS,
) -> bool:
    """Return whether a snapshot is fresh under the monthly TTL rule."""
    if payload is None or not latest:
        return False
    try:
        latest_date = date.fromisoformat(latest)
    except ValueError:
        return False
    if (latest_date.year, latest_date.month) != (now.year, now.month):
        return True
    cached_at = _parse_cached_at(payload.get("cached_at"))
    if cached_at is None:
        return False
    current = now if now.tzinfo else now.replace(tzinfo=UTC)
    return current - cached_at < timedelta(days=ttl_days)


__all__ = ["snapshot_is_fresh"]
