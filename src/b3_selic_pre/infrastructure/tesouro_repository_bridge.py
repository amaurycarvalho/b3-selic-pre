"""Ponte entre o cliente CKAN e o repositório SQLite do Tesouro."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from b3_selic_pre.application.tesouro import (
    RESGATE_KEYS,
    TesouroDataError,
    combine_metadata,
    parse_estoque,
    parse_resgates,
    parse_vendas,
)
from b3_selic_pre.domain.models import (
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.tesouro_cache_presence import (
    TesouroCachePresenceMixin,
)
from b3_selic_pre.infrastructure.tesouro_cached_helpers import fallback


class TesouroRepositoryBridge(TesouroCachePresenceMixin):
    """Repository-backed cache reads used by ``TesouroDiretoClient``."""

    _repository: object | None
    _importer: object | None

    def _repo_metadata(self: TesouroRepositoryBridge, key: str) -> dict[str, object]:
        repo: Any = self._repository
        stored = repo.metadata(key)
        return stored.as_dict() if stored is not None else {}

    def _repo_records(self: TesouroRepositoryBridge, key: str) -> list[object]:
        repo: Any = self._repository
        if key == "vendas":
            return list(repo.read_sales())
        if key == "estoque":
            return list(repo.read_inventory_ckan())
        return list(repo.read_resgates(tipo_resgate=key))

    def _repo_matches(
        self: TesouroRepositoryBridge, key: str, raw_bytes: bytes
    ) -> bool:
        if self._repository is None or not self._repo_has(key):
            return False
        metadata_getter = getattr(self._repository, "metadata", None)
        if not callable(metadata_getter):
            return False
        stored = metadata_getter(key)
        digest = (
            getattr(stored, "import_sha256", None)
            if stored is not None
            else None
        )
        if not isinstance(digest, str):
            return False
        return digest == hashlib.sha256(raw_bytes).hexdigest()

    def _repo_has(self: TesouroRepositoryBridge, key: str) -> bool:
        repo: Any = self._repository
        if repo is None:
            return False
        if key == "vendas":
            return bool(repo.has_sales())
        if key == "estoque":
            return bool(repo.has_inventory_ckan())
        return bool(repo.has_source(key))

    def _sync(
        self: TesouroRepositoryBridge,
        key: str,
        records: list[object],
        raw_bytes: bytes,
        metadata: dict[str, object],
    ) -> None:
        if self._importer is None:
            return
        self._importer.replace_parsed(
            key, records, raw_bytes, metadata
        )

    def _resolved(
        self: TesouroRepositoryBridge,
        key: str,
        records: list[object],
        raw_bytes: bytes,
        metadata: dict[str, object],
    ) -> list[object]:
        self._sync(key, records, raw_bytes, metadata)
        if self._repository is not None and self._repo_has(key):
            return self._repo_records(key)
        return records

    def has_cached_vendas(self: TesouroRepositoryBridge) -> bool:
        """Return whether sales exist in the repository or raw cache."""
        return self._repo_has("vendas") or super().has_cached_vendas()

    def has_cached_estoque(self: TesouroRepositoryBridge) -> bool:
        """Return whether stock exists in the repository or raw cache."""
        return (
            self._repo_has("estoque") or super().has_cached_estoque()
        )

    def has_cached_resgates(self: TesouroRepositoryBridge) -> bool:
        """Return whether redemptions exist in repository or raw cache."""
        repo: Any = self._repository
        return bool(
            repo is not None and repo.has_resgates()
        ) or super().has_cached_resgates()

    def read_cached_vendas(
        self: TesouroRepositoryBridge,
    ) -> tuple[list[VendaTesouroDireto], dict[str, object], str] | None:
        """Read sales from disk/repository without any network access."""
        cached = self._cache.read()
        if self._repository is None:
            if cached is None:
                return None
            return parse_vendas(cached[0]), cached[1], "cache"
        if cached is not None:
            if self._repo_matches("vendas", cached[0]):
                return (
                    self._repo_records("vendas"),
                    cached[1],
                    "cache",
                )
            sales = parse_vendas(cached[0])
            records = self._resolved(
                "vendas", list(sales), cached[0], cached[1]
            )
            return records, cached[1], "cache"
        if self._repo_has("vendas"):
            return (
                self._repo_records("vendas"),
                self._repo_metadata("vendas"),
                "cache",
            )
        return None

    def read_cached_estoque(
        self: TesouroRepositoryBridge,
    ) -> tuple[list[EstoqueTesouroDireto], dict[str, object], str] | None:
        """Read the stock resource from disk/repository without network."""
        cached = self._resource_cache("estoque").read()
        return self._read_cached_resource(
            "estoque", cached, parse_estoque
        )

    def _read_cached_resource(
        self: TesouroRepositoryBridge,
        key: str,
        cached: tuple[bytes, dict[str, object]] | None,
        parser: Callable[[bytes], list[object]],
    ) -> tuple[list[object], dict[str, object], str] | None:
        if self._repository is None:
            if cached is None:
                return None
            return parser(cached[0]), cached[1], "cache"
        if cached is not None:
            if self._repo_matches(key, cached[0]):
                return (
                    self._repo_records(key),
                    cached[1],
                    "cache",
                )
            parsed = parser(cached[0])
            records = self._resolved(
                key, parsed, cached[0], cached[1]
            )
            return records, cached[1], "cache"
        if self._repo_has(key):
            return (
                self._repo_records(key),
                self._repo_metadata(key),
                "cache",
            )
        return None

    def read_cached_resgates(
        self: TesouroRepositoryBridge,
    ) -> tuple[list[ResgateTesouroDireto], dict[str, object], str] | None:
        """Read every redemption resource without network access."""
        records: list[ResgateTesouroDireto] = []
        metadata: dict[str, dict[str, object]] = {}
        for key in RESGATE_KEYS:
            cached = self._resource_cache(key).read()
            if cached is None:
                self._read_resgate_repo_only(key, records, metadata)
                continue
            if self._repo_matches(key, cached[0]):
                records.extend(self._repo_records(key))  # type: ignore[arg-type]
                metadata[key] = cached[1]
                continue
            try:
                parsed = parse_resgates(cached[0], key)
            except TesouroDataError:
                continue
            resolved = self._resolved(
                key, list(parsed), cached[0], cached[1]
            )
            records.extend(resolved)  # type: ignore[arg-type]
            metadata[key] = cached[1]
        if not metadata:
            return None
        return records, combine_metadata(metadata), "cache"

    def _read_resgate_repo_only(
        self: TesouroRepositoryBridge,
        key: str,
        records: list[ResgateTesouroDireto],
        metadata: dict[str, dict[str, object]],
    ) -> None:
        if self._repository is None or not self._repo_has(key):
            return
        records.extend(self._repo_records(key))  # type: ignore[arg-type]
        metadata[key] = self._repo_metadata(key)

    def _redemption_fallback(
        self: TesouroRepositoryBridge,
        cache: object,
        key: str,
        exc: Exception,
    ) -> tuple[list[ResgateTesouroDireto], dict[str, object]] | None:
        if self._repository is not None:
            try:
                if self._importer is not None:
                    self._importer.import_resource(key)
            except TesouroDataError:
                pass
            if self._repo_has(key):
                return (
                    self._repo_records(key),  # type: ignore[return-value]
                    self._repo_metadata(key),
                )
        return fallback(cache, key, exc)  # type: ignore[return-value]


__all__ = ["TesouroRepositoryBridge"]
