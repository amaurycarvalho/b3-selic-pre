"""Modelos puros do agregado monetário M2."""

from __future__ import annotations

from dataclasses import dataclass

ATIVO_M2 = "m2"
FONTE_M2_PRIMARIA = "BCB SGS 27810"
FONTE_M2_FALLBACK = "BCB SGS 27842"
UNIDADE_M2 = "BRL_mil"
UNIDADE_M2_TRILHOES = "BRL_trilhoes"
UNIDADE_M2_INDICE = "indice_base_100"
METODO_M2 = "oficial"


@dataclass(frozen=True)
class M2Indicators:
    """Indicadores de nível e variação do agregado M2.

    O nível é expresso em R$ trilhões; as variações usam percentual.
    Métricas sem histórico suficiente permanecem ``None``.
    """

    nivel_atual: float | None = None
    var_1m: float | None = None
    var_12m: float | None = None
    referencia: str | None = None
    unidade: str = UNIDADE_M2_TRILHOES

    @property
    def vazio(self: M2Indicators) -> bool:
        """Return whether no metric was computed."""
        return all(
            value is None
            for value in (
                self.nivel_atual,
                self.var_1m,
                self.var_12m,
            )
        )


__all__ = [
    "ATIVO_M2",
    "FONTE_M2_FALLBACK",
    "FONTE_M2_PRIMARIA",
    "METODO_M2",
    "UNIDADE_M2",
    "UNIDADE_M2_INDICE",
    "UNIDADE_M2_TRILHOES",
    "M2Indicators",
]
