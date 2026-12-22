"""Leituras repository-first das séries de câmbio e ouro."""

from __future__ import annotations

import logging
from datetime import date

from b3_selic_pre.application.market.forecast import FocusExpectation
from b3_selic_pre.application.market.repository_reads import (
    focus_records_to_expectations,
    observation_to_quote,
    observations_to_quotes,
)
from b3_selic_pre.application.market.series import stale_gold
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.presentation.market_sources import (
    B3_SOURCE,
    DOL_SOURCE,
    FOCUS_DOCUMENT,
    FOCUS_SOURCE,
    GOLD_SOURCE,
    SGS_SOURCE,
    STALE_GAP_DAYS,
    YAHOO_SOURCE,
    _parse_focus,
    derive_gold_series,
)

logger = logging.getLogger(__name__)


class MarketRepositoryMixin:
    """Repository-first reads preserving legacy cache fallback."""

    def _repository(self: MarketRepositoryMixin) -> object | None:
        services = self.services
        repository = getattr(services, "repository", None)
        if repository is None or not hasattr(
            repository, "read_observations"
        ):
            return None
        bridge = getattr(services, "bridge", None)
        if bridge is not None and hasattr(bridge, "ensure_ready"):
            try:
                bridge.ensure_ready(repository)
            except Exception as exc:
                logger.warning(
                    "Falha ao reconstruir repositório de mercado: %s", exc
                )
                return None
        return repository

    @staticmethod
    def _repo_latest_date(
        repository: object, series_id: str
    ) -> str | None:
        try:
            observation = repository.latest_observation(series_id)  # type: ignore[attr-defined]
        except Exception:
            return None
        if observation is None:
            return None
        return str(observation.reference_date)

    def _reference(self: MarketRepositoryMixin) -> str:
        repository = self._repository()
        if repository is not None:
            dates = [
                self._repo_latest_date(repository, series)
                for series in ("usd_brl", "xau_usd")
            ]
            valid = [value for value in dates if value]
            if valid:
                return max(valid)
        raw = self._raw()  # type: ignore[attr-defined]
        candidates = [
            raw.last_date(source)
            for source in (SGS_SOURCE, B3_SOURCE, GOLD_SOURCE)
        ]
        dates = [value for value in candidates if value]
        return max(dates) if dates else self._today()  # type: ignore[attr-defined]

    def _focus(self: MarketRepositoryMixin) -> list[FocusExpectation]:
        repository = self._repository()
        if repository is not None and hasattr(
            repository, "latest_focus_expectations"
        ):
            try:
                records = repository.latest_focus_expectations(
                    "Câmbio"
                )  # type: ignore[attr-defined]
            except Exception as exc:
                logger.warning(
                    "Falha ao ler expectativas Focus do repositório: %s",
                    exc,
                )
                records = []
            if records:
                return focus_records_to_expectations(records)
        payload = self._raw().read_document(  # type: ignore[attr-defined]
            FOCUS_SOURCE, FOCUS_DOCUMENT
        )
        return _parse_focus(payload) if payload is not None else []

    def _dol(self: MarketRepositoryMixin) -> MarketQuote | None:
        repository = self._repository()
        if repository is not None and hasattr(
            repository, "latest_observation"
        ):
            try:
                observation = repository.latest_observation(  # type: ignore[attr-defined]
                    "dol_front", source_key="dol_front"
                )
            except Exception as exc:
                logger.warning(
                    "Falha ao ler DOL do repositório: %s", exc
                )
                observation = None
            if observation is not None:
                return observation_to_quote(observation)
        raw = self._raw()  # type: ignore[attr-defined]
        last = raw.last_date(DOL_SOURCE)
        return raw.read_quote(DOL_SOURCE, last) if last else None

    def _repo_series(
        self: MarketRepositoryMixin,
        repository: object,
        series_id: str,
        inicio: str | None = None,
        fim: str | None = None,
        source_key: str | None = None,
    ) -> list[MarketQuote] | None:
        try:
            rows = repository.read_observations(  # type: ignore[attr-defined]
                series_id,
                source_key=source_key,
                inicio=inicio,
                fim=fim,
            )
        except Exception as exc:
            logger.warning(
                "Falha ao ler série %s do repositório: %s",
                series_id,
                exc,
            )
            return None
        return observations_to_quotes(rows)

    def _usd_quotes(
        self: MarketRepositoryMixin, inicio: str, fim: str
    ) -> list[MarketQuote]:
        repository = self._repository()
        if repository is not None:
            quotes = self._repo_series(
                repository, "usd_brl", inicio, fim, "bcb_sgs_1"
            )
            if quotes:
                return quotes
            if quotes is not None:
                quotes = self._repo_series(
                    repository, "usd_brl", inicio, fim, "b3_bdi"
                )
                if quotes:
                    return quotes
                if quotes is not None:
                    return []
        raw = self._raw()  # type: ignore[attr-defined]
        quotes = raw.read_series(SGS_SOURCE, inicio, fim)
        if not quotes:
            quotes = raw.read_series(B3_SOURCE, inicio, fim)
        return quotes

    def _apply_gold_stale(
        self: MarketRepositoryMixin,
        quotes: list[MarketQuote],
        reference: str,
    ) -> list[MarketQuote]:
        if quotes and quotes[-1].data < reference:
            gap = (
                date.fromisoformat(reference)
                - date.fromisoformat(quotes[-1].data)
            ).days
            if gap > STALE_GAP_DAYS:
                quotes[-1] = stale_gold(
                    quotes[-1], self._now()  # type: ignore[attr-defined]
                )
        return quotes

    def _gold_from_repository(
        self: MarketRepositoryMixin,
        repository: object,
        inicio: str,
        fim: str,
        reference: str,
    ) -> list[MarketQuote]:
        xau = self._repo_series(
            repository, "xau_usd", inicio, fim, "yahoo_gc_f"
        )
        if not xau:
            return []
        usd = self._usd_quotes(inicio, reference)
        if not usd:
            return []
        return derive_gold_series(usd, xau)

    def _gold_quotes(
        self: MarketRepositoryMixin,
        inicio: str,
        fim: str,
        reference: str,
    ) -> list[MarketQuote]:
        repository = self._repository()
        if repository is not None:
            quotes = self._gold_from_repository(
                repository, inicio, fim, reference
            )
            if quotes:
                return self._apply_gold_stale(quotes, reference)
        raw = self._raw()  # type: ignore[attr-defined]
        quotes = raw.read_series(GOLD_SOURCE, inicio, fim)
        if not quotes:
            quotes = derive_gold_series(
                self._usd_quotes(inicio, reference),
                raw.read_series(YAHOO_SOURCE, inicio, fim),
            )
        return self._apply_gold_stale(quotes, reference)


__all__ = ["MarketRepositoryMixin"]
