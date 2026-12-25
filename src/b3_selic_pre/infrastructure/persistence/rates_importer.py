"""Importação do cache bruto de taxas para o repositório SQLite."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.infrastructure.persistence.migration_audit import (
    STATUS_ALREADY_PRESENT,
    STATUS_CONFLICT,
    STATUS_FAILED,
    STATUS_IMPORTED,
    STATUS_PRESERVED_INVALID,
    record_audit,
)
from b3_selic_pre.infrastructure.persistence.rate_codec import (
    require_iso_date,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    RateCacheEntry as _RateCacheEntry,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    load_entry as _load_v2_entry,
)
from b3_selic_pre.infrastructure.persistence.rates_cache_entries import (
    rate_cache_files,
)
from b3_selic_pre.infrastructure.persistence.rates_import_support import (
    has_reader as _has_reader,
)
from b3_selic_pre.infrastructure.persistence.rates_import_support import (
    invalid_reason as _invalid_reason,
)
from b3_selic_pre.infrastructure.persistence.rates_import_support import (
    records_match as _records_match,
)
from b3_selic_pre.infrastructure.persistence.rates_legacy_adapter import (
    load_legacy_entry as _load_legacy_entry,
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

DOMAIN = DOMAIN_RATES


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


def _load_entry(path: Path) -> _RateCacheEntry | None:
    """Resolve one raw file through the v2 or legacy v1 adapter."""
    entry = _load_v2_entry(path)
    if entry is not None:
        return entry
    return _load_legacy_entry(path)


class RateHistoryImporter:
    """Import valid v2 and eligible legacy v1 raw entries into a repository."""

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
        """Read one raw file as a valid v2 or legacy entry."""
        return _load_entry(path)

    def retention_store(self: RateHistoryImporter) -> RawRetentionStore | None:
        """Return the verification store when the repository exposes one."""
        database = database_of(self._repository)
        if database is None:
            return None
        return RawRetentionStore(database)

    def _audit(
        self: RateHistoryImporter, key: str, status: str, **kwargs: object
    ) -> None:
        record_audit(
            self._repository,
            DOMAIN,
            key,
            status,
            reason=str(kwargs.get("reason", "")),
            file_hash=kwargs.get("file_hash"),  # type: ignore[arg-type]
            row_count=kwargs.get("row_count"),  # type: ignore[arg-type]
        )

    def _existing_dates(self: RateHistoryImporter) -> set[str] | None:
        reader = getattr(self._repository, "read_dates", None)
        if not callable(reader):
            return None
        try:
            return set(reader())
        except Exception:
            return None

    def _read_existing(self: RateHistoryImporter, date_str: str) -> object | None:
        reader = getattr(self._repository, "read_curve", None)
        if not callable(reader):
            return None
        try:
            return reader(date_str)
        except Exception:
            return None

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
        existing = self._read_existing(path.stem)
        return existing is not None

    def _record_new_verification(
        self: RateHistoryImporter, path: Path, entry: _RateCacheEntry
    ) -> None:
        store = self.retention_store()
        if store is not None:
            store.record_file(DOMAIN_RATES, entry.date, path)

    def _persist_entry(
        self: RateHistoryImporter, path: Path, entry: _RateCacheEntry
    ) -> None:
        self._repository.replace_curve(  # type: ignore[attr-defined]
            entry.date,
            entry.records,
            source=entry.source,
            fetched_at=entry.cached_at,
            ttl_minutes=entry.ttl_minutes,
        )
        persisted = self._read_existing(entry.date)
        if _has_reader(self._repository) and not _records_match(
            persisted, entry
        ):
            raise PersistenceError(
                f"Registros persistidos não correspondem à entrada de "
                f"{entry.date}."
            )
        self._record_new_verification(path, entry)

    def _import_existing(
        self: RateHistoryImporter, path: Path, entry: _RateCacheEntry
    ) -> bool:
        existing = self._read_existing(entry.date)
        if existing is not None and _records_match(existing, entry):
            self._record_new_verification(path, entry)
            self._audit(
                entry.date,
                STATUS_ALREADY_PRESENT,
                reason="curva já persistida com o mesmo conteúdo",
                file_hash=file_sha256(path),
                row_count=len(entry.records),
            )
            return False
        self._audit(
            entry.date,
            STATUS_CONFLICT,
            reason="data já persistida com conteúdo diferente; SQLite preservado",
            file_hash=file_sha256(path),
            row_count=len(entry.records),
        )
        return False

    def import_file(
        self: RateHistoryImporter,
        path: Path,
        *,
        states: dict[str, VerifiedRaw] | None = None,
        existing_dates: set[str] | None = None,
    ) -> bool:
        """Import one raw cache file when complete, valid and absent."""
        if self._already_verified(path, states, existing_dates):
            self._audit(
                path.stem,
                STATUS_ALREADY_PRESENT,
                reason="já persistida e verificada",
                file_hash=file_sha256(path),
            )
            return False
        entry = _load_entry(path)
        if entry is None:
            self._audit(
                path.stem,
                STATUS_PRESERVED_INVALID,
                reason=_invalid_reason(path),
                file_hash=file_sha256(path),
            )
            return False
        present = (
            path.stem in existing_dates
            if existing_dates is not None
            else self._read_existing(entry.date) is not None
        )
        if present:
            return self._import_existing(path, entry)
        digest = file_sha256(path)
        try:
            self._persist_entry(path, entry)
        except PersistenceError:
            self._audit(
                entry.date,
                STATUS_FAILED,
                reason="falha de persistência; bruto preservado",
                file_hash=digest,
                row_count=len(entry.records),
            )
            raise
        self._audit(
            entry.date,
            STATUS_IMPORTED,
            reason=(
                "importada do adaptador legado v1"
                if entry.legacy
                else "importada do cache v2"
            ),
            file_hash=digest,
            row_count=len(entry.records),
        )
        if existing_dates is not None:
            existing_dates.add(entry.date)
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
    """Yield valid v2 or legacy raw cache entries without modifying files."""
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
