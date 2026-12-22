"""Catálogo puro das séries lógicas e fontes persistidas de mercado."""

from __future__ import annotations

from dataclasses import dataclass

SOURCE_BCB_SGS_1 = "bcb_sgs_1"
SOURCE_B3_BDI = "b3_bdi"
SOURCE_DOL_FRONT = "dol_front"
SOURCE_YAHOO_GC_F = "yahoo_gc_f"
SOURCE_BCB_SGS_13621 = "bcb_sgs_13621"
SOURCE_BCB_SGS_27810 = "bcb_sgs_27810"
SOURCE_BCB_SGS_27842 = "bcb_sgs_27842"
SOURCE_BCB_FOCUS = "bcb_focus"
LEGACY_GOLD_SOURCE = "ouro_derivado"

SERIES_USD_BRL = "usd_brl"
SERIES_DOL_FRONT = "dol_front"
SERIES_XAU_USD = "xau_usd"
SERIES_GOLD_BRL_G = "gold_brl_g"
SERIES_RESERVES_USD = "reserves_usd"
SERIES_M2 = "m2"

MARKET_SOURCE_LABELS: dict[str, str] = {
    SOURCE_BCB_SGS_1: "BCB SGS 1",
    SOURCE_B3_BDI: "B3 BDI",
    SOURCE_DOL_FRONT: "B3 DOL",
    SOURCE_YAHOO_GC_F: "Yahoo GC=F",
    SOURCE_BCB_SGS_13621: "BCB SGS 13621",
    SOURCE_BCB_SGS_27810: "BCB SGS 27810",
    SOURCE_BCB_SGS_27842: "BCB SGS 27842",
}


class CatalogError(ValueError):
    """Série ou fonte fora do catálogo de mercado."""


@dataclass(frozen=True)
class MarketSeriesDefinition:
    """Metadados estáveis de uma série lógica de mercado."""

    series_id: str
    name: str
    description: str
    unit: str
    primary_source: str | None
    alternative_source: str | None
    periodicity: str
    interpretation_rules: str
    method: str
    scale: int


MARKET_SERIES_CATALOG: dict[str, MarketSeriesDefinition] = {
    SERIES_USD_BRL: MarketSeriesDefinition(
        series_id=SERIES_USD_BRL,
        name="Dólar comercial",
        description="Câmbio oficial USD/BRL (BCB SGS 1 com alternativa B3).",
        unit="BRL/USD",
        primary_source=SOURCE_BCB_SGS_1,
        alternative_source=SOURCE_B3_BDI,
        periodicity="diaria",
        interpretation_rules=(
            "Usar BCB SGS 1 quando houver pontos na janela; caso contrário, "
            "usar B3 BDI. Não interpolar ausências."
        ),
        method="oficial",
        scale=4,
    ),
    SERIES_DOL_FRONT: MarketSeriesDefinition(
        series_id=SERIES_DOL_FRONT,
        name="Dólar futuro (DOL)",
        description="Futuro de dólar da B3 normalizado para BRL/USD.",
        unit="BRL/USD",
        primary_source=SOURCE_DOL_FRONT,
        alternative_source=None,
        periodicity="diaria",
        interpretation_rules=(
            "Preço do contrato DOL dividido por 1000 (BRL/USD); usado como "
            "referência de prêmio a termo."
        ),
        method="oficial",
        scale=7,
    ),
    SERIES_XAU_USD: MarketSeriesDefinition(
        series_id=SERIES_XAU_USD,
        name="Ouro XAU/USD",
        description="Ouro em dólares por onça troy (Yahoo GC=F).",
        unit="USD/oz",
        primary_source=SOURCE_YAHOO_GC_F,
        alternative_source=None,
        periodicity="diaria",
        interpretation_rules=(
            "Preço de fechamento diário do contrato GC=F; preserva o literal "
            "decimal do JSON."
        ),
        method="oficial",
        scale=12,
    ),
    SERIES_GOLD_BRL_G: MarketSeriesDefinition(
        series_id=SERIES_GOLD_BRL_G,
        name="Ouro em reais por grama",
        description=(
            "Série derivada XAU/USD x USD/BRL / 31.1034768; não recebe "
            "observações próprias."
        ),
        unit="BRL/g",
        primary_source=SOURCE_YAHOO_GC_F,
        alternative_source=SOURCE_BCB_SGS_1,
        periodicity="diaria",
        interpretation_rules=(
            "Derivar na leitura a partir de XAU/USD e USD/BRL persistidos, "
            "preservando método derivado e proveniência; defasagem calculada "
            "na leitura, nunca persistida."
        ),
        method="derivado",
        scale=4,
    ),
    SERIES_RESERVES_USD: MarketSeriesDefinition(
        series_id=SERIES_RESERVES_USD,
        name="Reservas internacionais",
        description="Reservas internacionais em US$ milhões (BCB SGS 13621).",
        unit="USD_milhoes",
        primary_source=SOURCE_BCB_SGS_13621,
        alternative_source=None,
        periodicity="diaria",
        interpretation_rules=(
            "Série oficial em US$ milhões; ausências não viram zero."
        ),
        method="oficial",
        scale=2,
    ),
    SERIES_M2: MarketSeriesDefinition(
        series_id=SERIES_M2,
        name="Agregado monetário M2",
        description="M2 em milhares de reais (BCB SGS 27810 e fallback 27842).",
        unit="BRL_mil",
        primary_source=SOURCE_BCB_SGS_27810,
        alternative_source=SOURCE_BCB_SGS_27842,
        periodicity="mensal",
        interpretation_rules=(
            "27810 prevalece sobre 27842 na mesma data; 27842 preenche datas "
            "sem 27810. Ambas as fontes são preservadas separadamente."
        ),
        method="oficial",
        scale=2,
    ),
}

MARKET_SOURCES: dict[str, str] = {
    SOURCE_BCB_SGS_1: SERIES_USD_BRL,
    SOURCE_B3_BDI: SERIES_USD_BRL,
    SOURCE_DOL_FRONT: SERIES_DOL_FRONT,
    SOURCE_YAHOO_GC_F: SERIES_XAU_USD,
    SOURCE_BCB_SGS_13621: SERIES_RESERVES_USD,
    SOURCE_BCB_SGS_27810: SERIES_M2,
    SOURCE_BCB_SGS_27842: SERIES_M2,
}

KNOWN_SOURCE_KEYS: frozenset[str] = frozenset(
    (*MARKET_SOURCES, SOURCE_BCB_FOCUS, LEGACY_GOLD_SOURCE)
)


def get_series(series_id: str) -> MarketSeriesDefinition:
    """Return the catalog definition or raise ``CatalogError``."""
    try:
        return MARKET_SERIES_CATALOG[series_id]
    except KeyError as exc:
        raise CatalogError(f"Série de mercado desconhecida: {series_id!r}.") from exc


def validate_series(series_id: str) -> MarketSeriesDefinition:
    """Validate and return one series definition."""
    if not isinstance(series_id, str) or not series_id:
        raise CatalogError("Série de mercado ausente.")
    return get_series(series_id)


def validate_source(source_key: str) -> str:
    """Validate that ``source_key`` is a known market source."""
    if not isinstance(source_key, str) or source_key not in KNOWN_SOURCE_KEYS:
        raise CatalogError(f"Fonte de mercado desconhecida: {source_key!r}.")
    return source_key


def validate_series_source(series_id: str, source_key: str) -> str:
    """Validate that ``source_key`` may write observations for ``series_id``."""
    definition = validate_series(series_id)
    if not isinstance(source_key, str) or source_key not in MARKET_SOURCES:
        raise CatalogError(f"Fonte de mercado desconhecida: {source_key!r}.")
    expected = MARKET_SOURCES[source_key]
    if expected != definition.series_id:
        raise CatalogError(
            f"Fonte {source_key!r} não pertence à série {series_id!r}."
        )
    return source_key


def series_for_source(source_key: str) -> MarketSeriesDefinition:
    """Return the series definition that receives observations of a source."""
    validate_source(source_key)
    mapped = MARKET_SOURCES.get(source_key)
    if mapped is None:
        raise CatalogError(
            f"Fonte {source_key!r} não produz observações de série."
        )
    return get_series(mapped)


def source_label(source_key: str) -> str:
    """Return the display origin label used by domain quotes."""
    return MARKET_SOURCE_LABELS.get(source_key, source_key)


def catalog_rows() -> list[MarketSeriesDefinition]:
    """Return the catalog in deterministic series-id order."""
    return [MARKET_SERIES_CATALOG[key] for key in sorted(MARKET_SERIES_CATALOG)]


def scale_for_series(series_id: str) -> int:
    """Return the catalog scale of a series."""
    return validate_series(series_id).scale


SERIES_CATALOG = MARKET_SERIES_CATALOG
SOURCES = MARKET_SOURCES
get_series_definition = get_series


__all__ = [
    "KNOWN_SOURCE_KEYS",
    "LEGACY_GOLD_SOURCE",
    "MARKET_SERIES_CATALOG",
    "MARKET_SOURCES",
    "MARKET_SOURCE_LABELS",
    "SERIES_CATALOG",
    "SERIES_DOL_FRONT",
    "SERIES_GOLD_BRL_G",
    "SERIES_M2",
    "SERIES_RESERVES_USD",
    "SERIES_USD_BRL",
    "SERIES_XAU_USD",
    "SOURCES",
    "SOURCE_B3_BDI",
    "SOURCE_BCB_FOCUS",
    "SOURCE_BCB_SGS_1",
    "SOURCE_BCB_SGS_13621",
    "SOURCE_BCB_SGS_27810",
    "SOURCE_BCB_SGS_27842",
    "SOURCE_DOL_FRONT",
    "SOURCE_YAHOO_GC_F",
    "CatalogError",
    "MarketSeriesDefinition",
    "catalog_rows",
    "get_series",
    "get_series_definition",
    "scale_for_series",
    "series_for_source",
    "source_label",
    "validate_series",
    "validate_series_source",
    "validate_source",
]
