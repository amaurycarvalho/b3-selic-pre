"""Migrações versionadas por ``PRAGMA user_version``, append-only."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from b3_selic_pre.application.errors import PersistenceMigrationError
from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    map_sqlite_error,
)
from b3_selic_pre.infrastructure.persistence.transaction import transaction_on


@dataclass(frozen=True)
class Migration:
    """One append-only schema migration with static statements."""

    version: int
    statements: tuple[str, ...] = ()
    description: str = ""
    destructive: bool = False


_SOURCE_METADATA_DDL = (
    "CREATE TABLE source_metadata ("
    "source_key TEXT PRIMARY KEY "
    "CHECK (source_key IN ('vendas', 'recompra', 'cupom', "
    "'vencimento', 'estoque', 'estoque-btd')), "
    "dataset_name TEXT, dataset_id TEXT, resource_id TEXT, "
    "resource_url TEXT, etag TEXT, last_modified TEXT, "
    "downloaded_at TEXT, checked_at TEXT, imported_at TEXT, "
    "size_bytes INTEGER, row_count INTEGER, first_data_date TEXT, "
    "last_data_date TEXT, content_sha256 TEXT, import_sha256 TEXT, "
    "reference_month TEXT, published_at TEXT, page_url TEXT, "
    "attachment_url TEXT, schema_version INTEGER)"
)

_TESOURO_SCHEMA_STATEMENTS: tuple[str, ...] = (
    _SOURCE_METADATA_DDL,
    ("CREATE TABLE treasury_products ("
    "id INTEGER PRIMARY KEY, "
    "tipo_titulo TEXT NOT NULL, "
    "vencimento TEXT NOT NULL DEFAULT '', "
    "UNIQUE (tipo_titulo, vencimento))"),
    ("CREATE TABLE treasury_sales ("
    "product_id INTEGER NOT NULL "
    "REFERENCES treasury_products(id), "
    "data_liquidacao TEXT NOT NULL, pu_e6 INTEGER NOT NULL, "
    "quantidade_e2 INTEGER NOT NULL, valor_e2 INTEGER NOT NULL, "
    "occurrence INTEGER NOT NULL DEFAULT 0 CHECK (occurrence >= 0), "
    "UNIQUE (product_id, data_liquidacao, pu_e6, quantidade_e2, "
    "valor_e2, occurrence))"),
    ("CREATE TABLE treasury_redemptions ("
    "product_id INTEGER NOT NULL "
    "REFERENCES treasury_products(id), "
    "data_resgate TEXT NOT NULL, quantidade_e2 INTEGER NOT NULL, "
    "valor_e2 INTEGER NOT NULL, "
    "occurrence INTEGER NOT NULL DEFAULT 0 CHECK (occurrence >= 0), "
    "UNIQUE (product_id, data_resgate, quantidade_e2, valor_e2, "
    "occurrence))"),
    ("CREATE TABLE treasury_coupons ("
    "product_id INTEGER NOT NULL "
    "REFERENCES treasury_products(id), "
    "data_resgate TEXT NOT NULL, pu_e6 INTEGER NOT NULL, "
    "quantidade_e2 INTEGER NOT NULL, valor_e2 INTEGER NOT NULL, "
    "occurrence INTEGER NOT NULL DEFAULT 0 CHECK (occurrence >= 0), "
    "UNIQUE (product_id, data_resgate, pu_e6, quantidade_e2, "
    "valor_e2, occurrence))"),
    ("CREATE TABLE treasury_maturities ("
    "product_id INTEGER NOT NULL "
    "REFERENCES treasury_products(id), "
    "data_resgate TEXT NOT NULL, pu_e6 INTEGER NOT NULL, "
    "quantidade_e2 INTEGER NOT NULL, valor_e2 INTEGER NOT NULL, "
    "occurrence INTEGER NOT NULL DEFAULT 0 CHECK (occurrence >= 0), "
    "UNIQUE (product_id, data_resgate, pu_e6, quantidade_e2, "
    "valor_e2, occurrence))"),
    ("CREATE TABLE treasury_inventory ("
    "product_id INTEGER NOT NULL "
    "REFERENCES treasury_products(id), "
    "source TEXT NOT NULL CHECK (source IN ('ckan', 'btd')), "
    "mes TEXT NOT NULL, pu_e6 INTEGER, quantidade_e2 INTEGER, "
    "valor_estoque_e2 INTEGER NOT NULL, "
    "occurrence INTEGER NOT NULL DEFAULT 0 CHECK (occurrence >= 0), "
    "UNIQUE (source, product_id, mes, occurrence))"),
    ("CREATE INDEX idx_treasury_sales_date "
    "ON treasury_sales (data_liquidacao)"),
    ("CREATE INDEX idx_treasury_redemptions_date "
    "ON treasury_redemptions (data_resgate)"),
    ("CREATE INDEX idx_treasury_coupons_date "
    "ON treasury_coupons (data_resgate)"),
    ("CREATE INDEX idx_treasury_maturities_date "
    "ON treasury_maturities (data_resgate)"),
    ("CREATE INDEX idx_treasury_inventory_month "
    "ON treasury_inventory (source, mes)"),
)

_MARKET_SCHEMA_STATEMENTS: tuple[str, ...] = (
    ("CREATE TABLE market_series ("
     "series_id TEXT PRIMARY KEY, "
     "name TEXT NOT NULL, "
     "description TEXT, "
     "unit TEXT NOT NULL, "
     "primary_source TEXT, "
     "alternative_source TEXT, "
     "periodicity TEXT NOT NULL, "
     "interpretation_rules TEXT, "
     "method TEXT NOT NULL, "
     "scale INTEGER NOT NULL CHECK (scale >= 0))"),
    ("CREATE TABLE market_observations ("
     "series_id TEXT NOT NULL REFERENCES market_series(series_id), "
     "reference_date TEXT NOT NULL, "
     "source_key TEXT NOT NULL, "
     "value_scaled INTEGER NOT NULL, "
     "unit TEXT NOT NULL, "
     "method TEXT NOT NULL, "
     "fetched_at TEXT NOT NULL, "
     "imported_at TEXT NOT NULL, "
     "PRIMARY KEY (series_id, reference_date, source_key))"),
    ("CREATE TABLE focus_expectations ("
     "indicator TEXT NOT NULL, "
     "reference_year INTEGER NOT NULL, "
     "publication_date TEXT NOT NULL DEFAULT '', "
     "statistic TEXT NOT NULL, "
     "source_key TEXT NOT NULL, "
     "value_text TEXT NOT NULL, "
     "fetched_at TEXT NOT NULL, "
     "imported_at TEXT NOT NULL, "
     "PRIMARY KEY (indicator, reference_year, statistic, source_key, "
     "publication_date))"),
    ("CREATE TABLE market_import_state ("
     "source_key TEXT PRIMARY KEY, "
     "content_hash TEXT NOT NULL, "
     "imported_at TEXT NOT NULL, "
     "last_reference_date TEXT)"),
)

_RATES_SCHEMA_STATEMENTS: tuple[str, ...] = (
    ("CREATE TABLE b3_selic_rates ("
     "reference_date TEXT NOT NULL, "
     "day_252 INTEGER NOT NULL CHECK (day_252 >= 0), "
     "day_360 INTEGER NOT NULL CHECK (day_360 >= 0), "
     "rate_scaled INTEGER NOT NULL, "
     "rate_original TEXT NOT NULL, "
     "source TEXT NOT NULL "
     "CHECK (source IN ('GetList', 'GetDownloadFile')), "
     "fetched_at TEXT NOT NULL, "
     "ttl_minutes INTEGER CHECK (ttl_minutes IS NULL OR ttl_minutes > 0), "
     "PRIMARY KEY (reference_date, day_252, day_360))"),
)

_HOLIDAY_SCHEMA_STATEMENTS: tuple[str, ...] = (
    ("CREATE TABLE holiday_years ("
     "year INTEGER PRIMARY KEY, "
     "source TEXT NOT NULL, "
     "source_url TEXT NOT NULL DEFAULT '', "
     "fetched_at TEXT NOT NULL DEFAULT '', "
     "ttl_seconds INTEGER, "
     "published INTEGER NOT NULL CHECK (published IN (0, 1)))"),
    ("CREATE TABLE holidays ("
     "date TEXT PRIMARY KEY, "
     "year INTEGER NOT NULL "
     "REFERENCES holiday_years(year) ON DELETE CASCADE, "
     "name TEXT NOT NULL, "
     "category TEXT NOT NULL CHECK (category IN ('ANBIMA', 'B3')))"),
    "CREATE INDEX idx_holidays_year ON holidays (year)",
    ("CREATE TABLE raw_cache_state ("
     "domain TEXT NOT NULL, "
     "key TEXT NOT NULL, "
     "verified_at TEXT NOT NULL, "
     "verified_hash TEXT NOT NULL, "
     "PRIMARY KEY (domain, key))"),
)

_RATES_V5_STATEMENTS: tuple[str, ...] = (
    (
        "CREATE TABLE b3_selic_rates_v5 ("
        "reference_date TEXT NOT NULL, "
        "day_252 INTEGER NOT NULL CHECK (day_252 >= 0), "
        "day_360 INTEGER NOT NULL CHECK (day_360 >= 0), "
        "rate_scaled INTEGER NOT NULL, "
        "rate_original TEXT NOT NULL, "
        "source TEXT NOT NULL CHECK (source IN "
        "('GetList', 'GetDownloadFile', 'LegacyCache')), "
        "fetched_at TEXT NOT NULL, "
        "ttl_minutes INTEGER CHECK (ttl_minutes IS NULL OR ttl_minutes > 0), "
        "PRIMARY KEY (reference_date, day_252, day_360))"
    ),
    (
        "INSERT INTO b3_selic_rates_v5 ("
        "reference_date, day_252, day_360, rate_scaled, rate_original, "
        "source, fetched_at, ttl_minutes"
        ") SELECT reference_date, day_252, day_360, rate_scaled, "
        "rate_original, source, fetched_at, ttl_minutes "
        "FROM b3_selic_rates"
    ),
    "DROP TABLE b3_selic_rates",
    "ALTER TABLE b3_selic_rates_v5 RENAME TO b3_selic_rates",
)

_MIGRATION_AUDIT_AND_DERIVED_STATEMENTS: tuple[str, ...] = (
    (
        "CREATE TABLE cache_migration_audit ("
        "domain TEXT NOT NULL, "
        "key TEXT NOT NULL, "
        "status TEXT NOT NULL CHECK (status IN "
        "('imported', 'already_present', 'conflict', "
        "'preserved_invalid', 'failed')), "
        "reason TEXT NOT NULL DEFAULT '', "
        "file_hash TEXT, "
        "row_count INTEGER, "
        "recorded_at TEXT NOT NULL, "
        "PRIMARY KEY (domain, key))"
    ),
    (
        "CREATE TABLE derived_payload_cache ("
        "cache_kind TEXT NOT NULL, "
        "cache_key TEXT NOT NULL, "
        "schema_version INTEGER NOT NULL, "
        "sources_json TEXT NOT NULL DEFAULT '{}', "
        "latest_data_date TEXT, "
        "generated_at TEXT NOT NULL, "
        "payload_json TEXT NOT NULL, "
        "checksum_sha256 TEXT NOT NULL, "
        "PRIMARY KEY (cache_kind, cache_key))"
    ),
    (
        "CREATE INDEX idx_derived_payload_latest "
        "ON derived_payload_cache (cache_kind, latest_data_date)"
    ),
)

DEFAULT_MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        1,
        _TESOURO_SCHEMA_STATEMENTS,
        description="Schema normalizado do Tesouro Direto",
    ),
    Migration(
        2,
        _MARKET_SCHEMA_STATEMENTS,
        description="Schema normalizado de séries de mercado e Focus",
    ),
    Migration(
        3,
        _RATES_SCHEMA_STATEMENTS,
        description="Schema do histórico de taxas SELIC Pré",
    ),
    Migration(
        4,
        _HOLIDAY_SCHEMA_STATEMENTS,
        description="Schema de feriados e estado do cache bruto",
    ),
    Migration(
        5,
        (*_RATES_V5_STATEMENTS, *_MIGRATION_AUDIT_AND_DERIVED_STATEMENTS),
        description=(
            "Auditoria de migração, cache derivado e origem LegacyCache"
        ),
    ),
)


def _normalized_statements(migration: Migration) -> tuple[str, ...]:
    raw = migration.statements
    if isinstance(raw, str):
        return (raw,)
    return tuple(raw)


def validate_migrations(migrations: Sequence[Migration]) -> None:
    """Reject non-sequential, duplicated or non-positive versions."""
    expected = 1
    for migration in migrations:
        if not isinstance(migration, Migration):
            raise PersistenceMigrationError(
                "Registro de migração contém entrada inválida."
            )
        if isinstance(migration.version, bool) or not isinstance(
            migration.version, int
        ):
            raise PersistenceMigrationError(
                "Versão de migração deve ser inteira."
            )
        if migration.version != expected:
            raise PersistenceMigrationError(
                "Migrações devem ser sequenciais e append-only: "
                f"esperada {expected}, encontrada {migration.version}."
            )
        expected += 1


def pending_migrations(
    current_version: int,
    migrations: Sequence[Migration],
) -> list[Migration]:
    """Return non-destructive pending migrations in order."""
    pending: list[Migration] = []
    for migration in sorted(migrations, key=lambda item: item.version):
        if migration.version <= current_version:
            continue
        if migration.destructive:
            break
        pending.append(migration)
    return pending


def _read_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row else 0


def _apply_one(
    connection: sqlite3.Connection, migration: Migration
) -> None:
    try:
        for statement in _normalized_statements(migration):
            connection.execute(statement)
        # semgrep note: PRAGMA user_version não aceita parâmetro vinculado e o valor é convertido com int().
        connection.execute(f"PRAGMA user_version = {int(migration.version)}")  # nosemgrep
    except sqlite3.Error as exc:
        mapped = map_sqlite_error(exc, "aplicar migração")
        raise PersistenceMigrationError(str(mapped)) from exc


def _migrate_connection(
    connection: sqlite3.Connection,
    migrations: Sequence[Migration],
) -> int:
    with transaction_on(connection, immediate=True):
        current = _read_version(connection)
        if current > len(migrations):
            raise PersistenceMigrationError(
                f"Banco na versão {current}, maior que o schema conhecido "
                f"({len(migrations)})."
            )
        for migration in pending_migrations(current, migrations):
            _apply_one(connection, migration)
            current = migration.version
    return current


def apply_migrations(
    target: Database | sqlite3.Connection,
    migrations: Iterable[Migration] = DEFAULT_MIGRATIONS,
) -> int:
    """Apply only pending migrations transactionally and return the version."""
    registry = tuple(migrations)
    validate_migrations(registry)
    if isinstance(target, sqlite3.Connection):
        return _migrate_connection(target, registry)
    connection = target.connect()
    try:
        return _migrate_connection(connection, registry)
    finally:
        connection.close()


__all__ = [
    "DEFAULT_MIGRATIONS",
    "Migration",
    "apply_migrations",
    "pending_migrations",
    "validate_migrations",
]
