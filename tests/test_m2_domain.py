"""Testes dos modelos puros do agregado monetário M2."""

from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_FALLBACK,
    FONTE_M2_PRIMARIA,
    UNIDADE_M2,
    UNIDADE_M2_INDICE,
    UNIDADE_M2_TRILHOES,
    M2Indicators,
)


def test_constants_and_units():
    assert ATIVO_M2 == "m2"
    assert FONTE_M2_PRIMARIA == "BCB SGS 27810"
    assert FONTE_M2_FALLBACK == "BCB SGS 27842"
    assert UNIDADE_M2 == "BRL_mil"
    assert UNIDADE_M2_TRILHOES == "BRL_trilhoes"
    assert UNIDADE_M2_INDICE == "indice_base_100"


def test_indicators_equality_and_empty_state():
    first = M2Indicators(nivel_atual=7.9, var_12m=8.1)
    second = M2Indicators(nivel_atual=7.9, var_12m=8.1)

    assert first == second
    assert first.unidade == UNIDADE_M2_TRILHOES
    assert not first.vazio
    assert M2Indicators().vazio
