"""Importação do cache bruto de taxas para o repositório SQLite."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.infrastructure.persistence.rate_codec import require_iso_date
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    RateCacheEntry as _RateCacheEntry,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    load_entry as _load_entry,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    rate_cache_files,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_RATES,
    RawRetentionStore,
    VerifiedRaw,
    database_of,
    file_sha256,
)

if TYPE_CHECKING:
    from b3_selic_pre.infrastructure.disk_cache import DiskCache


def _cache_directory(
    cache_dir: str | Path | None, raw: DiskCache | None
) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    if raw is not None:
        return Path(raw.cache_dir)
    from b3_selic_pre.infrastructure.disk_cache import DiskCache

    return DiskCache().cache_dir


def raw_cache_signature(raw_dir: Path | None) -> str:
    """Return the signature of raw cache files by path, size and mtime."""
    if raw_dir is None or not raw_dir.exists():
        return ""
    entries: list[str] = []
    for path in rate_cache_files(raw_dir):
        try:
            stat = path.stat()
        except OSError:
            continue
        entries.append(f"{path.name}|{stat.st_size}|{stat.st_mtime_ns}")
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


class RateHistoryImporter:
    """Import only valid v2 raw cache entries into a rate repository."""

    def __init__(
        self: RateHistoryImporter,
        repository: object,
        cache_dir: str | Path | None = None,
        raw: DiskCache | None = None,
    ) -> None:
        """Store the repository and raw cache directory."""
        self._repository = repository
        self.cache_dir = _cache_directory(cache_dir, raw)

    def files(self: RateHistoryImporter) -> list[Path]:
        """Return candidate raw cache files in deterministic order."""
        return rate_cache_files(self.cache_dir)

    def load_entry(
        self: RateHistoryImporter, path: Path
    ) -> _RateCacheEntry | None:
        """Read one raw file as a valid entry without modifying it."""
        return _load_entry(path)

    def retention_store(self: RateHistoryImporter) -> RawRetentionStore | None:
        """Return the verification store when the repository exposes one."""
        database = database_of(self._repository)
        if database is None:
            return None
        return RawRetentionStore(database)

    def _existing_dates(self: RateHistoryImporter) -> set[str] | None:
        reader = getattr(self._repository, "read_dates", None)
        if not callable(reader):
            return None
        return set(reader())

    def _already_verified(
        self: RateHistoryImporter,
        path: Path,
        states: dict[str, VerifiedRaw] | None = None,
        existing_dates: set[str] | None = None,
    ) -> bool:
        if states is not None:
            state = states.get(path.stem)
        else:
            store = self.retention_store()
            state = (
                store.get(DOMAIN_RATES, path.stem)
                if store is not None
                else None
            )
        if state is None:
            return False
        digest = file_sha256(path)
        if digest is None or digest != state.verified_hash:
            return False
        if existing_dates is not None:
            return path.stem in existing_dates
        try:
            existing = self._repository.read_curve(path.stem)  # type: ignore[attr-defined]
        except (AttributeError, TypeError):
            return False
        return existing is not None

    def import_file(
        self: RateHistoryImporter,
        path: Path,
        *,
        states: dict[str, VerifiedRaw] | None = None,
        existing_dates: set[str] | None = None,
    ) -> bool:
        """Import one raw cache file when it is complete and valid."""
        if self._already_verified(path, states, existing_dates):
            return False
        entry = _load_entry(path)
        if entry is None:
            return False
        self._repository.replace_curve(  # type: ignore[attr-defined]
            entry.date,
            entry.records,
            source=entry.source,
            fetched_at=entry.cached_at,
            ttl_minutes=entry.ttl_minutes,
        )
        store = self.retention_store()
        if store is not None:
            store.record_file(DOMAIN_RATES, entry.date, path)
        return True

    def import_date(self: RateHistoryImporter, date_str: str) -> bool:
        """Import one dated raw cache file when valid."""
        normalized = require_iso_date(date_str, "reference_date")
        return self.import_file(self.cache_dir / f"{normalized}.json")

    def import_all(self: RateHistoryImporter) -> dict[str, bool]:
        """Import every valid raw cache entry without touching files."""
        imported: dict[str, bool] = {}
        store = self.retention_store()
        states = store.states(DOMAIN_RATES) if store is not None else None
        existing_dates = self._existing_dates()
        for path in self.files():
            try:
                if self.import_file(
                    path, states=states, existing_dates=existing_dates
                ):
                    imported[path.stem] = True
            except PersistenceError:
                raise
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
        return imported

    def ensure_source(self: RateHistoryImporter, date_str: str) -> bool:
        """Ensure one date is imported from the raw cache."""
        return self.import_date(date_str)

    def reconstruct(self: RateHistoryImporter) -> dict[str, bool]:
        """Rebuild all available dates from the raw cache."""
        return self.import_all()


def iter_valid_entries(
    cache_dir: str | Path,
) -> Iterable[_RateCacheEntry]:
    """Yield valid raw cache entries without modifying files."""
    directory = Path(cache_dir)
    for path in rate_cache_files(directory):
        entry = _load_entry(path)
        if entry is not None:
            yield entry


__all__ = [
    "RateHistoryImporter",
    "iter_valid_entries",
    "rate_cache_files",
    "raw_cache_signature",
]
