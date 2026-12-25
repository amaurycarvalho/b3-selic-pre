"""Política headless cache-first de carga da aba SELIC Pré."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from b3_selic_pre.application.errors import CommunicationError
from b3_selic_pre.application.selic_pre.ports import RateCurveSnapshot
from b3_selic_pre.application.use_cases import (
    OldQueryDateError,
    default_reference_date,
    validate_date_not_future,
    validate_download_window,
)
from b3_selic_pre.domain.models import RateRecord


class LoadStatus(str, Enum):
    """Resultado estruturado da política de carga da aba."""

    CACHED = "CACHED"
    FETCHED = "FETCHED"
    OLD_DATE = "OLD_DATE"
    OFFLINE_STALE_CACHE = "OFFLINE_STALE_CACHE"
    OFFLINE_SUGGESTION = "OFFLINE_SUGGESTION"
    OFFLINE_ONLY = "OFFLINE_ONLY"


@dataclass(frozen=True)
class SelicPreLoadResult:
    """Dados e metadados produzidos pela política de carga."""

    status: LoadStatus
    reference_date: str
    records: list[RateRecord] = field(default_factory=list)
    source: str = ""
    cache_timestamp: str | None = None
    suggestion: str | None = None
    error: str | None = None
    offline_fallback: bool = False


class SelicPreLoadService:
    """Executa a política cache-first com um gateway de taxas injetado."""

    def __init__(
        self: SelicPreLoadService,
        gateway: object,
        *,
        today: str | Callable[[], str] | None = None,
    ) -> None:
        """Store the rate gateway and the clock used to classify today."""
        self.gateway = gateway
        self._today = today

    def _today_iso(self: SelicPreLoadService) -> str:
        if isinstance(self._today, str):
            return self._today
        provider = self._today or default_reference_date
        return provider()

    def _snapshot(
        self: SelicPreLoadService, date_str: str, *, allow_expired: bool
    ) -> RateCurveSnapshot | None:
        reader = getattr(self.gateway, "local_curve_snapshot", None)
        if not callable(reader):
            return None
        snapshot = reader(date_str, allow_expired=allow_expired)
        if snapshot is None or not snapshot.records:
            return None
        return snapshot

    def _suggestion(
        self: SelicPreLoadService, reference_date: str
    ) -> str | None:
        previous = getattr(self.gateway, "previous_cached_date", None)
        if callable(previous):
            return previous(reference_date)
        dates_loader = getattr(self.gateway, "cached_rate_dates", None)
        if not callable(dates_loader):
            return None
        dates = [
            date_str
            for date_str in dates_loader()
            if date_str < reference_date
        ]
        return max(dates) if dates else None

    def _cached_result(
        self: SelicPreLoadService,
        reference_date: str,
        snapshot: RateCurveSnapshot,
    ) -> SelicPreLoadResult:
        return SelicPreLoadResult(
            status=LoadStatus.CACHED,
            reference_date=reference_date,
            records=list(snapshot.records),
            source=f"Cache ({reference_date})",
            cache_timestamp=snapshot.fetched_at or None,
        )

    def _old_date_result(
        self: SelicPreLoadService, reference_date: str
    ) -> SelicPreLoadResult:
        return SelicPreLoadResult(
            status=LoadStatus.OLD_DATE,
            reference_date=reference_date,
            suggestion=self._suggestion(reference_date),
        )

    def _offline_result(
        self: SelicPreLoadService,
        reference_date: str,
        *,
        is_today: bool,
        error: str,
    ) -> SelicPreLoadResult:
        if is_today:
            stale = self._snapshot(reference_date, allow_expired=True)
            if stale is not None:
                return SelicPreLoadResult(
                    status=LoadStatus.OFFLINE_STALE_CACHE,
                    reference_date=reference_date,
                    records=list(stale.records),
                    source=f"Cache ({reference_date})",
                    cache_timestamp=stale.fetched_at or None,
                    error=error,
                    offline_fallback=True,
                )
        suggestion = self._suggestion(reference_date)
        if suggestion is not None:
            return SelicPreLoadResult(
                status=LoadStatus.OFFLINE_SUGGESTION,
                reference_date=reference_date,
                suggestion=suggestion,
                error=error,
                offline_fallback=True,
            )
        return SelicPreLoadResult(
            status=LoadStatus.OFFLINE_ONLY,
            reference_date=reference_date,
            error=error,
            offline_fallback=True,
        )

    def _fetch_result(
        self: SelicPreLoadService,
        reference_date: str,
        *,
        is_today: bool,
        source_callback: Callable[[str], None] | None,
        fetch_kwargs: dict[str, object],
    ) -> SelicPreLoadResult:
        captured: dict[str, str] = {}

        def on_source(source: str) -> None:
            captured["source"] = source
            if source_callback is not None:
                source_callback(source)

        kwargs = dict(fetch_kwargs)
        kwargs.pop("force", None)
        kwargs["source_callback"] = on_source
        try:
            records = self.gateway.fetch_rates_for_date(  # type: ignore[attr-defined]
                reference_date, force=False, **kwargs
            )
        except CommunicationError as exc:
            return self._offline_result(
                reference_date,
                is_today=is_today,
                error=str(exc) or type(exc).__name__,
            )
        return SelicPreLoadResult(
            status=LoadStatus.FETCHED,
            reference_date=reference_date,
            records=list(records),
            source=captured.get("source", ""),
        )

    def _within_download_window(
        self: SelicPreLoadService, reference_date: str, today: str
    ) -> bool:
        try:
            validate_download_window(reference_date, today=today)
        except OldQueryDateError:
            return False
        return True

    def load(
        self: SelicPreLoadService,
        reference_date: str,
        *,
        source_callback: Callable[[str], None] | None = None,
        **fetch_kwargs: object,
    ) -> SelicPreLoadResult:
        """Resolve one date using cache-first rules and offline fallbacks."""
        today = self._today_iso()
        normalized = validate_date_not_future(reference_date, today=today)
        is_today = normalized == today
        snapshot = self._snapshot(
            normalized, allow_expired=not is_today
        )
        if snapshot is not None:
            return self._cached_result(normalized, snapshot)
        if not is_today and not self._within_download_window(
            normalized, today
        ):
            return self._old_date_result(normalized)
        return self._fetch_result(
            normalized,
            is_today=is_today,
            source_callback=source_callback,
            fetch_kwargs=fetch_kwargs,
        )


__all__ = [
    "LoadStatus",
    "SelicPreLoadResult",
    "SelicPreLoadService",
]
