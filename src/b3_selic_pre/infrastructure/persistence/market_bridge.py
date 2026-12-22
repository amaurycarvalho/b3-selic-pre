"""Ponte repository-first entre o cache bruto de mercado e o SQLite."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from pathlib import Path

from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.persistence.market_bridge_signature import (
    directory_stamp,
)
from b3_selic_pre.infrastructure.persistence.market_bridge_signature import (
    raw_signature as _raw_signature,
)
from b3_selic_pre.infrastructure.persistence.market_importer import (
    MarketImporter,
)
from b3_selic_pre.infrastructure.persistence.market_retention import (
    cleanup_market_raw,
)

logger = logging.getLogger(__name__)


def _cache_directory(
    raw: object | None, cache_dir: str | Path | None
) -> Path | None:
    if raw is not None:
        source_dir = getattr(raw, "cache_dir", None)
        if source_dir is not None:
            return Path(source_dir)
    return Path(cache_dir) if cache_dir is not None else None


class MarketRepositoryBridge:
    """Lazy importer from raw cache plus repository access facade."""

    def __init__(
        self: MarketRepositoryBridge,
        repository: object | None,
        raw: object | None = None,
        cache_dir: str | Path | None = None,
        importer: MarketImporter | None = None,
        lock_path: str | Path | None = None,
        raw_ttl_days: Mapping[str, int] | None = None,
    ) -> None:
        """Store repository, raw cache and importer dependencies."""
        self.repository = repository
        self.raw_ttl_days = (
            dict(raw_ttl_days) if raw_ttl_days is not None else None
        )
        self.cache_dir = _cache_directory(raw, cache_dir)
        self.raw_dir = (
            self.cache_dir / "raw" if self.cache_dir is not None else None
        )
        self.lock_path = (
            Path(lock_path)
            if lock_path is not None
            else self.cache_dir / "locks" / "market.lock"
            if self.cache_dir is not None
            else None
        )
        self.importer = importer or (
            MarketImporter(repository, self.cache_dir)
            if repository is not None
            else None
        )
        self._signature: str | None = None
        self._cached_signature: str | None = None
        self._signature_stamp: tuple[object, ...] | None = None

    def _current_signature(self: MarketRepositoryBridge) -> str:
        if self.raw_dir is None:
            return ""
        stamp = directory_stamp(self.raw_dir)
        if (
            self._cached_signature is not None
            and stamp is not None
            and stamp == self._signature_stamp
        ):
            return self._cached_signature
        signature = _raw_signature(self.raw_dir)
        self._cached_signature = signature
        self._signature_stamp = stamp
        return signature

    def _resolve_repository(
        self: MarketRepositoryBridge,
        repository: object | None,
    ) -> object | None:
        selected = self.repository if repository is None else repository
        if selected is not self.repository:
            self.repository = selected
            self.importer = (
                MarketImporter(selected, self.cache_dir)
                if selected is not None
                else None
            )
            self._signature = None
            self._cached_signature = None
            self._signature_stamp = None
        return selected

    def ensure_ready(
        self: MarketRepositoryBridge,
        repository: object | None = None,
    ) -> bool:
        """Reconstruct lazily from raw cache when present/changed."""
        selected = self._resolve_repository(repository)
        if selected is None:
            return False
        if self.importer is None or not hasattr(selected, "import_state"):
            return True
        signature = self._current_signature()
        if self._signature is not None and signature == self._signature:
            return True
        lock = (
            action_lock(path=self.lock_path)
            if self.lock_path is not None
            else action_lock()
        )
        with lock:
            self.importer.import_all()
        self._signature = signature
        return True

    def invalidate(self: MarketRepositoryBridge) -> None:
        """Force the next ``ensure_ready`` to inspect the raw cache again."""
        self._signature = None
        self._cached_signature = None
        self._signature_stamp = None

    def import_all(
        self: MarketRepositoryBridge,
        repository: object | None = None,
    ) -> dict[str, bool]:
        """Import all available raw sources under the market lock."""
        selected = self._resolve_repository(repository)
        if selected is None or self.importer is None:
            return {}
        lock = (
            action_lock(path=self.lock_path)
            if self.lock_path is not None
            else action_lock()
        )
        with lock:
            result = self.importer.import_all()
            if self.raw_dir is not None:
                try:
                    cleanup_market_raw(
                        self.raw_dir,
                        selected,
                        ttl_overrides=self.raw_ttl_days,
                    )
                except Exception as exc:
                    logger.warning(
                        "Falha no housekeeping do bruto de mercado: %s",
                        exc,
                    )
        self._signature = self._current_signature()
        return {key: bool(value) for key, value in result.items()}

    def read(
        self: MarketRepositoryBridge,
        operation: Callable[[object], object],
        repository: object | None = None,
    ) -> object:
        """Run ``operation(repository)`` after ensuring import readiness."""
        selected = self._resolve_repository(repository)
        self.ensure_ready(selected)
        if selected is None:
            raise RuntimeError("Repositório de mercado indisponível.")
        return operation(selected)


MarketBridge = MarketRepositoryBridge

__all__ = ["MarketBridge", "MarketRepositoryBridge"]
