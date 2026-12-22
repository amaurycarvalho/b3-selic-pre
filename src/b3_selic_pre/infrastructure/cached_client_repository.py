"""Leitura e escrita repository-first usadas pelo cliente de taxas."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from b3_selic_pre.application.errors import (
    PersistenceError,
    PersistenceValidationError,
)
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.rate_validation import validate_curve
from b3_selic_pre.infrastructure.rates_cache import curve_expired

logger = logging.getLogger(__name__)


class RepositoryRateMixin:
    """Repository-first read/write helpers mixed into ``CachedB3Client``."""

    _cache: Any
    _repository: object | None
    _bridge: Any
    _ttl_minutes: int

    def _now(self: RepositoryRateMixin) -> datetime:
        raise NotImplementedError

    def _log_read_error(
        self: RepositoryRateMixin, action: str, exc: PersistenceError
    ) -> None:
        logger.warning("Falha de persistência ao %s: %s", action, exc)

    def _ensure_rate_bridge(self: RepositoryRateMixin) -> None:
        if self._bridge is None or self._repository is None:
            return
        try:
            self._bridge.ensure_ready(self._repository)
        except PersistenceError as exc:
            self._log_read_error("reconstruir o histórico de taxas", exc)

    def _repository_curve(
        self: RepositoryRateMixin,
        date_str: str,
        requested_ttl: int | None,
    ) -> list[RateRecord] | None:
        if self._repository is None:
            return None
        self._ensure_rate_bridge()
        try:
            snapshot = self._repository.read_curve(  # type: ignore[attr-defined]
                date_str
            )
        except PersistenceError as exc:
            self._log_read_error("ler a curva de taxas", exc)
            return None
        if snapshot is None or not snapshot.records:
            return None
        now = self._now()
        today = now.date().isoformat()
        if curve_expired(
            date_str,
            snapshot.fetched_at,
            snapshot.ttl_minutes,
            requested_ttl,
            today=today,
            now=now,
        ):
            return None
        return snapshot.records

    def _read_local(
        self: RepositoryRateMixin, date_str: str, ttl_minutes: int | None
    ) -> list[RateRecord] | None:
        records = self._repository_curve(date_str, ttl_minutes)
        if records is not None:
            return records
        return self._cache.get(date_str, ttl_minutes=ttl_minutes)

    def _rate_repository_dates(
        self: RepositoryRateMixin,
    ) -> list[str]:
        if self._repository is None:
            return []
        self._ensure_rate_bridge()
        try:
            return list(
                self._repository.read_dates()  # type: ignore[attr-defined]
            )
        except PersistenceError as exc:
            self._log_read_error("listar as datas de taxas", exc)
            return []

    def _read_rate_repository(
        self: RepositoryRateMixin, date_str: str
    ) -> list[RateRecord] | None:
        return self._repository_curve(date_str, self._ttl_minutes)

    def _prepare_rate_repository(self: RepositoryRateMixin) -> None:
        self._ensure_rate_bridge()

    def _valid_for_store(
        self: RepositoryRateMixin,
        date_str: str,
        records: list[RateRecord],
        source: str,
        ttl_minutes: int | None,
        fetched_at: str,
    ) -> bool:
        try:
            validate_curve(
                date_str,
                records,
                source=source,
                fetched_at=fetched_at,
                ttl_minutes=ttl_minutes,
            )
        except PersistenceValidationError as exc:
            logger.warning(
                "Curva inválida não foi persistida para %s: %s",
                date_str,
                exc,
            )
            return False
        return True

    def _persist_curve(
        self: RepositoryRateMixin,
        date_str: str,
        records: list[RateRecord],
        source: str,
        ttl_minutes: int | None,
        fetched_at: str,
    ) -> bool:
        if self._repository is None:
            return False
        try:
            self._repository.replace_curve(  # type: ignore[attr-defined]
                date_str,
                records,
                source=source,
                fetched_at=fetched_at,
                ttl_minutes=ttl_minutes,
            )
        except PersistenceError as exc:
            logger.warning(
                "Falha de persistência ao gravar a curva de %s: %s",
                date_str,
                exc,
            )
            return False
        if self._bridge is not None:
            self._bridge.note_write()
        recorder = getattr(self._cache, "record_verified", None)
        if callable(recorder):
            recorder(date_str, self._repository)
        return True

    def _store_curve(
        self: RepositoryRateMixin,
        date_str: str,
        records: list[RateRecord],
        source: str,
        ttl_minutes: int | None,
    ) -> bool:
        if not records:
            return False
        fetched_at = self._now().isoformat()
        if not self._valid_for_store(
            date_str, records, source, ttl_minutes, fetched_at
        ):
            return False
        self._cache.put(
            date_str,
            records,
            ttl_minutes=ttl_minutes,
            complete=True,
            expected_count=len(records),
            source=source,
        )
        self._persist_curve(
            date_str, records, source, ttl_minutes, fetched_at
        )
        return True


__all__ = ["RepositoryRateMixin"]
