"""Conversões puras entre DTOs persistidos e modelos do domínio."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from b3_selic_pre.application.market.catalog import (
    SERIES_DOL_FRONT,
    SERIES_GOLD_BRL_G,
    SERIES_RESERVES_USD,
    SERIES_USD_BRL,
    SERIES_XAU_USD,
    source_label,
)
from b3_selic_pre.application.market.forecast import FocusExpectation
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketObservation,
)
from b3_selic_pre.domain.m2 import ATIVO_M2, UNIDADE_M2
from b3_selic_pre.domain.market import (
    ATIVO_OURO,
    ATIVO_USD,
    UNIDADE_OURO,
    UNIDADE_USD,
    MarketQuote,
)
from b3_selic_pre.domain.reserves import (
    ATIVO_RESERVAS,
    UNIDADE_RESERVAS,
)

XAU_ATIVO = "xau_usd"
XAU_UNIDADE = "USD/oz"


_SERIES_QUOTE_META: dict[str, tuple[str, str]] = {
    SERIES_USD_BRL: (ATIVO_USD, UNIDADE_USD),
    SERIES_DOL_FRONT: (ATIVO_USD, UNIDADE_USD),
    SERIES_XAU_USD: (XAU_ATIVO, XAU_UNIDADE),
    SERIES_GOLD_BRL_G: (ATIVO_OURO, UNIDADE_OURO),
    SERIES_RESERVES_USD: (ATIVO_RESERVAS, UNIDADE_RESERVAS),
}


def observation_to_quote(observation: MarketObservation) -> MarketQuote:
    """Convert one persisted observation to the legacy quote model."""
    ativo, default_unit = _SERIES_QUOTE_META.get(
        observation.series_id, (ATIVO_M2, UNIDADE_M2)
    )
    return MarketQuote(
        data=observation.reference_date,
        ativo=ativo,
        valor=float(observation.value),
        unidade=observation.unit or default_unit,
        origem=source_label(observation.source_key),
        metodo=observation.method,
        extraido_em=observation.fetched_at,
    )

def observations_to_quotes(
    observations: Iterable[MarketObservation],
) -> list[MarketQuote]:
    """Convert observations preserving chronological order."""
    quotes = [observation_to_quote(item) for item in observations]
    return sorted(quotes, key=lambda item: item.data)


def focus_records_to_expectations(
    records: Sequence[FocusExpectationRecord],
) -> list[FocusExpectation]:
    """Rebuild current annual expectations from latest Focus records."""
    by_year: dict[int, dict[str, FocusExpectationRecord]] = {}
    for record in records:
        by_year.setdefault(record.reference_year, {})[
            record.statistic
        ] = record
    expectations: list[FocusExpectation] = []
    for year in sorted(by_year):
        stats = by_year[year]
        median = stats.get("mediana")
        if median is None:
            continue
        minimum = stats.get("minimo")
        maximum = stats.get("maximo")
        expectations.append(
            FocusExpectation(
                ano=year,
                mediana=float(median.value),
                minimo=(
                    float(minimum.value) if minimum is not None else None
                ),
                maximo=(
                    float(maximum.value) if maximum is not None else None
                ),
                publication_date=median.publication_date,
                indicator=median.indicator,
            )
        )
    return expectations


__all__ = [
    "XAU_ATIVO",
    "XAU_UNIDADE",
    "focus_records_to_expectations",
    "observation_to_quote",
    "observations_to_quotes",
]
