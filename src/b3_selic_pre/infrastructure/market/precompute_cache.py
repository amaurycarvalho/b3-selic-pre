"""Cache derivado de mercado persistido no SQLite, com validação e retenção."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.application.market.config import MarketConfig
from b3_selic_pre.infrastructure.action_lock import ActionLock, action_lock
from b3_selic_pre.infrastructure.market.raw_cache import market_cache_root
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.market_defaults import (
    default_market_database,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import database_of
from b3_selic_pre.infrastructure.persistence.repositories.derived_payload_repository import (
    DerivedPayloadRepository,
)

PRECOMPUTE_SCHEMA_VERSION = 2
CACHE_KIND = "market_payload"
_LOCK_NAME = "market.lock"

logger = logging.getLogger(__name__)

PayloadBuilder = Callable[[], dict[str, object] | None]


def _resolve_database(
    cache_dir: Path | None,
    database: Database | None,
    repository: object | None,
) -> Database:
    if database is not None:
        return database
    repo_database = database_of(repository)
    if isinstance(repo_database, Database):
        return repo_database
    if cache_dir is not None:
        return default_market_database(cache_dir)
    return Database()


class MarketPrecomputeCache:
    """Persist derived market payloads in SQLite keyed by repository state."""

    def __init__(
        self: MarketPrecomputeCache,
        cache_dir: str | Path | None = None,
        config: MarketConfig | None = None,
        lock_path: str | Path | None = None,
        namespace: str | None = None,
        *,
        database: Database | None = None,
        repository: object | None = None,
    ) -> None:
        """Initialize the SQLite cache and its lock path."""
        self.cache_dir = (
            Path(cache_dir) if cache_dir else market_cache_root()
        )
        self.config = config or MarketConfig()
        self.namespace = namespace
        self.lock_path = (
            Path(lock_path)
            if lock_path is not None
            else self.cache_dir / "locks" / _LOCK_NAME
        )
        selected = _resolve_database(self.cache_dir, database, repository)
        self.repository = DerivedPayloadRepository(selected)

    def lock(self: MarketPrecomputeCache) -> ActionLock:
        """Return the dedicated market lock."""
        return action_lock(path=self.lock_path)

    def read_artifact(
        self: MarketPrecomputeCache, key: str
    ) -> dict[str, object] | None:
        """Read a validated derived payload for ``key`` when present."""
        return self.repository.read(
            CACHE_KIND, key, PRECOMPUTE_SCHEMA_VERSION
        )

    def _write_json(
        self: MarketPrecomputeCache,
        key: str,
        payload: dict[str, object],
        sources: Mapping[str, str],
        latest_data_date: str,
    ) -> None:
        self.repository.write(
            CACHE_KIND,
            key,
            PRECOMPUTE_SCHEMA_VERSION,
            payload,
            dict(sources),
            latest_data_date,
            datetime.now(UTC).isoformat(timespec="seconds"),
        )

    def write_artifact(
        self: MarketPrecomputeCache,
        key: str,
        payload: dict[str, object],
        sources: Mapping[str, str],
        latest_data_date: str,
    ) -> None:
        """Write a derived payload atomically with checksum."""
        self._write_json(key, payload, sources, latest_data_date)

    def update_if_changed(
        self: MarketPrecomputeCache,
        key: str,
        sources: Mapping[str, str],
        latest_data_date: str,
        build: PayloadBuilder,
    ) -> bool:
        """Build and persist only when ``key`` is absent, isolating failures."""
        if self.read_artifact(key) is not None:
            return False
        try:
            with self.lock():
                if self.read_artifact(key) is not None:
                    return False
                payload = build()
                if payload is None:
                    return False
                self.write_artifact(
                    key, payload, sources, latest_data_date
                )
                return True
        except Exception as exc:
            logger.warning("Falha no pré-cálculo de mercado: %s", exc)
            return False

    def purge_expired(
        self: MarketPrecomputeCache, reference: str
    ) -> list[str]:
        """Remove derived payloads older than the retention window."""
        with self.lock():
            return self.repository.purge_expired(
                CACHE_KIND, reference
            )

    def housekeeping(
        self: MarketPrecomputeCache, latest_data_date: str
    ) -> list[str]:
        """Remove payloads older than the three-year retention window."""
        from b3_selic_pre.infrastructure.market.housekeeping import (
            run_precompute_housekeeping,
        )

        return run_precompute_housekeeping(self, latest_data_date)


__all__ = [
    "CACHE_KIND",
    "PRECOMPUTE_SCHEMA_VERSION",
    "MarketPrecomputeCache",
]
