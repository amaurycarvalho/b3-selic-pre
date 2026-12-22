"""Política de retenção dos arquivos brutos verificados no SQLite."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import (
    translate_errors,
)
from b3_selic_pre.infrastructure.persistence.transaction import transaction

DEFAULT_TTL_DAYS = 30
LONG_TTL_DAYS = 90
DOMAIN_RATES = "rates"
DOMAIN_MARKET = "market"
DOMAIN_RESERVES = "reserves"
DOMAIN_M2 = "m2"
DOMAIN_FOCUS = "focus"
DOMAIN_TESOURO = "tesouro"
DOMAIN_CALENDAR = "calendar"

_DOMAIN_TTL_DAYS: dict[str, int] = {
    DOMAIN_RATES: DEFAULT_TTL_DAYS,
    DOMAIN_MARKET: DEFAULT_TTL_DAYS,
    DOMAIN_RESERVES: DEFAULT_TTL_DAYS,
    DOMAIN_M2: LONG_TTL_DAYS,
    DOMAIN_FOCUS: DEFAULT_TTL_DAYS,
    DOMAIN_TESOURO: DEFAULT_TTL_DAYS,
    DOMAIN_CALENDAR: DEFAULT_TTL_DAYS,
}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VerifiedRaw:
    """Verification stamp of one raw cache file."""

    domain: str
    key: str
    verified_at: str
    verified_hash: str


def ttl_days_for(
    domain: str, override: int | None = None
) -> int:
    """Return the grace TTL in days for a domain."""
    if override is not None:
        return int(override)
    return _DOMAIN_TTL_DAYS.get(domain, DEFAULT_TTL_DAYS)


def market_domain_for_source(source: str) -> str:
    """Return the retention domain of a market raw source."""
    if source in ("bcb_sgs_27810", "bcb_sgs_27842"):
        return DOMAIN_M2
    if source == "bcb_sgs_13621":
        return DOMAIN_RESERVES
    if source == "bcb_focus":
        return DOMAIN_FOCUS
    return DOMAIN_MARKET


def now_iso() -> str:
    """Return the current UTC timestamp."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def parse_timestamp(value: object) -> datetime | None:
    """Parse an ISO timestamp, normalizing naive values to UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def ttl_expired(
    verified_at: object,
    days: int,
    now: datetime | None = None,
) -> bool:
    """Return whether the grace TTL elapsed since verification."""
    stamp = parse_timestamp(verified_at)
    if stamp is None:
        return False
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current - stamp >= timedelta(days=int(days))


def file_sha256(path: Path) -> str | None:
    """Return the SHA-256 of a file or ``None`` when unreadable."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


class RawRetentionStore:
    """Persistence of verification stamps in ``raw_cache_state``."""

    def __init__(
        self: RawRetentionStore,
        database: object,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """Store the database factory and optional clock."""
        self.database = database
        self._clock = clock or (lambda: datetime.now(UTC))
        self._schema_ready = False

    def _storage_missing(self: RawRetentionStore) -> bool:
        path = getattr(self.database, "path", None)
        if path is None:
            return False
        text = str(path)
        if text == ":memory:":
            return False
        return not Path(path).exists()

    def _ensure_schema(self: RawRetentionStore) -> None:
        if self._schema_ready:
            return
        self.database.initialize()  # type: ignore[attr-defined]
        self._schema_ready = True

    def record(
        self: RawRetentionStore,
        domain: str,
        key: str,
        verified_hash: str,
        verified_at: str | None = None,
    ) -> None:
        """Persist or refresh the verification stamp of one raw key."""
        self._ensure_schema()
        stamp = verified_at or now_iso()
        with translate_errors(
            "registrar verificação de cache bruto"
        ), transaction(self.database) as connection:
            connection.execute(
                "INSERT INTO raw_cache_state "
                "(domain, key, verified_at, verified_hash) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(domain, key) DO UPDATE SET "
                "verified_at = excluded.verified_at, "
                "verified_hash = excluded.verified_hash",
                (domain, key, stamp, verified_hash),
            )

    def get(
        self: RawRetentionStore, domain: str, key: str
    ) -> VerifiedRaw | None:
        """Read one verification stamp without creating or modifying data."""
        if self._storage_missing():
            return None
        with translate_errors(
            "ler verificação de cache bruto"
        ), self.database.connection() as connection:  # type: ignore[attr-defined]
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                "AND name = 'raw_cache_state'"
            ).fetchone()
            if table is None:
                return None
            row = connection.execute(
                "SELECT domain, key, verified_at, verified_hash "
                "FROM raw_cache_state WHERE domain = ? AND key = ?",
                (domain, key),
            ).fetchone()
        if row is None:
            return None
        return VerifiedRaw(
            domain=str(row[0]),
            key=str(row[1]),
            verified_at=str(row[2]),
            verified_hash=str(row[3]),
        )

    def states(
        self: RawRetentionStore, domain: str
    ) -> dict[str, VerifiedRaw]:
        """Read all verification stamps of a domain without modifying data."""
        if self._storage_missing():
            return {}
        with translate_errors(
            "ler verificações de cache bruto"
        ), self.database.connection() as connection:  # type: ignore[attr-defined]
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                "AND name = 'raw_cache_state'"
            ).fetchone()
            if table is None:
                return {}
            rows = connection.execute(
                "SELECT domain, key, verified_at, verified_hash "
                "FROM raw_cache_state WHERE domain = ?",
                (domain,),
            ).fetchall()
        return {
            str(row[1]): VerifiedRaw(
                domain=str(row[0]),
                key=str(row[1]),
                verified_at=str(row[2]),
                verified_hash=str(row[3]),
            )
            for row in rows
        }

    def delete(
        self: RawRetentionStore, domain: str, key: str
    ) -> None:
        """Remove one verification stamp."""
        if self._storage_missing():
            return
        self._ensure_schema()
        with translate_errors(
            "remover verificação de cache bruto"
        ), transaction(self.database) as connection:
            connection.execute(
                "DELETE FROM raw_cache_state "
                "WHERE domain = ? AND key = ?",
                (domain, key),
            )

    def record_file(
        self: RawRetentionStore,
        domain: str,
        key: str,
        path: Path,
        verified_at: str | None = None,
    ) -> bool:
        """Hash and record one existing raw file, preserving first stamp."""
        digest = file_sha256(path)
        if digest is None:
            return False
        existing = self.get(domain, key)
        if existing is not None and existing.verified_hash == digest:
            return True
        self.record(domain, key, digest, verified_at)
        return True

    @staticmethod
    def _matches_state(
        path: Path,
        state: VerifiedRaw,
        expected_hash: str | None,
        validate: Callable[[Path], bool] | None,
    ) -> bool:
        digest = file_sha256(path)
        if digest is None or digest != state.verified_hash:
            return False
        if expected_hash is not None and digest != expected_hash:
            return False
        return validate(path) if validate is not None else True

    def cleanup_file(
        self: RawRetentionStore,
        domain: str,
        key: str,
        path: Path,
        *,
        override_days: int | None = None,
        expected_hash: str | None = None,
        validate: Callable[[Path], bool] | None = None,
        now: datetime | None = None,
    ) -> bool:
        """Delete one verified, unchanged, expired raw file."""
        if not path.is_file():
            return False
        state = self.get(domain, key)
        if state is None:
            return False
        days = ttl_days_for(domain, override_days)
        if not ttl_expired(state.verified_at, days, now=now):
            return False
        if not self._matches_state(
            path, state, expected_hash, validate
        ):
            return False
        try:
            path.unlink()
        except OSError:
            logger.warning(
                "Não foi possível remover o cache bruto %s.", path
            )
            return False
        self.delete(domain, key)
        return True


def database_of(owner: object | None) -> object | None:
    """Return the ``Database`` of a repository-like object, when present."""
    if owner is None:
        return None
    database = getattr(owner, "database", None)
    return database if database is not None else None


__all__ = [
    "DEFAULT_TTL_DAYS",
    "DOMAIN_CALENDAR",
    "DOMAIN_FOCUS",
    "DOMAIN_M2",
    "DOMAIN_MARKET",
    "DOMAIN_RATES",
    "DOMAIN_RESERVES",
    "DOMAIN_TESOURO",
    "LONG_TTL_DAYS",
    "RawRetentionStore",
    "VerifiedRaw",
    "database_of",
    "file_sha256",
    "market_domain_for_source",
    "now_iso",
    "parse_timestamp",
    "ttl_days_for",
    "ttl_expired",
]
