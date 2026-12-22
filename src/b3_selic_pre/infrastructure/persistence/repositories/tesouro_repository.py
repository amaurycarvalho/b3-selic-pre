"""Repositório SQLite normalizado do Tesouro Direto."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.tesouro.ports import SourceMetadata
from b3_selic_pre.domain.models import (
    EstoqueMensalTitulo,
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.persistence.database import (
    translate_errors,
)
from b3_selic_pre.infrastructure.persistence.repositories.base import (
    SqliteRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.tesouro_repository_queries import (
    TesouroQueryMixin,
)
from b3_selic_pre.infrastructure.persistence.repositories.tesouro_repository_reads import (
    TesouroReadMixin,
)
from b3_selic_pre.infrastructure.persistence.repositories.tesouro_repository_rows import (
    inventory_btd_rows,
    inventory_ckan_rows,
    metadata_values,
    resgate_insert_rows,
    sales_insert_rows,
)


class SqliteTesouroRepository(
    TesouroQueryMixin, TesouroReadMixin, SqliteRepository
):
    """SQLite adapter with static SQL and scaled decimals for Tesouro."""

    def __init__(
        self: SqliteTesouroRepository, database: object
    ) -> None:
        """Store the database and reset lazy initialization state."""
        super().__init__(database)  # type: ignore[arg-type]
        self._schema_ready = False

    def _ensure_schema(self: SqliteTesouroRepository) -> None:
        if self._schema_ready:
            return
        self.database.initialize()
        self._schema_ready = True

    @contextmanager
    def connection(
        self: SqliteTesouroRepository,
    ) -> Iterator[sqlite3.Connection]:
        """Yield a connection after ensuring the Tesouro schema exists."""
        self._ensure_schema()
        with super().connection() as connection:
            yield connection

    @contextmanager
    def transaction(
        self: SqliteTesouroRepository,
    ) -> Iterator[sqlite3.Connection]:
        """Yield a write transaction after ensuring the schema exists."""
        self._ensure_schema()
        with super().transaction() as connection:
            yield connection

    def _unchanged(
        self: SqliteTesouroRepository,
        connection: sqlite3.Connection,
        metadata: SourceMetadata,
    ) -> bool:
        digest = metadata.import_sha256
        if not digest:
            return False
        return self._stored_hash(
            connection, metadata.source_key
        ) == digest and self._source_has_rows(
            connection, metadata.source_key
        )

    def _upsert_metadata(
        self: SqliteTesouroRepository,
        connection: sqlite3.Connection,
        metadata: SourceMetadata,
    ) -> None:
        connection.execute(
            "INSERT INTO source_metadata ("
            "source_key, dataset_name, dataset_id, resource_id, "
            "resource_url, etag, last_modified, downloaded_at, "
            "checked_at, imported_at, size_bytes, row_count, "
            "first_data_date, last_data_date, content_sha256, "
            "import_sha256, reference_month, published_at, page_url, "
            "attachment_url, schema_version"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
            "?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(source_key) DO UPDATE SET "
            "dataset_name = excluded.dataset_name, "
            "dataset_id = excluded.dataset_id, "
            "resource_id = excluded.resource_id, "
            "resource_url = excluded.resource_url, "
            "etag = excluded.etag, "
            "last_modified = excluded.last_modified, "
            "downloaded_at = excluded.downloaded_at, "
            "checked_at = excluded.checked_at, "
            "imported_at = excluded.imported_at, "
            "size_bytes = excluded.size_bytes, "
            "row_count = excluded.row_count, "
            "first_data_date = excluded.first_data_date, "
            "last_data_date = excluded.last_data_date, "
            "content_sha256 = excluded.content_sha256, "
            "import_sha256 = excluded.import_sha256, "
            "reference_month = excluded.reference_month, "
            "published_at = excluded.published_at, "
            "page_url = excluded.page_url, "
            "attachment_url = excluded.attachment_url, "
            "schema_version = excluded.schema_version",
            metadata_values(metadata),
        )

    def replace_sales(
        self: SqliteTesouroRepository,
        records: Iterable[VendaTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace sales; skip when the import hash matches."""
        with translate_errors(
            "substituir vendas do Tesouro"
        ), self.transaction() as connection:
            if self._unchanged(connection, metadata):
                return False
            connection.execute("DELETE FROM treasury_sales")
            connection.executemany(
                "INSERT INTO treasury_sales ("
                "product_id, data_liquidacao, pu_e6, quantidade_e2, "
                "valor_e2, occurrence"
                ") VALUES (?, ?, ?, ?, ?, ?)",
                sales_insert_rows(connection, records),
            )
            self._upsert_metadata(connection, metadata)
        return True

    def _insert_resgates(
        self: SqliteTesouroRepository,
        connection: sqlite3.Connection,
        source_key: str,
        records: Iterable[ResgateTesouroDireto],
    ) -> None:
        if source_key == "recompra":
            connection.execute(
                "DELETE FROM treasury_redemptions"
            )
            connection.executemany(
                "INSERT INTO treasury_redemptions ("
                "product_id, data_resgate, quantidade_e2, "
                "valor_e2, occurrence"
                ") VALUES (?, ?, ?, ?, ?)",
                resgate_insert_rows(
                    connection, records, has_pu=False
                ),
            )
        elif source_key == "cupom":
            connection.execute("DELETE FROM treasury_coupons")
            connection.executemany(
                "INSERT INTO treasury_coupons ("
                "product_id, data_resgate, pu_e6, quantidade_e2, "
                "valor_e2, occurrence"
                ") VALUES (?, ?, ?, ?, ?, ?)",
                resgate_insert_rows(
                    connection, records, has_pu=True
                ),
            )
        else:
            connection.execute(
                "DELETE FROM treasury_maturities"
            )
            connection.executemany(
                "INSERT INTO treasury_maturities ("
                "product_id, data_resgate, pu_e6, quantidade_e2, "
                "valor_e2, occurrence"
                ") VALUES (?, ?, ?, ?, ?, ?)",
                resgate_insert_rows(
                    connection, records, has_pu=True
                ),
            )

    def _replace_resgates(
        self: SqliteTesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
        source_key: str,
    ) -> bool:
        if metadata.source_key != source_key:
            raise PersistenceValidationError(
                f"Origem esperada {source_key!r}; "
                f"recebida {metadata.source_key!r}."
            )
        with translate_errors(
            f"substituir {source_key} do Tesouro"
        ), self.transaction() as connection:
            if self._unchanged(connection, metadata):
                return False
            self._insert_resgates(
                connection, source_key, records
            )
            self._upsert_metadata(connection, metadata)
        return True

    def replace_redemptions(
        self: SqliteTesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace early redemptions."""
        return self._replace_resgates(
            records, metadata, "recompra"
        )

    def replace_coupons(
        self: SqliteTesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace coupon payments."""
        return self._replace_resgates(records, metadata, "cupom")

    def replace_maturities(
        self: SqliteTesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace maturities."""
        return self._replace_resgates(
            records, metadata, "vencimento"
        )

    def _replace_inventory(
        self: SqliteTesouroRepository,
        records: Iterable[object],
        metadata: SourceMetadata,
        source: str,
    ) -> bool:
        expected = "estoque" if source == "ckan" else "estoque-btd"
        if metadata.source_key != expected:
            raise PersistenceValidationError(
                f"Origem esperada {expected!r}; "
                f"recebida {metadata.source_key!r}."
            )
        with translate_errors(
            f"substituir estoque {source} do Tesouro"
        ), self.transaction() as connection:
            if self._unchanged(connection, metadata):
                return False
            rows = (
                inventory_ckan_rows(connection, records)  # type: ignore[arg-type]
                if source == "ckan"
                else inventory_btd_rows(connection, records)  # type: ignore[arg-type]
            )
            if source == "ckan":
                connection.execute(
                    "DELETE FROM treasury_inventory "
                    "WHERE source = 'ckan'"
                )
            else:
                connection.execute(
                    "DELETE FROM treasury_inventory "
                    "WHERE source = 'btd'"
                )
            connection.executemany(
                "INSERT INTO treasury_inventory ("
                "product_id, source, mes, pu_e6, quantidade_e2, "
                "valor_estoque_e2, occurrence"
                ") VALUES (?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            self._upsert_metadata(connection, metadata)
        return True

    def replace_inventory_ckan(
        self: SqliteTesouroRepository,
        records: Iterable[EstoqueTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace the CKAN inventory."""
        return self._replace_inventory(records, metadata, "ckan")

    def replace_inventory_btd(
        self: SqliteTesouroRepository,
        records: Iterable[EstoqueMensalTitulo],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace the BTD inventory overlay."""
        return self._replace_inventory(records, metadata, "btd")


__all__ = ["SqliteTesouroRepository"]
