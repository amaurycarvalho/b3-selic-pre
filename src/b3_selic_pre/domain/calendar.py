"""Modelos puros de calendário de feriados e dias úteis."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

WEEKEND_DAYS = frozenset({5, 6})


HOLIDAY_CATEGORIES = frozenset({"ANBIMA", "B3"})
_B3_RECESS_DATES = frozenset({(12, 24), (12, 31)})


@dataclass(frozen=True)
class Holiday:
    """Um feriado em uma data específica."""

    date: date
    name: str
    category: str = "ANBIMA"

    def __post_init__(self: Holiday) -> None:
        """Validate the holiday origin category."""
        if self.category not in HOLIDAY_CATEGORIES:
            raise ValueError(f"Categoria de feriado inválida: {self.category!r}.")


def infer_category(day: date) -> str:
    """Infer the category of a legacy holiday by its known B3 recess date."""
    return "B3" if (day.month, day.day) in _B3_RECESS_DATES else "ANBIMA"


@dataclass(frozen=True)
class HolidayCalendar:
    """Conjunto de feriados e regra de fim de semana."""

    holidays: tuple[Holiday, ...] = ()
    weekend: frozenset[int] = field(default_factory=lambda: WEEKEND_DAYS)

    def _holiday_map(self: HolidayCalendar) -> dict[date, Holiday]:
        return {holiday.date: holiday for holiday in self.holidays}

    def holiday_on(self: HolidayCalendar, value: date) -> Holiday | None:
        """Return the holiday on ``value``, or ``None``."""
        return self._holiday_map().get(value)

    def is_business_day(self: HolidayCalendar, value: date) -> bool:
        """Return whether ``value`` is a business day."""
        return (
            value.weekday() not in self.weekend
            and self.holiday_on(value) is None
        )

    def previous_business_day(self: HolidayCalendar, value: date) -> date:
        """Return ``value`` or the closest prior business day."""
        current = value
        while not self.is_business_day(current):
            current -= timedelta(days=1)
        return current

    def next_business_day(self: HolidayCalendar, value: date) -> date:
        """Return ``value`` or the closest later business day."""
        current = value
        while not self.is_business_day(current):
            current += timedelta(days=1)
        return current

    def business_days_between(
        self: HolidayCalendar, start: date, end: date
    ) -> int:
        """Return the number of business days in the inclusive interval."""
        if end < start:
            return 0
        total = 0
        current = start
        while current <= end:
            if self.is_business_day(current):
                total += 1
            current += timedelta(days=1)
        return total
