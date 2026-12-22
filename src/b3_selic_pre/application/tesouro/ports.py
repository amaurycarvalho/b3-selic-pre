"""Portas e modelos de persistência do Tesouro Direto."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from b3_selic_pre.domain.models import (
    EstoqueMensalTitulo,
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)

SOURCE_KEYS = (
    "vendas",
    "recompra",
    "cupom",
    "vencimento",
    "estoque",
    "estoque-btd",
)


@dataclass(frozen=True)
class SourceMetadata:
    """Proveniência e estado de importação de uma origem lógica."""

    source_key: str
    dataset_name: str | None = None
    dataset_id: str | None = None
    resource_id: str | None = None
    resource_url: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    downloaded_at: str | None = None
    checked_at: str | None = None
    imported_at: str | None = None
    size_bytes: int | None = None
    row_count: int | None = None
    first_data_date: str | None = None
    last_data_date: str | None = None
    content_sha256: str | None = None
    import_sha256: str | None = None
    reference_month: str | None = None
    published_at: str | None = None
    page_url: str | None = None
    attachment_url: str | None = None
    schema_version: int | None = None

    def as_dict(self: SourceMetadata) -> dict[str, object]:
        """Return the metadata in the legacy cache-metadata shape."""
        return {
            "schema_version": self.schema_version,
            "dataset_name": self.dataset_name,
            "dataset_id": self.dataset_id,
            "resource_id": self.resource_id,
            "resource_url": self.resource_url,
            "etag": self.etag,
            "last_modified": self.last_modified,
            "downloaded_at": self.downloaded_at,
            "checked_at": self.checked_at,
            "imported_at": self.imported_at,
            "size_bytes": self.size_bytes,
            "row_count": self.row_count,
            "first_data_date": self.first_data_date,
            "last_data_date": self.last_data_date,
            "sha256": self.content_sha256,
            "content_sha256": self.content_sha256,
            "import_sha256": self.import_sha256,
            "reference_month": self.reference_month,
            "published_at": self.published_at,
            "page_url": self.page_url,
            "attachment_url": self.attachment_url,
        }


class TesouroRepository(Protocol):
    """Contrato de armazenamento normalizado e consultas do Tesouro."""

    def replace_sales(
        self: TesouroRepository,
        records: Iterable[VendaTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace sales for the origin; return whether changed."""

    def replace_redemptions(
        self: TesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace early redemptions without PU."""

    def replace_coupons(
        self: TesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace coupon payments."""

    def replace_maturities(
        self: TesouroRepository,
        records: Iterable[ResgateTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace maturities."""

    def replace_inventory_ckan(
        self: TesouroRepository,
        records: Iterable[EstoqueTesouroDireto],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace the detailed CKAN monthly inventory."""

    def replace_inventory_btd(
        self: TesouroRepository,
        records: Iterable[EstoqueMensalTitulo],
        metadata: SourceMetadata,
    ) -> bool:
        """Atomically replace the aggregated BTD monthly overlay."""

    def metadata(
        self: TesouroRepository, source_key: str
    ) -> SourceMetadata | None:
        """Return stored metadata for one origin, if present."""

    def metadata_all(self: TesouroRepository) -> list[SourceMetadata]:
        """Return stored metadata for every origin."""

    def read_sales(
        self: TesouroRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[VendaTesouroDireto]:
        """Read sales filtered by settlement period and title."""

    def read_resgates(
        self: TesouroRepository,
        *,
        tipo_resgate: str | None = None,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read redemptions filtered by type, period and title."""

    def read_redemptions(
        self: TesouroRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read early redemptions filtered by period and title."""

    def read_coupons(
        self: TesouroRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read coupons filtered by period and title."""

    def read_maturities(
        self: TesouroRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[ResgateTesouroDireto]:
        """Read maturities filtered by period and title."""

    def read_inventory_ckan(
        self: TesouroRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[EstoqueTesouroDireto]:
        """Read CKAN stock filtered by month and title."""

    def read_inventory_btd(
        self: TesouroRepository,
        *,
        inicio: str | None = None,
        fim: str | None = None,
        titulo: str | None = None,
    ) -> list[EstoqueMensalTitulo]:
        """Read BTD overlay stock filtered by month and title."""

    def has_source(
        self: TesouroRepository, source_key: str
    ) -> bool:
        """Return whether an origin currently has persisted rows."""

    def has_sales(self: TesouroRepository) -> bool:
        """Return whether persisted sales exist."""

    def has_resgates(self: TesouroRepository) -> bool:
        """Return whether any persisted redemption exists."""

    def has_inventory_ckan(self: TesouroRepository) -> bool:
        """Return whether persisted CKAN inventory exists."""

    def has_inventory_btd(self: TesouroRepository) -> bool:
        """Return whether persisted BTD inventory exists."""


__all__ = [
    "SOURCE_KEYS",
    "SourceMetadata",
    "TesouroRepository",
]
