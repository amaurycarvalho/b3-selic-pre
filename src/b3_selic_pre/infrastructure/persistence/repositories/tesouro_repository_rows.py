"""Conversão de linhas e decimais do repositório do Tesouro Direto."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.tesouro._parsing import normalizar_texto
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
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    DecimalCodecError,
    scale_for,
    to_scaled,
)

PU_SCALE = scale_for("tesouro.venda.pu")
QTY_SCALE = scale_for("tesouro.venda.quantidade")
VALUE_SCALE = scale_for("tesouro.venda.valor")
RESGATE_PU_SCALE = scale_for("tesouro.resgate.pu")
STOCK_PU_SCALE = scale_for("tesouro.estoque.pu")
STOCK_VALUE_SCALE = scale_for("tesouro.estoque.valor_estoque")
BTD_VALUE_SCALE = scale_for("tesouro.estoque_btd.valor_estoque")


def scaled(value: object, scale: int) -> int:
    """Convert a required Decimal to exact scaled int64."""
    try:
        result = to_scaled(value, scale)
    except DecimalCodecError as exc:
        raise PersistenceValidationError(str(exc)) from exc
    if result is None:
        raise PersistenceValidationError("Valor obrigatório ausente.")
    return result


def row_metadata(row: tuple[object, ...]) -> SourceMetadata:
    """Decode a metadata row in the fixed select order."""
    return SourceMetadata(*row)


def metadata_values(metadata: SourceMetadata) -> tuple[object, ...]:
    """Encode metadata in the fixed insert parameter order."""
    if metadata.source_key not in SOURCE_KEYS:
        raise PersistenceValidationError(
            f"Origem inválida: {metadata.source_key!r}."
        )
    return (
        metadata.source_key,
        metadata.dataset_name,
        metadata.dataset_id,
        metadata.resource_id,
        metadata.resource_url,
        metadata.etag,
        metadata.last_modified,
        metadata.downloaded_at,
        metadata.checked_at,
        metadata.imported_at,
        metadata.size_bytes,
        metadata.row_count,
        metadata.first_data_date,
        metadata.last_data_date,
        metadata.content_sha256,
        metadata.import_sha256,
        metadata.reference_month,
        metadata.published_at,
        metadata.page_url,
        metadata.attachment_url,
        metadata.schema_version,
    )


def matches_title(tipo_titulo: str, titulo: str | None) -> bool:
    """Match a partial accent-insensitive title filter."""
    if not titulo:
        return True
    return normalizar_texto(titulo) in normalizar_texto(tipo_titulo)


def product_id(
    connection: sqlite3.Connection,
    cache: dict[tuple[str, str], int],
    tipo_titulo: str,
    vencimento: str,
) -> int:
    """Resolve or create a product preserving its natural identity."""
    key = (tipo_titulo, vencimento)
    existing = cache.get(key)
    if existing is not None:
        return existing
    row = connection.execute(
        "SELECT id FROM treasury_products "
        "WHERE tipo_titulo = ? AND vencimento = ?",
        (tipo_titulo, vencimento),
    ).fetchone()
    if row is not None:
        cache[key] = int(row[0])
        return int(row[0])
    cursor = connection.execute(
        "INSERT INTO treasury_products (tipo_titulo, vencimento) "
        "VALUES (?, ?)",
        (tipo_titulo, vencimento),
    )
    value = int(cursor.lastrowid)
    cache[key] = value
    return value


def occurrence(
    counts: dict[tuple[object, ...], int], key: tuple[object, ...]
) -> int:
    """Return the next deterministic occurrence for a duplicate key."""
    value = counts.get(key, 0)
    counts[key] = value + 1
    return value


def sales_insert_rows(
    connection: sqlite3.Connection,
    records: Iterable[VendaTesouroDireto],
) -> list[tuple[object, ...]]:
    """Build sales insert rows preserving duplicates by occurrence."""
    cache: dict[tuple[str, str], int] = {}
    counts: dict[tuple[object, ...], int] = {}
    rows: list[tuple[object, ...]] = []
    for record in records:
        pid = product_id(
            connection, cache, record.tipo_titulo, record.vencimento
        )
        key = (
            pid,
            record.data_liquidacao,
            scaled(record.pu, PU_SCALE),
            scaled(record.quantidade, QTY_SCALE),
            scaled(record.valor, VALUE_SCALE),
        )
        rows.append((*key, occurrence(counts, key)))
    return rows


def resgate_insert_rows(
    connection: sqlite3.Connection,
    records: Iterable[ResgateTesouroDireto],
    *,
    has_pu: bool,
) -> list[tuple[object, ...]]:
    """Build redemption/coupon/maturity insert rows."""
    cache: dict[tuple[str, str], int] = {}
    counts: dict[tuple[object, ...], int] = {}
    rows: list[tuple[object, ...]] = []
    for record in records:
        pid = product_id(
            connection, cache, record.tipo_titulo, record.vencimento
        )
        qtd = scaled(record.quantidade, QTY_SCALE)
        valor = scaled(record.valor, VALUE_SCALE)
        if has_pu:
            key = (
                pid,
                record.data_resgate,
                scaled(record.pu, RESGATE_PU_SCALE),
                qtd,
                valor,
            )
        else:
            key = (pid, record.data_resgate, qtd, valor)
        rows.append((*key, occurrence(counts, key)))
    return rows


def inventory_ckan_rows(
    connection: sqlite3.Connection,
    records: Iterable[EstoqueTesouroDireto],
) -> list[tuple[object, ...]]:
    """Build CKAN inventory insert rows."""
    cache: dict[tuple[str, str], int] = {}
    counts: dict[tuple[object, ...], int] = {}
    rows: list[tuple[object, ...]] = []
    for record in records:
        pid = product_id(
            connection, cache, record.tipo_titulo, record.vencimento
        )
        occ = occurrence(counts, (pid, record.mes))
        rows.append(
            (
                pid,
                "ckan",
                record.mes,
                scaled(record.pu, STOCK_PU_SCALE),
                scaled(record.quantidade, QTY_SCALE),
                scaled(record.valor_estoque, STOCK_VALUE_SCALE),
                occ,
            )
        )
    return rows


def inventory_btd_rows(
    connection: sqlite3.Connection,
    records: Iterable[EstoqueMensalTitulo],
) -> list[tuple[object, ...]]:
    """Build BTD inventory insert rows with empty maturity."""
    cache: dict[tuple[str, str], int] = {}
    counts: dict[tuple[object, ...], int] = {}
    rows: list[tuple[object, ...]] = []
    for record in records:
        pid = product_id(connection, cache, record.tipo_titulo, "")
        occ = occurrence(counts, (pid, record.mes))
        rows.append(
            (
                pid,
                "btd",
                record.mes,
                None,
                None,
                scaled(record.valor_estoque, BTD_VALUE_SCALE),
                occ,
            )
        )
    return rows


__all__ = [
    "BTD_VALUE_SCALE",
    "PU_SCALE",
    "QTY_SCALE",
    "RESGATE_PU_SCALE",
    "STOCK_PU_SCALE",
    "STOCK_VALUE_SCALE",
    "VALUE_SCALE",
    "inventory_btd_rows",
    "inventory_ckan_rows",
    "matches_title",
    "metadata_values",
    "occurrence",
    "product_id",
    "resgate_insert_rows",
    "row_metadata",
    "sales_insert_rows",
    "scaled",
]
