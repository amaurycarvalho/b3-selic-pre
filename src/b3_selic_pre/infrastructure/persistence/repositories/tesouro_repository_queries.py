"""Consultas SQLite do repositório normalizado do Tesouro Direto."""

from __future__ import annotations

import sqlite3
from typing import Any

from b3_selic_pre.application.tesouro.ports import (
    SOURCE_KEYS,
    SourceMetadata,
)
from b3_selic_pre.domain.models import (
    EstoqueMensalTitulo,
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.persistence.database import (
    translate_errors,
)
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    from_scaled,
)
from b3_selic_pre.infrastructure.persistence.repositories.tesouro_repository_rows import (
    BTD_VALUE_SCALE,
    PU_SCALE,
    QTY_SCALE,
    RESGATE_PU_SCALE,
    STOCK_PU_SCALE,
    STOCK_VALUE_SCALE,
    VALUE_SCALE,
    matches_title,
    row_metadata,
)


def _redemption_order(
    item: ResgateTesouroDireto,
) -> tuple[object, ...]:
    """Return the deterministic ordering key for redemptions."""
    return (
        -int(item.data_resgate.replace("-", "")),
        item.tipo_resgate,
        item.tipo_titulo,
        item.vencimento,
        item.pu if item.pu is not None else 0,
        item.quantidade,
        item.valor,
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

    def _read_sales_rows(
        self: TesouroQueryMixin,
        connection: sqlite3.Connection,
        inicio: str | None,
        fim: str | None,
    ) -> list[tuple[Any, ...]]:
        return connection.execute(
            "SELECT p.tipo_titulo, p.vencimento, s.data_liquidacao, "
            "s.pu_e6, s.quantidade_e2, s.valor_e2 "
            "FROM treasury_sales s "
            "JOIN treasury_products p ON p.id = s.product_id "
            "WHERE (? IS NULL OR s.data_liquidacao >= ?) "
            "AND (? IS NULL OR s.data_liquidacao <= ?) "
            "ORDER BY s.data_liquidacao DESC, p.tipo_titulo ASC, "
            "p.vencimento ASC, s.pu_e6 ASC, s.quantidade_e2 ASC, "
            "s.valor_e2 ASC, s.occurrence ASC",
            (inicio, inicio, fim, fim),
        ).fetchall()

    def read_sales(
        self: TesouroQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[VendaTesouroDireto]:
        """Read sales with deterministic ordering and filters."""
        with translate_errors(
            "ler vendas do Tesouro"
        ), self.connection() as connection:
            rows = self._read_sales_rows(connection, inicio, fim)
        return [
            VendaTesouroDireto(
                str(row[0]),
                str(row[1]),
                str(row[2]),
                from_scaled(row[3], PU_SCALE),
                from_scaled(row[4], QTY_SCALE),
                from_scaled(row[5], VALUE_SCALE),
            )
            for row in rows
            if matches_title(str(row[0]), titulo)
        ]

    def _redemption_rows(
        self: TesouroQueryMixin,
        connection: sqlite3.Connection,
        source_key: str,
        inicio: str | None,
        fim: str | None,
    ) -> list[tuple[Any, ...]]:
        if source_key == "recompra":
            return connection.execute(
                "SELECT p.tipo_titulo, p.vencimento, "
                "r.data_resgate, r.quantidade_e2, r.valor_e2 "
                "FROM treasury_redemptions r "
                "JOIN treasury_products p ON p.id = r.product_id "
                "WHERE (? IS NULL OR r.data_resgate >= ?) "
                "AND (? IS NULL OR r.data_resgate <= ?) "
                "ORDER BY r.data_resgate DESC, p.tipo_titulo ASC, "
                "p.vencimento ASC, r.quantidade_e2 ASC, "
                "r.valor_e2 ASC, r.occurrence ASC",
                (inicio, inicio, fim, fim),
            ).fetchall()
        if source_key == "cupom":
            return connection.execute(
                "SELECT p.tipo_titulo, p.vencimento, "
                "c.data_resgate, c.pu_e6, c.quantidade_e2, "
                "c.valor_e2 FROM treasury_coupons c "
                "JOIN treasury_products p ON p.id = c.product_id "
                "WHERE (? IS NULL OR c.data_resgate >= ?) "
                "AND (? IS NULL OR c.data_resgate <= ?) "
                "ORDER BY c.data_resgate DESC, p.tipo_titulo ASC, "
                "p.vencimento ASC, c.pu_e6 ASC, "
                "c.quantidade_e2 ASC, c.valor_e2 ASC, "
                "c.occurrence ASC",
                (inicio, inicio, fim, fim),
            ).fetchall()
        return connection.execute(
            "SELECT p.tipo_titulo, p.vencimento, "
            "m.data_resgate, m.pu_e6, m.quantidade_e2, "
            "m.valor_e2 FROM treasury_maturities m "
            "JOIN treasury_products p ON p.id = m.product_id "
            "WHERE (? IS NULL OR m.data_resgate >= ?) "
            "AND (? IS NULL OR m.data_resgate <= ?) "
            "ORDER BY m.data_resgate DESC, p.tipo_titulo ASC, "
            "p.vencimento ASC, m.pu_e6 ASC, "
            "m.quantidade_e2 ASC, m.valor_e2 ASC, "
            "m.occurrence ASC",
            (inicio, inicio, fim, fim),
        ).fetchall()

    def _decode_resgates(
        self: TesouroQueryMixin,
        rows: list[tuple[Any, ...]],
        source_key: str,
        titulo: str | None,
    ) -> list[ResgateTesouroDireto]:
        result: list[ResgateTesouroDireto] = []
        for row in rows:
            if not matches_title(str(row[0]), titulo):
                continue
            if source_key == "recompra":
                result.append(
                    ResgateTesouroDireto(
                        "recompra",
                        str(row[0]),
                        str(row[1]),
                        str(row[2]),
                        None,
                        from_scaled(row[3], QTY_SCALE),
                        from_scaled(row[4], VALUE_SCALE),
                    )
                )
                continue
            result.append(
                ResgateTesouroDireto(
                    source_key,
                    str(row[0]),
                    str(row[1]),
                    str(row[2]),
                    from_scaled(row[3], RESGATE_PU_SCALE),
                    from_scaled(row[4], QTY_SCALE),
                    from_scaled(row[5], VALUE_SCALE),
                )
            )
        return result

    def read_resgates(
        self: TesouroQueryMixin,
        *,
        tipo_resgate: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read redemptions filtered by type, period and title."""
        if tipo_resgate is None:
            keys = ("recompra", "cupom", "vencimento")
        elif tipo_resgate in ("recompra", "cupom", "vencimento"):
            keys = (tipo_resgate,)
        else:
            return []
        records: list[ResgateTesouroDireto] = []
        with translate_errors(
            "ler resgates do Tesouro"
        ), self.connection() as connection:
            for key in keys:
                rows = self._redemption_rows(
                    connection, key, inicio, fim
                )
                records.extend(
                    self._decode_resgates(rows, key, titulo)
                )
        return sorted(records, key=_redemption_order)

    def read_redemptions(
        self: TesouroQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read early redemptions."""
        return self.read_resgates(
            tipo_resgate="recompra",
            inicio=inicio,
            fim=fim,
            titulo=titulo,
        )

    def read_coupons(
        self: TesouroQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read coupons."""
        return self.read_resgates(
            tipo_resgate="cupom",
            inicio=inicio,
            fim=fim,
            titulo=titulo,
        )

    def read_maturities(
        self: TesouroQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read maturities."""
        return self.read_resgates(
            tipo_resgate="vencimento",
            inicio=inicio,
            fim=fim,
            titulo=titulo,
        )

    def read_inventory_ckan(
        self: TesouroQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[EstoqueTesouroDireto]:
        """Read CKAN inventory filtered by month and title."""
        with translate_errors(
            "ler estoque CKAN do Tesouro"
        ), self.connection() as connection:
            rows = connection.execute(
                "SELECT p.tipo_titulo, p.vencimento, i.mes, "
                "i.pu_e6, i.quantidade_e2, i.valor_estoque_e2 "
                "FROM treasury_inventory i "
                "JOIN treasury_products p ON p.id = i.product_id "
                "WHERE i.source = 'ckan' "
                "AND (? IS NULL OR i.mes >= ?) "
                "AND (? IS NULL OR i.mes <= ?) "
                "ORDER BY i.mes DESC, p.tipo_titulo ASC, "
                "p.vencimento ASC, i.pu_e6 ASC, "
                "i.occurrence ASC",
                (inicio, inicio, fim, fim),
            ).fetchall()
        return [
            EstoqueTesouroDireto(
                str(row[0]),
                str(row[1]),
                str(row[2]),
                from_scaled(row[3], STOCK_PU_SCALE),
                from_scaled(row[4], QTY_SCALE),
                from_scaled(row[5], STOCK_VALUE_SCALE),
            )
            for row in rows
            if matches_title(str(row[0]), titulo)
        ]

    def read_inventory_btd(
        self: TesouroQueryMixin,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[EstoqueMensalTitulo]:
        """Read BTD inventory overlay filtered by month and title."""
        with translate_errors(
            "ler estoque BTD do Tesouro"
        ), self.connection() as connection:
            rows = connection.execute(
                "SELECT p.tipo_titulo, i.mes, i.valor_estoque_e2 "
                "FROM treasury_inventory i "
                "JOIN treasury_products p ON p.id = i.product_id "
                "WHERE i.source = 'btd' "
                "AND (? IS NULL OR i.mes >= ?) "
                "AND (? IS NULL OR i.mes <= ?) "
                "ORDER BY i.mes DESC, p.tipo_titulo ASC, "
                "i.occurrence ASC",
                (inicio, inicio, fim, fim),
            ).fetchall()
        return [
            EstoqueMensalTitulo(
                str(row[0]),
                str(row[1]),
                from_scaled(row[2], BTD_VALUE_SCALE),
            )
            for row in rows
            if matches_title(str(row[0]), titulo)
        ]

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
