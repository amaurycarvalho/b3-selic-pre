"""Consultas SQLite do repositório normalizado do Tesouro Direto."""

from __future__ import annotations

import sqlite3

from b3_selic_pre.application.tesouro.ports import (
    SOURCE_KEYS,
    SourceMetadata,
)
from b3_selic_pre.infrastructure.persistence.database import (
    translate_errors,
)
from b3_selic_pre.infrastructure.persistence.repositories.tesouro_repository_rows import (
    row_metadata,
)


class TesouroQueryMixin:
    """Read-only metadata, queries and availability checks."""

    def _stored_hash(
        self: TesouroQueryMixin, connection: sqlite3.Connection, source_key: str
    ) -> str | None:
        row = connection.execute(
            "SELECT import_sha256 FROM source_metadata "
            "WHERE source_key = ?",
            (source_key,),
        ).fetchone()
        return str(row[0]) if row is not None and row[0] is not None else None

    def _source_has_rows(
        self: TesouroQueryMixin, connection: sqlite3.Connection, source_key: str
    ) -> bool:
        if source_key == "vendas":
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM treasury_sales)"
            ).fetchone()
        elif source_key == "recompra":
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM treasury_redemptions)"
            ).fetchone()
        elif source_key == "cupom":
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM treasury_coupons)"
            ).fetchone()
        elif source_key == "vencimento":
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM treasury_maturities)"
            ).fetchone()
        elif source_key == "estoque":
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM treasury_inventory "
                "WHERE source = 'ckan')"
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM treasury_inventory "
                "WHERE source = 'btd')"
            ).fetchone()
        return bool(row and row[0])

    def metadata(self: TesouroQueryMixin, source_key: str) -> SourceMetadata | None:
        """Return metadata of one origin."""
        with translate_errors(
            "ler metadados do Tesouro"
        ), self.connection() as connection:
            row = connection.execute(
                "SELECT source_key, dataset_name, dataset_id, "
                "resource_id, resource_url, etag, last_modified, "
                "downloaded_at, checked_at, imported_at, size_bytes, "
                "row_count, first_data_date, last_data_date, "
                "content_sha256, import_sha256, reference_month, "
                "published_at, page_url, attachment_url, "
                "schema_version FROM source_metadata "
                "WHERE source_key = ?",
                (source_key,),
            ).fetchone()
        return row_metadata(tuple(row)) if row is not None else None

    def metadata_all(self: TesouroQueryMixin) -> list[SourceMetadata]:
        """Return metadata of every stored origin."""
        with translate_errors(
            "ler metadados do Tesouro"
        ), self.connection() as connection:
            rows = connection.execute(
                "SELECT source_key, dataset_name, dataset_id, "
                "resource_id, resource_url, etag, last_modified, "
                "downloaded_at, checked_at, imported_at, size_bytes, "
                "row_count, first_data_date, last_data_date, "
                "content_sha256, import_sha256, reference_month, "
                "published_at, page_url, attachment_url, "
                "schema_version FROM source_metadata "
                "ORDER BY source_key"
            ).fetchall()
        return [row_metadata(tuple(row)) for row in rows]

    def has_source(self: TesouroQueryMixin, source_key: str) -> bool:
        """Return whether an origin has rows."""
        if source_key not in SOURCE_KEYS:
            return False
        with translate_errors(
            "consultar disponibilidade do Tesouro"
        ), self.connection() as connection:
            return self._source_has_rows(connection, source_key)

    def has_sales(self: TesouroQueryMixin) -> bool:
        """Return whether sales are stored."""
        return self.has_source("vendas")

    def has_resgates(self: TesouroQueryMixin) -> bool:
        """Return whether any redemption is stored."""
        return any(
            self.has_source(key)
            for key in ("recompra", "cupom", "vencimento")
        )

    def has_inventory_ckan(self: TesouroQueryMixin) -> bool:
        """Return whether CKAN inventory is stored."""
        return self.has_source("estoque")

    def has_inventory_btd(self: TesouroQueryMixin) -> bool:
        """Return whether BTD inventory is stored."""
        return self.has_source("estoque-btd")


__all__ = ["TesouroQueryMixin"]
