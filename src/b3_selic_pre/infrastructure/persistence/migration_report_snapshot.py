"""Snapshot somente leitura do SQLite usado no relatório de migração."""

from __future__ import annotations

from pathlib import Path

from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.raw_retention import file_sha256


class DbSnapshot:
    """Read-only snapshot of SQLite state needed by the audit report."""

    def __init__(self: DbSnapshot, database: Database) -> None:
        """Load a consistent read-only view of the database."""
        self.database = database
        self.tables: set[str] = set()
        self.rates_dates: set[str] = set()
        self.market_states: dict[str, str | None] = {}
        self.market_sources_present: set[str] = set()
        self.focus_present = False
        self.market_series_ids: set[str] = set()
        self.calendar_years: set[int] = set()
        self.treasury_meta: dict[str, tuple[str | None, bool]] = {}
        self.raw_state: dict[tuple[str, str], str] = {}
        self.audit: dict[tuple[str, str], dict[str, str]] = {}
        self._load()

    def _load(self: DbSnapshot) -> None:
        path = self.database.path
        if str(path) != ":memory:" and not path.exists():
            return
        try:
            with self.database.readonly_connection() as connection:
                self._read_tables(connection)
                self._read_market(connection)
                self._read_rates(connection)
                self._read_calendar(connection)
                self._read_treasury(connection)
                self._read_services(connection)
        except Exception:
            return

    def _read_tables(self: DbSnapshot, connection: object) -> None:
        rows = connection.execute(  # type: ignore[attr-defined]
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        self.tables = {str(row[0]) for row in rows}

    def _read_market(self: DbSnapshot, connection: object) -> None:
        if "market_import_state" not in self.tables:
            return
        rows = connection.execute(  # type: ignore[attr-defined]
            "SELECT source_key, last_reference_date "
            "FROM market_import_state"
        ).fetchall()
        self.market_states = {
            str(row[0]): (str(row[1]) if row[1] is not None else None)
            for row in rows
        }
        if "market_observations" in self.tables:
            rows = connection.execute(  # type: ignore[attr-defined]
                "SELECT DISTINCT series_id, source_key "
                "FROM market_observations"
            ).fetchall()
            self.market_series_ids = {str(row[0]) for row in rows}
            self.market_sources_present = {str(row[1]) for row in rows}
        if "focus_expectations" in self.tables:
            row = connection.execute(  # type: ignore[attr-defined]
                "SELECT EXISTS(SELECT 1 FROM focus_expectations)"
            ).fetchone()
            self.focus_present = bool(row and row[0])

    def _read_rates(self: DbSnapshot, connection: object) -> None:
        if "b3_selic_rates" not in self.tables:
            return
        rows = connection.execute(  # type: ignore[attr-defined]
            "SELECT DISTINCT reference_date FROM b3_selic_rates"
        ).fetchall()
        self.rates_dates = {str(row[0]) for row in rows}

    def _read_calendar(self: DbSnapshot, connection: object) -> None:
        if "holiday_years" not in self.tables:
            return
        rows = connection.execute(  # type: ignore[attr-defined]
            "SELECT year FROM holiday_years"
        ).fetchall()
        self.calendar_years = {int(row[0]) for row in rows}

    def _read_treasury(self: DbSnapshot, connection: object) -> None:
        if "source_metadata" not in self.tables:
            return
        rows = connection.execute(  # type: ignore[attr-defined]
            "SELECT source_key, import_sha256, row_count "
            "FROM source_metadata"
        ).fetchall()
        for row in rows:
            has_rows = bool(row[2] and int(row[2]) > 0)
            self.treasury_meta[str(row[0])] = (
                str(row[1]) if row[1] is not None else None,
                has_rows,
            )

    def _read_services(self: DbSnapshot, connection: object) -> None:
        if "raw_cache_state" in self.tables:
            rows = connection.execute(  # type: ignore[attr-defined]
                "SELECT domain, key, verified_hash FROM raw_cache_state"
            ).fetchall()
            self.raw_state = {
                (str(row[0]), str(row[1])): str(row[2]) for row in rows
            }
        if "cache_migration_audit" in self.tables:
            rows = connection.execute(  # type: ignore[attr-defined]
                "SELECT domain, key, status, reason, file_hash, row_count, "
                "recorded_at FROM cache_migration_audit"
            ).fetchall()
            self.audit = {
                (str(row[0]), str(row[1])): {
                    "status": str(row[2]),
                    "reason": str(row[3]),
                    "file_hash": str(row[4]) if row[4] is not None else "",
                    "row_count": (
                        str(row[5]) if row[5] is not None else ""
                    ),
                    "recorded_at": str(row[6]),
                }
                for row in rows
            }

    def verified(
        self: DbSnapshot, domain: str, key: str, path: Path
    ) -> bool:
        """Return whether the path hash matches the stored stamp."""
        digest = file_sha256(path)
        return (
            digest is not None
            and self.raw_state.get((domain, key)) == digest
        )


__all__ = ["DbSnapshot"]
