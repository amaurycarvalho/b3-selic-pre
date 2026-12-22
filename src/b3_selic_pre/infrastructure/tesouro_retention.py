"""Housekeeping dos arquivos brutos do Tesouro Direto verificados."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.application.tesouro.ports import SOURCE_KEYS
from b3_selic_pre.infrastructure.action_lock import action_lock
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_TESOURO,
    RawRetentionStore,
    database_of,
    file_sha256,
    ttl_days_for,
    ttl_expired,
)
from b3_selic_pre.infrastructure.tesouro_btd_cache import (
    CACHE_FILENAME,
    TesouroBtdCache,
)
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache
from b3_selic_pre.infrastructure.tesouro_retention_state import (
    cache_directory,
    record_tesouro_verification,
)

logger = logging.getLogger(__name__)


def _repository_metadata(
    repository: object, source_key: str
) -> tuple[str | None, bool]:
    metadata_getter = getattr(repository, "metadata", None)
    if not callable(metadata_getter):
        return None, False
    metadata = metadata_getter(source_key)
    digest = (
        getattr(metadata, "import_sha256", None)
        if metadata is not None
        else None
    )
    has_source = getattr(repository, "has_source", None)
    present = bool(has_source(source_key)) if callable(has_source) else False
    return (digest if isinstance(digest, str) else None), present


def _state_ready(
    store: RawRetentionStore,
    key: str,
    path: Path,
    digest: str,
    days: int,
    now: datetime,
) -> bool:
    state = store.get(DOMAIN_TESOURO, key)
    if state is None:
        return False
    if state.verified_hash != digest:
        return False
    if file_sha256(path) != digest:
        return False
    return ttl_expired(state.verified_at, days, now=now)


def _metadata_untouched(
    store: RawRetentionStore,
    source_key: str,
    metadata_path: Path,
) -> bool:
    if not metadata_path.is_file():
        return True
    state = store.get(DOMAIN_TESOURO, f"{source_key}:metadata")
    digest = file_sha256(metadata_path)
    return (
        state is not None
        and digest is not None
        and state.verified_hash == digest
    )


def _cleanup_resource(
    store: RawRetentionStore,
    repository: object,
    cache: TesouroCache,
    source_key: str,
    days: int,
    now: datetime,
) -> bool:
    csv_path = cache.csv_path
    if not csv_path.is_file():
        return False
    digest, present = _repository_metadata(repository, source_key)
    if not present or digest is None:
        return False
    if not _state_ready(
        store, f"{source_key}:csv", csv_path, digest, days, now
    ):
        return False
    if cache.read(read_only=True) is None:
        return False
    if not _metadata_untouched(
        store, source_key, cache.metadata_path
    ):
        return False
    try:
        csv_path.unlink()
        if cache.metadata_path.is_file():
            cache.metadata_path.unlink()
    except OSError:
        logger.warning("Não foi possível remover o bruto %s.", csv_path)
        return False
    store.delete(DOMAIN_TESOURO, f"{source_key}:csv")
    store.delete(DOMAIN_TESOURO, f"{source_key}:metadata")
    return True


def _cleanup_btd(
    store: RawRetentionStore,
    repository: object,
    directory: Path,
    days: int,
    now: datetime,
) -> bool:
    path = directory / CACHE_FILENAME
    if not path.is_file():
        return False
    digest, present = _repository_metadata(repository, "estoque-btd")
    if not present or digest is None:
        return False
    if not _state_ready(
        store, "estoque-btd", path, digest, days, now
    ):
        return False
    if TesouroBtdCache(directory).read() is None:
        return False
    try:
        path.unlink()
    except OSError:
        logger.warning("Não foi possível remover o cache BTD %s.", path)
        return False
    store.delete(DOMAIN_TESOURO, "estoque-btd")
    return True


def cleanup_tesouro_raw(
    cache_dir: str | Path | None,
    repository: object | None,
    *,
    now: datetime | None = None,
    ttl_days: int | None = None,
    lock_path: str | Path | None = None,
) -> list[str]:
    """Remove verified Tesouro raw files after the grace TTL under lock."""
    database = database_of(repository)
    if database is None or repository is None:
        return []
    directory = cache_directory(cache_dir)
    default_lock = directory / "locks" / "tesouro-retention.lock"
    days = ttl_days_for(DOMAIN_TESOURO, ttl_days)
    current = now or datetime.now(UTC)
    removed: list[str] = []
    with action_lock(path=lock_path or default_lock):
        store = RawRetentionStore(database)
        for source_key in SOURCE_KEYS:
            try:
                if source_key == "estoque-btd":
                    if _cleanup_btd(
                        store, repository, directory, days, current
                    ):
                        removed.append(str(directory / CACHE_FILENAME))
                    continue
                cache = TesouroCache(directory, resource=source_key)
                if _cleanup_resource(
                    store,
                    repository,
                    cache,
                    source_key,
                    days,
                    current,
                ):
                    removed.append(str(cache.csv_path))
            except Exception as exc:
                logger.warning(
                    "Falha no housekeeping do bruto do Tesouro %s: %s",
                    source_key,
                    exc,
                )
    return removed


__all__ = [
    "cleanup_tesouro_raw",
    "record_tesouro_verification",
]
