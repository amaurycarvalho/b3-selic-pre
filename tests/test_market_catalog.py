"""Testes do catálogo puro de séries e escalas de mercado."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from b3_selic_pre.application.market.catalog import (
    MARKET_SERIES_CATALOG,
    MARKET_SOURCES,
    CatalogError,
    catalog_rows,
    get_series,
    series_for_source,
    source_label,
    validate_series,
    validate_series_source,
    validate_source,
)
from b3_selic_pre.infrastructure.persistence.decimal_scales import (
    MARKET_SERIES_SCALES,
    DecimalCodecError,
    scale_for,
)


def test_catalog_covers_consolidated_series_and_sources():
    assert set(MARKET_SERIES_CATALOG) == {
        "usd_brl",
        "dol_front",
        "xau_usd",
        "gold_brl_g",
        "reserves_usd",
        "m2",
    }
    assert set(MARKET_SOURCES) == {
        "bcb_sgs_1",
        "b3_bdi",
        "dol_front",
        "yahoo_gc_f",
        "bcb_sgs_13621",
        "bcb_sgs_27810",
        "bcb_sgs_27842",
    }
    assert [item.series_id for item in catalog_rows()] == sorted(
        MARKET_SERIES_CATALOG
    )
    for series_id, definition in MARKET_SERIES_CATALOG.items():
        assert definition.unit
        assert definition.periodicity
        assert definition.method
        assert definition.interpretation_rules
        assert definition.scale == scale_for("market_series", series_id)
        assert definition.scale == MARKET_SERIES_SCALES[series_id].scale


def test_catalog_scales_profile_values():
    assert scale_for("market_series", "usd_brl") == 4
    assert scale_for("market_series", "dol_front") == 7
    assert scale_for("market_series", "xau_usd") == 12
    assert scale_for("market_series", "gold_brl_g") == 4
    assert scale_for("market_series", "reserves_usd") == 2
    assert scale_for("market_series", "m2") == 2
    with pytest.raises(DecimalCodecError):
        scale_for("market_series", "desconhecida")


def test_selection_rules_are_explicit_and_pure():
    assert get_series("usd_brl").primary_source == "bcb_sgs_1"
    assert get_series("usd_brl").alternative_source == "b3_bdi"
    assert "BCB SGS 1" in get_series("usd_brl").interpretation_rules
    assert get_series("m2").primary_source == "bcb_sgs_27810"
    assert get_series("m2").alternative_source == "bcb_sgs_27842"
    assert get_series("gold_brl_g").method == "derivado"
    assert series_for_source("bcb_sgs_27842").series_id == "m2"
    assert source_label("yahoo_gc_f") == "Yahoo GC=F"

    path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "b3_selic_pre"
        / "application"
        / "market"
        / "catalog.py"
    )
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "sqlite3" not in imports
    assert "pathlib" not in imports


def test_unknown_series_and_sources_are_rejected():
    with pytest.raises(CatalogError):
        validate_series("unknown")
    with pytest.raises(CatalogError):
        validate_series("")
    with pytest.raises(CatalogError):
        validate_source("unknown")
    with pytest.raises(CatalogError):
        validate_series_source("usd_brl", "yahoo_gc_f")
    with pytest.raises(CatalogError):
        series_for_source("ouro_derivado")
    with pytest.raises(CatalogError):
        series_for_source("bcb_focus")
