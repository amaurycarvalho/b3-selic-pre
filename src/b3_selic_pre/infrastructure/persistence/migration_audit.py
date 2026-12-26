"""Auditoria durável das tentativas de migração de cache legado."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import translate_errors
from b3_selic_pre.infrastructure.persistence.raw_retention import database_of
from b3_selic_pre.infrastructure.persistence.transaction import transaction

STATUS_IMPORTED = "imported"
STATUS_ALREADY_PRESENT = "already_present"
STATUS_CONFLICT = "conflict"
STATUS_PRESERVED_INVALID = "preserved_invalid"
STATUS_FAILED = "failed"
STATUSES = frozenset(
    {
        STATUS_IMPORTED,
        STATUS_ALREADY_PRESENT,
        STATUS_CONFLICT,
        STATUS_PRESERVED_INVALID,
        STATUS_FAILED,
    }
)


@dataclass(frozen=True)
class MigrationAuditRecord:
    """One durable migration audit row."""

    domain: str
    key: str
    status: str
    reason: str
    file_hash: str | None
    row_count: int | None
    recorded_at: str


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _audit_table_exists(database: object) -> bool:
    path = getattr(database, "path", None)
    if (
        path is not None
        and str(path) != ":memory:"
        and not Path(path).exists()
    ):
        return False
    with translate_errors(
        "verificar tabela de auditoria"
    ), database.connection() as connection:  # type: ignore[attr-defined]
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' "
            "AND name = 'cache_migration_audit'"
        ).fetchone()
    return row is not None


class MigrationAuditStore:
    """Persist and read migration audit rows."""

    def __init__(self: MigrationAuditStore, database: object) -> None:
        """Store the database factory."""
        self.database = database

    def record(
        self: MigrationAuditStore,
        domain: str,
        key: str,
        status: str,
        *,
        reason: str = "",
        file_hash: str | None = None,
        row_count: int | None = None,
        recorded_at: str | None = None,
    ) -> None:
        """Upsert one audit outcome, preserving the last reason."""
        if status not in STATUSES:
            raise ValueError(f"Status de auditoria inválido: {status!r}.")
        if self.database is None:
            return
        self.database.initialize()  # type: ignore[attr-defined]
        with translate_errors(
            "registrar auditoria de migração"
        ), transaction(self.database) as connection:  # type: ignore[arg-type]
            connection.execute(
                "INSERT INTO cache_migration_audit ("
                "domain, key, status, reason, file_hash, row_count, "
                "recorded_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(domain, key) DO UPDATE SET "
                "status = excluded.status, "
                "reason = excluded.reason, "
                "file_hash = excluded.file_hash, "
                "row_count = excluded.row_count, "
                "recorded_at = excluded.recorded_at",
                (
                    domain,
                    key,
                    status,
                    reason,
                    file_hash,
                    row_count,
                    recorded_at or _now_iso(),
                ),
            )

    def read(
        self: MigrationAuditStore,
        domain: str | None = None,
    ) -> list[MigrationAuditRecord]:
        """Read audit rows without creating tables or modifying data."""
        if self.database is None or not _audit_table_exists(self.database):
            return []
        with translate_errors(
            "ler auditoria de migração"
        ), self.database.connection() as connection:  # type: ignore[attr-defined]
            if domain is None:
                rows = connection.execute(
                    "SELECT domain, key, status, reason, file_hash, "
                    "row_count, recorded_at FROM cache_migration_audit "
                    "ORDER BY domain ASC, key ASC"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT domain, key, status, reason, file_hash, "
                    "row_count, recorded_at FROM cache_migration_audit "
                    "WHERE domain = ? ORDER BY domain ASC, key ASC",
                    (domain,),
                ).fetchall()
        return [
            MigrationAuditRecord(
                domain=str(row[0]),
                key=str(row[1]),
                status=str(row[2]),
                reason=str(row[3]),
                file_hash=str(row[4]) if row[4] is not None else None,
                row_count=int(row[5]) if row[5] is not None else None,
                recorded_at=str(row[6]),
            )
            for row in rows
        ]


def audit_store_for(owner: object | None) -> MigrationAuditStore | None:
    """Return an audit store for a repository-like object, if any."""
    database = database_of(owner)
    return MigrationAuditStore(database) if database is not None else None


def record_audit(
    owner: object | None,
    domain: str,
    key: str,
    status: str,
    *,
    reason: str = "",
    file_hash: str | None = None,
    row_count: int | None = None,
) -> None:
    """Best-effort audit recording for a repository owner."""
    store = audit_store_for(owner)
    if store is None:
        return
    try:
        store.record(
            domain,
            key,
            status,
            reason=reason,
            file_hash=file_hash,
            row_count=row_count,
        )
    except Exception:
        return


__all__ = [
    "STATUSES",
    "STATUS_ALREADY_PRESENT",
    "STATUS_CONFLICT",
    "STATUS_FAILED",
    "STATUS_IMPORTED",
    "STATUS_PRESERVED_INVALID",
    "MigrationAuditRecord",
    "MigrationAuditStore",
    "audit_store_for",
    "record_audit",
]
