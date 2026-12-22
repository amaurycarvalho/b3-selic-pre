"""Ponte repository-first entre o cache bruto de taxas e o SQLite."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    RateHistoryImporter,
)
from b3_selic_pre.infrastructure.persistence.rates_importer import (
    raw_cache_signature as _raw_signature,
)


def _cache_directory(raw: object | None, cache_dir: str | Path | None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    if raw is not None:
        source_dir = getattr(raw, "cache_dir", None)
        if source_dir is not None:
            return Path(source_dir)
    from b3_selic_pre.infrastructure.disk_cache import DiskCache

    return DiskCache().cache_dir


class RateHistoryBridge:
    """Lazy importer from raw rate cache plus repository access facade."""

    def __init__(
        self: RateHistoryBridge,
        repository: object | None,
        raw: object | None = None,
        cache_dir: str | Path | None = None,
        importer: RateHistoryImporter | None = None,
        lock_path: str | Path | None = None,
        max_age_days: int = 30,
    ) -> None:
        """Store repository, raw cache, importer and lock dependencies."""
        self.repository = repository
        self.cache_dir = _cache_directory(raw, cache_dir)
        self.lock_path = (
            Path(lock_path)
            if lock_path is not None
            else self.cache_dir.parent
            / f".{self.cache_dir.name}-rates.lock"
        )
        self.importer = importer or (
            RateHistoryImporter(repository, self.cache_dir)
            if repository is not None
            else None
        )
        self._signature: str | None = None
        self._cached_signature: str | None = None
        self._signature_stamp: tuple[int, int, int] | None = None
        self.max_age_days = max_age_days

    def _directory_stamp(
        self: RateHistoryBridge,
    ) -> tuple[int, int, int] | None:
        try:
            stat = self.cache_dir.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size

    def _current_signature(self: RateHistoryBridge) -> str:
        stamp = self._directory_stamp()
        if (
            self._cached_signature is not None
            and stamp is not None
            and stamp == self._signature_stamp
        ):
            return self._cached_signature
        signature = _raw_signature(self.cache_dir)
        self._cached_signature = signature
        self._signature_stamp = stamp
        return signature

    def _resolve_repository(
        self: RateHistoryBridge,
        repository: object | None,
    ) -> object | None:
        selected = self.repository if repository is None else repository
        if selected is not self.repository:
            self.repository = selected
            self.importer = (
                RateHistoryImporter(selected, self.cache_dir)
                if selected is not None
                else None
            )
            self._signature = None
            self._cached_signature = None
            self._signature_stamp = None
        return selected

    def sync_locked(
        self: RateHistoryBridge, repository: object | None = None
    ) -> bool:
        """Import pending raw entries assuming the rates lock is held."""
        selected = self._resolve_repository(repository)
        if selected is None:
            return False
        if self.importer is None or not hasattr(selected, "replace_curve"):
            return True
        signature = self._current_signature()
        if signature == "" or signature == self._signature:
            self._signature = signature
            return True
        self.importer.import_all()
        self._signature = signature
        return True

    def ensure_ready(
        self: RateHistoryBridge, repository: object | None = None
    ) -> bool:
        """Reconstruct lazily from raw cache when present or changed."""
        selected = self._resolve_repository(repository)
        if selected is None:
            return False
        if self.importer is None or not hasattr(selected, "replace_curve"):
            return True
        signature = self._current_signature()
        if signature == "" or signature == self._signature:
            self._signature = signature
            return True
        with action_lock(path=self.lock_path):
            return self.sync_locked(selected)

    def invalidate(self: RateHistoryBridge) -> None:
        """Force the next ``ensure_ready`` to inspect the raw cache again."""
        self._signature = None
        self._cached_signature = None
        self._signature_stamp = None

    def note_write(self: RateHistoryBridge) -> None:
        """Invalidate the cached signature after a repository write."""
        self._signature = None

    def mark_synced(self: RateHistoryBridge) -> None:
        """Alias for :meth:`note_write`."""
        self.note_write()

    def import_all(
        self: RateHistoryBridge, repository: object | None = None
    ) -> dict[str, bool]:
        """Import all available raw entries under the dedicated rates lock."""
        selected = self._resolve_repository(repository)
        if selected is None or self.importer is None:
            return {}
        with action_lock(path=self.lock_path):
            result = self.importer.import_all()
        self._signature = self._current_signature()
        return result

    def read(
        self: RateHistoryBridge,
        operation: Callable[[object], object], repository: object | None = None
    ) -> object:
        """Run ``operation(repository)`` after ensuring import readiness."""
        selected = self._resolve_repository(repository)
        self.ensure_ready(selected)
        if selected is None:
            raise RuntimeError("Repositório de taxas indisponível.")
        return operation(selected)


__all__ = ["RateHistoryBridge"]
