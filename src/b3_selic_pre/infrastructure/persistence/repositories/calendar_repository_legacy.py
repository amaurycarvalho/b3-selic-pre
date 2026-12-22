"""Importação lazy e limpeza do JSON legado de feriados."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.application.calendar.ports import YearHolidays
from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    RawRetentionStore,
    ttl_days_for,
)

logger = logging.getLogger(__name__)
RAW_CACHE_DOMAIN = "calendar"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class HolidayLegacyMixin:
    """Legacy JSON import and verified raw cleanup for holidays."""

    legacy_dir: Path
    lock_path: Path
    database: object

    def _load_legacy(
        self: HolidayLegacyMixin, year: int
    ) -> tuple[YearHolidays, str] | None:
        path = self.legacy_path(year)
        if not path.exists():
            return None
        try:
            raw = path.read_bytes()
            data = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        from b3_selic_pre.infrastructure.calendar.storage import decode_year

        decoded = decode_year(data, year)
        if decoded is None:
            return None
        digest = hashlib.sha256(raw).hexdigest()
        return decoded, digest

    def legacy_path(self: HolidayLegacyMixin, year: int) -> Path:
        """Return the legacy JSON path for ``year``."""
        return self.legacy_dir / f"{year}.json"

    def _record_verification(
        self: HolidayLegacyMixin,
        year: int,
        digest: str,
        verified_at: str,
    ) -> None:
        RawRetentionStore(self.database).record(
            RAW_CACHE_DOMAIN, str(year), digest, verified_at
        )

    def import_legacy_year(self: HolidayLegacyMixin, year: int) -> bool:
        """Import a valid legacy year once without changing the JSON file."""
        loaded = self._load_legacy(year)
        if loaded is None:
            return False
        data, digest = loaded
        with action_lock(path=self.lock_path):
            if self._storage_exists() and self.read(year) is not None:  # type: ignore[attr-defined]
                return False
            self._write_locked(data)  # type: ignore[attr-defined]
            self._record_verification(year, digest, _now_iso())
        return True

    def import_legacy_years(self: HolidayLegacyMixin) -> list[int]:
        """Import every valid legacy year file lazily."""
        if not self.legacy_dir.exists():
            return []
        imported: list[int] = []
        for path in sorted(self.legacy_dir.glob("*.json")):
            try:
                year = int(path.stem)
            except ValueError:
                continue
            if year <= 0:
                continue
            try:
                if self.import_legacy_year(year):
                    imported.append(year)
            except Exception:
                logger.warning(
                    "Ignorando calendário legado inválido: %s", path
                )
        return imported

    def _storage_exists(self: HolidayLegacyMixin) -> bool:
        return not self._storage_missing()  # type: ignore[attr-defined]

    def _cleanup_legacy_locked(
        self: HolidayLegacyMixin,
        *,
        now: datetime | None = None,
        ttl_days: int | None = None,
    ) -> list[int]:
        if (
            self._storage_missing()  # type: ignore[attr-defined]
            or not self.legacy_dir.exists()
        ):
            return []
        self._ensure_schema()  # type: ignore[attr-defined]
        days = ttl_days_for(RAW_CACHE_DOMAIN, ttl_days)
        store = RawRetentionStore(self.database)
        removed: list[int] = []
        for path in sorted(self.legacy_dir.glob("*.json")):
            try:
                year = int(path.stem)
            except ValueError:
                continue
            if year <= 0 or path.stem != str(year):
                continue
            if self._read_data(year) is None:  # type: ignore[attr-defined]
                continue
            try:
                if store.cleanup_file(
                    RAW_CACHE_DOMAIN,
                    str(year),
                    path,
                    override_days=days,
                    validate=lambda item, value=year: (
                        self._load_legacy(value) is not None
                    ),
                    now=now,
                ):
                    removed.append(year)
            except Exception:
                logger.warning(
                    "Falha no housekeeping do calendário legado %s.", path
                )
        return removed

    def cleanup_legacy_files(
        self: HolidayLegacyMixin,
        *,
        now: datetime | None = None,
        ttl_days: int | None = None,
    ) -> list[int]:
        """Remove verified legacy JSON files after the grace TTL."""
        with action_lock(path=self.lock_path):
            return self._cleanup_legacy_locked(
                now=now, ttl_days=ttl_days
            )


__all__ = ["RAW_CACHE_DOMAIN", "HolidayLegacyMixin"]
