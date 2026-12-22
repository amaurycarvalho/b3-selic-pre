"""Importação e reprocessamento do cache bruto do Tesouro Direto."""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from b3_selic_pre.application.tesouro import (
    RESGATE_KEYS,
    TesouroDataError,
    parse_estoque,
    parse_resgates,
    parse_vendas,
)
from b3_selic_pre.application.tesouro.ports import (
    SOURCE_KEYS,
    SourceMetadata,
)
from b3_selic_pre.domain.models import EstoqueMensalTitulo
from b3_selic_pre.infrastructure.persistence.decimal_codec import (
    DecimalCodecError,
    quantize_explicit,
)
from b3_selic_pre.infrastructure.tesouro_btd_cache import TesouroBtdCache
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache
from b3_selic_pre.infrastructure.tesouro_retention import (
    record_tesouro_verification,
)

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_BTD_VALUE_SCALE = 2
_KIND_SOURCES: dict[str, tuple[str, ...]] = {
    "estoque": ("estoque", "estoque-btd"),
    "apetite": ("vendas", "recompra"),
    "visao-geral": ("estoque", "estoque-btd", "vendas"),
}
logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _text(metadata: dict[str, object], key: str) -> str | None:
    value = metadata.get(key)
    return value if isinstance(value, str) and value else None


def _integer(metadata: dict[str, object], key: str) -> int | None:
    value = metadata.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _date_range(values: Iterable[str]) -> tuple[str | None, str | None]:
    items = list(values)
    if not items:
        return None, None
    return min(items), max(items)


def _normalize_btd_value(value: object) -> Decimal:
    if isinstance(value, float) or not isinstance(value, Decimal):
        raise TesouroDataError(
            "Valor do BTD deve ser Decimal sem float."
        )
    if not value.is_finite():
        raise TesouroDataError("Valor não finito no cache BTD.")
    try:
        return quantize_explicit(
            value, _BTD_VALUE_SCALE, rounding=ROUND_HALF_UP
        )
    except DecimalCodecError as exc:
        raise TesouroDataError(str(exc)) from exc


def _normalize_btd_record(
    record: EstoqueMensalTitulo,
) -> EstoqueMensalTitulo:
    if not record.tipo_titulo or not record.tipo_titulo.strip():
        raise TesouroDataError("Registro BTD com título vazio.")
    if _MONTH.match(str(record.mes)) is None:
        raise TesouroDataError(
            f"Mês inválido no cache BTD: '{record.mes}'."
        )
    return EstoqueMensalTitulo(
        record.tipo_titulo,
        record.mes,
        _normalize_btd_value(record.valor_estoque),
    )


def _normalize_btd_records(
    records: Sequence[EstoqueMensalTitulo],
) -> list[EstoqueMensalTitulo]:
    if not records:
        raise TesouroDataError("Cache BTD sem registros para importar.")
    return [_normalize_btd_record(record) for record in records]


def _records_range(
    source_key: str, records: Sequence[object]
) -> tuple[str | None, str | None]:
    if source_key == "vendas":
        return _date_range(
            item.data_liquidacao for item in records  # type: ignore[attr-defined]
        )
    if source_key in RESGATE_KEYS:
        return _date_range(
            item.data_resgate for item in records  # type: ignore[attr-defined]
        )
    return _date_range(
        item.mes for item in records  # type: ignore[attr-defined]
    )


class TesouroImporter:
    """Import raw Tesouro cache files into a ``TesouroRepository``."""

    def __init__(
        self: TesouroImporter,
        repository: object,
        cache_dir: str | None = None,
    ) -> None:
        """Store the repository and optional cache directory override."""
        self._repository = repository
        self._cache_dir = cache_dir

    def _resource_cache(self: TesouroImporter, key: str) -> TesouroCache:
        return TesouroCache(self._cache_dir, resource=key)

    def _btd_cache(self: TesouroImporter) -> TesouroBtdCache:
        return TesouroBtdCache(self._cache_dir)

    def _record_verification(
        self: TesouroImporter, key: str, digest: str
    ) -> None:
        record_tesouro_verification(
            self._repository, self._cache_dir, key, digest
        )

    def _unchanged(self: TesouroImporter, key: str, digest: str) -> bool:
        metadata = self._repository.metadata(key)  # type: ignore[attr-defined]
        if metadata is None or metadata.import_sha256 != digest:
            return False
        return bool(self._repository.has_source(key))  # type: ignore[attr-defined]

    def _build_metadata(
        self: TesouroImporter,
        source_key: str,
        raw_bytes: bytes,
        raw_metadata: dict[str, object],
        records: Sequence[object],
        first_date: str | None,
        last_date: str | None,
    ) -> SourceMetadata:
        content_hash = _text(raw_metadata, "sha256")
        size = _integer(raw_metadata, "size_bytes")
        return SourceMetadata(
            source_key=source_key,
            dataset_name=_text(raw_metadata, "dataset_name"),
            dataset_id=_text(raw_metadata, "dataset_id"),
            resource_id=_text(raw_metadata, "resource_id"),
            resource_url=_text(raw_metadata, "resource_url"),
            etag=_text(raw_metadata, "etag"),
            last_modified=_text(raw_metadata, "last_modified"),
            downloaded_at=_text(raw_metadata, "downloaded_at"),
            checked_at=_text(raw_metadata, "checked_at"),
            imported_at=_now(),
            size_bytes=size if size is not None else len(raw_bytes),
            row_count=len(records),
            first_data_date=first_date
            or _text(raw_metadata, "first_data_date"),
            last_data_date=last_date
            or _text(raw_metadata, "last_data_date"),
            content_sha256=content_hash,
            import_sha256=_sha256(raw_bytes),
            reference_month=_text(raw_metadata, "reference_month"),
            published_at=_text(raw_metadata, "published_at"),
            page_url=_text(raw_metadata, "page_url"),
            attachment_url=_text(raw_metadata, "attachment_url"),
            schema_version=_integer(raw_metadata, "schema_version"),
        )

    def _dispatch(
        self: TesouroImporter,
        source_key: str,
        records: Sequence[object],
        metadata: SourceMetadata,
    ) -> bool:
        repository: Any = self._repository
        if source_key == "vendas":
            return bool(repository.replace_sales(records, metadata))
        if source_key == "recompra":
            return bool(
                repository.replace_redemptions(records, metadata)
            )
        if source_key == "cupom":
            return bool(repository.replace_coupons(records, metadata))
        if source_key == "vencimento":
            return bool(
                repository.replace_maturities(records, metadata)
            )
        if source_key == "estoque":
            return bool(
                repository.replace_inventory_ckan(records, metadata)
            )
        return bool(
            repository.replace_inventory_btd(records, metadata)
        )

    def replace_parsed(
        self: TesouroImporter,
        source_key: str,
        records: Sequence[object],
        raw_bytes: bytes,
        raw_metadata: dict[str, object],
    ) -> bool:
        """Validate and atomically import already parsed records."""
        if source_key not in SOURCE_KEYS:
            raise TesouroDataError(
                f"Origem do Tesouro inválida: {source_key!r}."
            )
        digest = _sha256(raw_bytes)
        if self._unchanged(source_key, digest):
            self._record_verification(source_key, digest)
            return False
        if source_key == "estoque-btd":
            records = _normalize_btd_records(  # type: ignore[arg-type]
                records
            )
        first, last = _records_range(source_key, records)
        metadata = self._build_metadata(
            source_key,
            raw_bytes,
            raw_metadata,
            records,
            first,
            last,
        )
        changed = self._dispatch(source_key, records, metadata)
        if changed:
            self._record_verification(source_key, digest)
        return changed

    def import_resource(self: TesouroImporter, key: str) -> bool:
        """Import one CSV source from raw cache, without network."""
        cached = self._resource_cache(key).read(read_only=True)
        if cached is None:
            return False
        raw_bytes, raw_metadata = cached
        digest = _sha256(raw_bytes)
        if self._unchanged(key, digest):
            self._record_verification(key, digest)
            return False
        records = self._parse_resource(key, raw_bytes)
        return self.replace_parsed(
            key, records, raw_bytes, raw_metadata
        )

    def _parse_resource(
        self: TesouroImporter, key: str, raw_bytes: bytes
    ) -> list[object]:
        if key == "vendas":
            return list(parse_vendas(raw_bytes))
        if key in RESGATE_KEYS:
            return list(parse_resgates(raw_bytes, key))
        return list(parse_estoque(raw_bytes))

    def import_btd(self: TesouroImporter) -> bool:
        """Import the normalized BTD cache JSON into the repository."""
        cached = self._btd_cache().read_raw()
        if cached is None:
            return False
        raw_bytes, entry = cached
        digest = _sha256(raw_bytes)
        if self._unchanged("estoque-btd", digest):
            self._record_verification("estoque-btd", digest)
            return False
        return self.replace_parsed(
            "estoque-btd",
            entry.records,
            raw_bytes,
            entry.metadata,
        )

    def import_all(self: TesouroImporter) -> dict[str, bool]:
        """Import every available raw source and return change flags."""
        result: dict[str, bool] = {}
        for key in SOURCE_KEYS:
            if key == "estoque-btd":
                result[key] = self.import_btd()
            else:
                result[key] = self.import_resource(key)
        return result

    def ensure_source(self: TesouroImporter, key: str) -> bool:
        """Ensure a source is up to date from its raw cache."""
        if key == "estoque-btd":
            return self.import_btd()
        return self.import_resource(key)


class TesouroRepositoryPrecompute:
    """Import sources changed by a refresh into the repository."""

    def __init__(
        self: TesouroRepositoryPrecompute, importer: TesouroImporter
    ) -> None:
        """Store the importer used by the precompute step."""
        self._importer = importer

    def __call__(
        self: TesouroRepositoryPrecompute,
        kind: str,
        data: object | None = None,
    ) -> None:
        """Run the import for a sub-tab, isolating failures."""
        if data is None:
            return
        if kind not in _KIND_SOURCES:
            return
        try:
            self.run(kind)
        except Exception as exc:
            logger.warning(
                "Falha no pré-cálculo do Tesouro: %s", exc
            )

    def run(self: TesouroRepositoryPrecompute, kind: str) -> None:
        """Import only the sources used by the refreshed sub-tab."""
        for key in _KIND_SOURCES[kind]:
            self._importer.ensure_source(key)


__all__ = ["TesouroImporter", "TesouroRepositoryPrecompute"]
