"""Carimbo de verificação dos arquivos brutos do Tesouro Direto."""

from __future__ import annotations

from pathlib import Path

from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_TESOURO,
    RawRetentionStore,
    database_of,
    file_sha256,
)
from b3_selic_pre.infrastructure.tesouro_btd_cache import CACHE_FILENAME
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache


def cache_directory(cache_dir: str | Path | None) -> Path:
    """Return the Tesouro cache directory or its default."""
    if cache_dir is not None:
        return Path(cache_dir)
    from b3_selic_pre.infrastructure.tesouro_cache import tesouro_cache_dir

    return tesouro_cache_dir()


def record_tesouro_verification(
    repository: object | None,
    cache_dir: str | Path | None,
    source_key: str,
    digest: str,
) -> None:
    """Record verified raw files when the bytes still match ``digest``."""
    database = database_of(repository)
    if database is None:
        return
    directory = cache_directory(cache_dir)
    store = RawRetentionStore(database)
    if source_key == "estoque-btd":
        path = directory / CACHE_FILENAME
        if file_sha256(path) == digest:
            store.record_file(DOMAIN_TESOURO, "estoque-btd", path)
        return
    cache = TesouroCache(directory, resource=source_key)
    csv_path = cache.csv_path
    if file_sha256(csv_path) != digest:
        return
    store.record_file(DOMAIN_TESOURO, f"{source_key}:csv", csv_path)
    if cache.metadata_path.is_file():
        store.record_file(
            DOMAIN_TESOURO, f"{source_key}:metadata", cache.metadata_path
        )


__all__ = ["cache_directory", "record_tesouro_verification"]
