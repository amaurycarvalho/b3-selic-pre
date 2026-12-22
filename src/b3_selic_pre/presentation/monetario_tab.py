"""Controlador headless da aba Monetário (agregado M2)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from b3_selic_pre.application.m2.config import M2Config, meses_janela
from b3_selic_pre.application.m2.freshness import snapshot_is_fresh
from b3_selic_pre.application.m2.hashing import points_hash, snapshot_hash
from b3_selic_pre.application.m2.indicators import compute_indicators
from b3_selic_pre.application.m2.payloads import (
    ORIGEM_M2,
    empty_payload,
    m2_payload,
)
from b3_selic_pre.application.m2.series import (
    incremental_start,
    merge_points,
    merge_primary_fallback,
    retained_points,
    shift_months,
)
from b3_selic_pre.application.market.catalog import SERIES_M2
from b3_selic_pre.application.market.repository_reads import (
    observations_to_quotes,
)
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.presentation.logging_utils import log_exception_once

M2_PRIMARY_SOURCE = "bcb_sgs_27810"
M2_FALLBACK_SOURCE = "bcb_sgs_27842"
M2_SERIES = SERIES_M2

logger = logging.getLogger(__name__)


class M2TabController:
    """Loads cached M2 snapshots and refreshes the monthly precomputation."""

    def __init__(
        self: M2TabController,
        services: object,
        config: M2Config | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        """Store the injected services and optional clock."""
        self.services = services
        self.config = (
            config or getattr(services, "config", None) or M2Config()
        )
        self._now = now or (lambda: datetime.now(UTC))

    def _today(self: M2TabController) -> str:
        return self._now().date().isoformat()

    def _raw(self: M2TabController) -> object:
        return self.services.raw  # type: ignore[attr-defined]

    def _precompute(self: M2TabController) -> object:
        return self.services.precompute  # type: ignore[attr-defined]

    def _repository_points(
        self: M2TabController, source: str
    ) -> list[MarketQuote] | None:
        repository = getattr(self.services, "repository", None)
        if repository is None or not hasattr(
            repository, "read_observations"
        ):
            return None
        bridge = getattr(self.services, "bridge", None)
        if bridge is not None and hasattr(bridge, "ensure_ready"):
            try:
                bridge.ensure_ready(repository)
            except Exception as exc:
                logger.warning(
                    "Falha ao reconstruir M2 no repositório: %s", exc
                )
                return None
        try:
            rows = repository.read_observations(  # type: ignore[attr-defined]
                M2_SERIES, source_key=source
            )
        except Exception as exc:
            logger.warning(
                "Falha ao ler M2 do repositório: %s", exc
            )
            return None
        if not rows:
            return None
        return observations_to_quotes(rows)

    def _snapshot(
        self: M2TabController, source: str
    ) -> list[MarketQuote]:
        repository_points = self._repository_points(source)
        if repository_points is not None:
            return repository_points
        return self._raw().read_snapshot_points(  # type: ignore[attr-defined]
            source, ativo=ATIVO_M2
        )

    def snapshot_points(self: M2TabController) -> list[MarketQuote]:
        """Read and merge both snapshots without touching the network."""
        return merge_primary_fallback(
            self._snapshot(M2_PRIMARY_SOURCE),
            self._snapshot(M2_FALLBACK_SOURCE),
        )

    def _latest(
        self: M2TabController,
        points: list[MarketQuote] | None = None,
    ) -> str | None:
        sample = points if points is not None else self.snapshot_points()
        return sample[-1].data if sample else None

    def _retained(
        self: M2TabController, points: list[MarketQuote]
    ) -> list[MarketQuote]:
        return retained_points(
            points, self._latest(points), self.config.retencao_anos
        )

    def _key(self: M2TabController, points: list[MarketQuote]) -> str:
        retained = self._retained(points)
        return snapshot_hash(
            retained,
            self.config,
            reference=self._latest(retained),
            years=self.config.retencao_anos,
        )

    def _window(
        self: M2TabController, end: str, months: int
    ) -> dict[str, str]:
        try:
            reference = date.fromisoformat(end)
        except (TypeError, ValueError):
            return {"inicio": "", "fim": end}
        return {
            "inicio": shift_months(reference, -months).isoformat(),
            "fim": end,
        }

    def _retained_window(
        self: M2TabController, retained: list[MarketQuote]
    ) -> dict[str, str]:
        if not retained:
            return {"inicio": "", "fim": ""}
        return {
            "inicio": retained[0].data,
            "fim": retained[-1].data,
        }

    def _empty(self: M2TabController) -> dict[str, Any]:
        return empty_payload(
            self._window(self._today(), meses_janela(self.config.janela))
        )

    def _build_payload(
        self: M2TabController,
        points: list[MarketQuote],
        origem: str,
    ) -> dict[str, Any]:
        retained = self._retained(points)
        if not retained:
            return self._empty()
        payload = m2_payload(
            retained,
            compute_indicators(retained),
            self._retained_window(retained),
            origem,
            self._now().isoformat(timespec="seconds"),
            latest_data_date=retained[-1].data,
        )
        payload["hash"] = self._key(retained)
        payload["window_retained"] = self._retained_window(retained)
        payload["source"] = ORIGEM_M2
        payload["unit"] = UNIDADE_M2
        return payload

    def load_precomputed_only(
        self: M2TabController,
    ) -> dict[str, Any] | None:
        """Read only the artifact matching the current snapshot hash."""
        points = self.snapshot_points()
        if not points:
            return None
        return self._precompute().read_artifact(self._key(points))  # type: ignore[attr-defined]

    def load_cache_only(self: M2TabController) -> dict[str, Any]:
        """Load the artifact or compute the payload from cache, offline."""
        artifact = self.load_precomputed_only()
        if artifact is not None:
            return artifact
        points = self.snapshot_points()
        if not points:
            return self._empty()
        return self._build_payload(points, "Cache")

    def _should_fetch(
        self: M2TabController, source: str, force: bool
    ) -> bool:
        if force:
            return True
        payload = self._raw().read_snapshot(source)  # type: ignore[attr-defined]
        latest = self._raw().snapshot_last_date(source)  # type: ignore[attr-defined]
        return not snapshot_is_fresh(
            payload,
            latest,
            self._now(),
            self.config.ttl_mes_corrente_dias,
        )

    def _fetch_start(
        self: M2TabController, source: str, force: bool
    ) -> str:
        today = self._today()
        last = self._raw().snapshot_last_date(source)  # type: ignore[attr-defined]
        if force or last is None:
            months = self.config.retencao_anos * 12
            return shift_months(date.fromisoformat(today), -months).isoformat()
        return incremental_start(last, self.config.sobreposicao_meses)

    def _fetch(
        self: M2TabController,
        source: str,
        adapter: object,
        fonte: str,
        force: bool,
        errors: list[str],
    ) -> None:
        if not self._should_fetch(source, force):
            return
        start = self._fetch_start(source, force)
        try:
            incoming = adapter.fetch_series(start, self._today())  # type: ignore[attr-defined]
        except Exception as exc:
            log_exception_once(
                logger,
                exc,
                f"Falha ao atualizar a fonte de M2 ({fonte})",
            )
            errors.append(f"{fonte}: {exc}")
            return
        merged = merge_points(self._snapshot(source), incoming)
        retained = self._retained(merged)
        if retained:
            self._raw().write_snapshot(  # type: ignore[attr-defined]
                source,
                retained,
                unidade=UNIDADE_M2,
                metodo=METODO_M2,
                source=fonte,
            )

    def _store_artifact(
        self: M2TabController,
        payload: dict[str, Any],
        retained: list[MarketQuote],
        latest: str,
    ) -> None:
        key = str(payload["hash"])
        signatures = {"m2": points_hash(retained)}
        try:
            self._precompute().update_if_changed(  # type: ignore[attr-defined]
                key,
                signatures,
                latest,
                lambda: payload,
            )
        except Exception as exc:
            log_exception_once(
                logger,
                exc,
                "Falha no pré-cálculo do Monetário (M2)",
            )
            return
        try:
            self._precompute().housekeeping(latest)  # type: ignore[attr-defined]
        except Exception as exc:
            log_exception_once(
                logger,
                exc,
                "Falha no housekeeping do Monetário (M2)",
            )
            return

    def _import_repository(
        self: M2TabController, errors: list[str]
    ) -> None:
        bridge = getattr(self.services, "bridge", None)
        if bridge is None or not hasattr(bridge, "import_all"):
            return
        try:
            bridge.import_all(getattr(self.services, "repository", None))
        except Exception as exc:
            log_exception_once(
                logger,
                exc,
                "Falha ao persistir M2 no repositório",
            )
            errors.append(str(exc))

    def refresh(
        self: M2TabController, force: bool = False
    ) -> dict[str, Any]:
        """Fetch the monthly series, persist raw/repository and artifact."""
        errors: list[str] = []
        persistence_errors: list[str] = []
        self._fetch(
            M2_PRIMARY_SOURCE,
            self.services.primary,  # type: ignore[attr-defined]
            FONTE_M2_PRIMARIA,
            force,
            errors,
        )
        self._fetch(
            M2_FALLBACK_SOURCE,
            self.services.fallback,  # type: ignore[attr-defined]
            FONTE_M2_FALLBACK,
            force,
            errors,
        )
        self._import_repository(persistence_errors)
        points = self.snapshot_points()
        retained = self._retained(points)
        if not retained:
            result = self._empty()
            result["erros_fontes"] = errors
            result["erros_persistencia"] = persistence_errors
            if persistence_errors:
                result["erro_persistencia"] = persistence_errors[0]
            return result
        payload = self._build_payload(retained, "Fontes de mercado")
        self._store_artifact(payload, retained, retained[-1].data)
        artifact = self._precompute().read_artifact(  # type: ignore[attr-defined]
            str(payload["hash"])
        )
        result = dict(artifact if artifact is not None else payload)
        result["erros_fontes"] = errors
        result["erros_persistencia"] = persistence_errors
        if persistence_errors:
            result["erro_persistencia"] = persistence_errors[0]
        return result


__all__ = ["M2TabController"]
