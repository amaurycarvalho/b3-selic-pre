"""Composição dos adaptadores do calendário de feriados."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from b3_selic_pre.application.calendar.config import CalendarConfig
from b3_selic_pre.application.calendar.service import CalendarService
from b3_selic_pre.infrastructure.calendar.source import AnbimaHolidaySource
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories.calendar_repository import (
    SqliteHolidayRepository,
)


@dataclass
class CalendarServices:
    """Cache, fonte e serviço compartilhados por GUI, CLI e MCP."""

    config: CalendarConfig
    cache: object
    source: AnbimaHolidaySource
    service: CalendarService
    repository: object | None = None


def _database_for(cache_dir: str | Path | None) -> Database:
    if cache_dir is None:
        return Database()
    selected = Path(cache_dir)
    return Database(
        selected.parent / f".{selected.name}-b3-selic-pre.db"
    )


def build_calendar_services(
    cache_dir: str | Path | None = None,
    config: CalendarConfig | None = None,
    *,
    repository: object | None = None,
) -> CalendarServices:
    """Build the calendar adapters without touching the network."""
    calendar_config = config or CalendarConfig()
    selected_dir = Path(cache_dir) if cache_dir is not None else None
    selected_repository = (
        repository
        if repository is not None
        else SqliteHolidayRepository(
            _database_for(selected_dir),
            calendar_config,
            legacy_dir=(
                selected_dir / "holidays" if selected_dir is not None else None
            ),
            lock_path=(
                selected_dir / "locks" / "calendar.lock"
                if selected_dir is not None
                else None
            ),
        )
    )
    source = AnbimaHolidaySource(timeout=calendar_config.fonte_timeout_segundos)
    service = CalendarService(
        source,
        selected_repository,
        calendar_config,
    )
    return CalendarServices(
        config=calendar_config,
        cache=selected_repository,
        source=source,
        service=service,
        repository=repository,
    )


__all__ = ["CalendarServices", "build_calendar_services"]
