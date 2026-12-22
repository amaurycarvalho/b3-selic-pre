"""Atualização do estoque complementar do Balanço do Tesouro Direto."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from b3_selic_pre.infrastructure.tesouro_btd_cache import TesouroBtdCache
from b3_selic_pre.infrastructure.tesouro_btd_source import BtdSourceClient
from b3_selic_pre.infrastructure.tesouro_btd_types import (
    BtdCacheEntry,
    BtdEdition,
)
from b3_selic_pre.infrastructure.tesouro_btd_xlsx import parse_btd_xlsx
from b3_selic_pre.infrastructure.tesouro_importer import TesouroImporter
from b3_selic_pre.infrastructure.tesouro_retention import (
    cleanup_tesouro_raw,
)


def _now() -> datetime:
    return datetime.now(UTC)


class TesouroBtdClient:
    """Coordinates discovery, download, XLSX parsing and the BTD cache."""

    def __init__(
        self: TesouroBtdClient,
        cache: TesouroBtdCache | None = None,
        source: BtdSourceClient | None = None,
        now: Callable[[], datetime] | None = None,
        repository: object | None = None,
    ) -> None:
        """Initialize the adapter with injectable cache, source and clock."""
        self._cache = cache or TesouroBtdCache()
        self._source = source or BtdSourceClient()
        self._now = now or _now
        self._repository = repository
        self._importer = (
            TesouroImporter(
                repository, str(self._cache.cache_dir)
            )
            if repository is not None
            else None
        )

    @property
    def repository(self: TesouroBtdClient) -> object | None:
        """Expose the injected repository, when present."""
        return self._repository

    def _repo_has_data(self: TesouroBtdClient) -> bool:
        repo: Any = self._repository
        return bool(repo is not None and repo.has_inventory_btd())

    def _repo_entry(
        self: TesouroBtdClient, metadata: dict[str, object]
    ) -> BtdCacheEntry:
        repo: Any = self._repository
        records = tuple(repo.read_inventory_btd())
        return BtdCacheEntry(records, metadata)

    def _repo_metadata(self: TesouroBtdClient) -> dict[str, object]:
        repo: Any = self._repository
        stored = repo.metadata("estoque-btd")
        return stored.as_dict() if stored is not None else {}

    def _repo_matches_raw(self: TesouroBtdClient) -> bool:
        if self._repository is None or not self._repo_has_data():
            return False
        try:
            raw = self._cache.path.read_bytes()
        except OSError:
            return False
        metadata = self._repository.metadata("estoque-btd")  # type: ignore[attr-defined]
        digest = (
            getattr(metadata, "import_sha256", None)
            if metadata is not None
            else None
        )
        return (
            isinstance(digest, str)
            and digest == hashlib.sha256(raw).hexdigest()
        )

    def _cached_entry(
        self: TesouroBtdClient, cached: BtdCacheEntry
    ) -> BtdCacheEntry:
        if self._repository is None:
            return cached
        if self._repo_matches_raw():
            return self._repo_entry(cached.metadata)
        raw_pair = self._cache.read_raw()
        if raw_pair is not None and self._importer is not None:
            raw_bytes, entry = raw_pair
            self._importer.replace_parsed(
                "estoque-btd",
                entry.records,
                raw_bytes,
                entry.metadata,
            )
        if self._repo_has_data():
            return self._repo_entry(cached.metadata)
        return cached

    def read_cached(self: TesouroBtdClient) -> BtdCacheEntry | None:
        """Return the normalized overlay without touching the network."""
        if self._repo_matches_raw():
            return self._repo_entry(self._repo_metadata())
        cached = self._cache.read()
        if cached is not None:
            return self._cached_entry(cached)
        if self._repository is not None and self._repo_has_data():
            return self._repo_entry(self._repo_metadata())
        return None

    def refresh(self: TesouroBtdClient, force: bool = False) -> BtdCacheEntry:
        """Return a fresh cache or update it after a successful download."""
        cached = self._cache.read()
        if (
            cached is not None
            and not force
            and self._cache.is_fresh(cached.metadata, self._now())
        ):
            return self._cached_entry(cached)
        edition = self._source.discover()
        data = self._source.download(edition)
        records = tuple(parse_btd_xlsx(data))
        metadata = self._metadata(edition, data)
        self._cache.save(records, metadata)
        result = self._after_save(records, metadata)
        try:
            cleanup_tesouro_raw(
                self._cache.cache_dir, self._repository
            )
        except Exception:
            pass
        return result

    def _after_save(
        self: TesouroBtdClient,
        records: tuple[Any, ...],
        metadata: dict[str, object],
    ) -> BtdCacheEntry:
        if self._repository is None:
            return BtdCacheEntry(records, metadata)
        raw_pair = self._cache.read_raw()
        if raw_pair is not None and self._importer is not None:
            raw_bytes, entry = raw_pair
            self._importer.replace_parsed(
                "estoque-btd",
                entry.records,
                raw_bytes,
                entry.metadata,
            )
            metadata = entry.metadata
        if self._repo_has_data():
            return self._repo_entry(metadata)
        return BtdCacheEntry(records, metadata)

    def _metadata(
        self: TesouroBtdClient, edition: BtdEdition, data: bytes
    ) -> dict[str, object]:
        return {
            "reference_month": edition.reference_month,
            "published_at": edition.published_at,
            "page_url": edition.page_url,
            "attachment_url": edition.attachment_url,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
            "checked_at": self._now().isoformat(),
        }


__all__ = ["TesouroBtdClient"]
