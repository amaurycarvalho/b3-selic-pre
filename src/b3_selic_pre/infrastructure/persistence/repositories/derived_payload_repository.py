"""Repositório transacional do cache derivado persistido em SQLite."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.repositories.base import (
    SqliteRepository,
)

DEFAULT_RETENTION_YEARS = 3


def canonical_payload(payload: dict[str, object]) -> str:
    """Return the canonical JSON text used for checksum validation."""
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def payload_checksum(text: str) -> str:
    """Return the SHA-256 checksum of canonical payload text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _shift_years(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, day=28)


def _expired(value: object, cutoff: date) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed < cutoff


class DerivedPayloadRepository(SqliteRepository):
    """Store and validate derived payloads with checksum and retention."""

    def __init__(
        self: DerivedPayloadRepository, database: object
    ) -> None:
        """Store the database factory and reset schema readiness."""
        super().__init__(database)  # type: ignore[arg-type]
        self._schema_ready = False

    def _ensure_schema(self: DerivedPayloadRepository) -> None:
        if self._schema_ready:
            return
        self.database.initialize()
        self._schema_ready = True

    def _has_table(
        self: DerivedPayloadRepository, connection: sqlite3.Connection
    ) -> bool:
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' "
            "AND name = 'derived_payload_cache'"
        ).fetchone()
        return row is not None

    def read(
        self: DerivedPayloadRepository,
        cache_kind: str,
        cache_key: str,
        schema_version: int,
    ) -> dict[str, object] | None:
        """Read one payload when schema version and checksum are valid."""
        path = getattr(self.database, "path", None)
        if (
            path is not None
            and str(path) != ":memory:"
            and not path.exists()
        ):
            return None
        with translate_errors(
            "ler cache derivado"
        ), self.connection() as connection:
            if not self._has_table(connection):
                return None
            row = connection.execute(
                "SELECT schema_version, payload_json, checksum_sha256 "
                "FROM derived_payload_cache "
                "WHERE cache_kind = ? AND cache_key = ?",
                (cache_kind, cache_key),
            ).fetchone()
        if row is None or int(row[0]) != int(schema_version):
            return None
        text = str(row[1])
        if payload_checksum(text) != str(row[2]):
            return None
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return None
        return payload if isinstance(payload, dict) else None

    def write(
        self: DerivedPayloadRepository,
        cache_kind: str,
        cache_key: str,
        schema_version: int,
        payload: dict[str, object],
        sources: dict[str, str],
        latest_data_date: str | None,
        generated_at: str,
    ) -> None:
        """Atomically persist one derived payload and its checksum."""
        if not cache_kind or not cache_key:
            raise PersistenceValidationError("Chave de cache derivado vazia.")
        text = canonical_payload(payload)
        checksum = payload_checksum(text)
        self._ensure_schema()
        with translate_errors(
            "gravar cache derivado"
        ), self.transaction() as connection:
            connection.execute(
                "INSERT INTO derived_payload_cache ("
                "cache_kind, cache_key, schema_version, sources_json, "
                "latest_data_date, generated_at, payload_json, "
                "checksum_sha256"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(cache_kind, cache_key) DO UPDATE SET "
                "schema_version = excluded.schema_version, "
                "sources_json = excluded.sources_json, "
                "latest_data_date = excluded.latest_data_date, "
                "generated_at = excluded.generated_at, "
                "payload_json = excluded.payload_json, "
                "checksum_sha256 = excluded.checksum_sha256",
                (
                    cache_kind,
                    cache_key,
                    int(schema_version),
                    json.dumps(sources, sort_keys=True, ensure_ascii=False),
                    latest_data_date,
                    generated_at,
                    text,
                    checksum,
                ),
            )

    def purge_expired(
        self: DerivedPayloadRepository,
        cache_kind: str,
        reference_date: str,
        years: int = DEFAULT_RETENTION_YEARS,
    ) -> list[str]:
        """Remove payloads older than the retention window."""
        try:
            reference = date.fromisoformat(reference_date)
        except (TypeError, ValueError) as exc:
            raise PersistenceValidationError(
                f"Data de referência de retenção inválida: {reference_date!r}."
            ) from exc
        self._ensure_schema()
        cutoff = _shift_years(reference, years)
        with translate_errors(
            "aplicar retenção do cache derivado"
        ), self.transaction() as connection:
            rows = connection.execute(
                "SELECT cache_key, latest_data_date "
                "FROM derived_payload_cache WHERE cache_kind = ?",
                (cache_kind,),
            ).fetchall()
            expired = [
                str(row[0])
                for row in rows
                if _expired(row[1], cutoff)
            ]
            for key in expired:
                connection.execute(
                    "DELETE FROM derived_payload_cache "
                    "WHERE cache_kind = ? AND cache_key = ?",
                    (cache_kind, key),
                )
        return expired

    def count(self: DerivedPayloadRepository, cache_kind: str) -> int:
        """Return how many payloads exist for a cache kind."""
        with translate_errors(
            "contar cache derivado"
        ), self.connection() as connection:
            if not self._has_table(connection):
                return 0
            row = connection.execute(
                "SELECT COUNT(*) FROM derived_payload_cache "
                "WHERE cache_kind = ?",
                (cache_kind,),
            ).fetchone()
        return int(row[0]) if row is not None else 0


__all__ = [
    "DEFAULT_RETENTION_YEARS",
    "DerivedPayloadRepository",
    "canonical_payload",
    "payload_checksum",
]
