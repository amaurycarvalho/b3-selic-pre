"""Configuração headless dos serviços do agregado monetário M2."""

from __future__ import annotations

from dataclasses import dataclass

SCHEMA_VERSION = 1
JANELA_PADRAO = "1a"
JANELAS = ("6m", "1a", "3a", "5a", "10a")
MESES_JANELA = {
    "6m": 6,
    "1a": 12,
    "3a": 36,
    "5a": 60,
    "10a": 120,
}
SOBREPOSICAO_MESES = 1
RETENCAO_ANOS = 12
TTL_MES_CORRENTE_DIAS = 7


def meses_janela(janela: str) -> int:
    """Return how many months a named window covers."""
    return MESES_JANELA.get(janela, MESES_JANELA[JANELA_PADRAO])


@dataclass
class M2Config:
    """Janela, revisões, retenção e TTL do agregado monetário M2."""

    janela: str = JANELA_PADRAO
    sobreposicao_meses: int = SOBREPOSICAO_MESES
    retencao_anos: int = RETENCAO_ANOS
    ttl_mes_corrente_dias: int = TTL_MES_CORRENTE_DIAS
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_mapping(
        cls: type[M2Config], data: dict | None = None
    ) -> M2Config:
        """Build the M2 configuration from a plain mapping."""
        values = data or {}
        cache = values.get("cache")
        cache_values = cache if isinstance(cache, dict) else {}
        janela = str(values.get("janela", JANELA_PADRAO))
        if janela not in JANELAS:
            janela = JANELA_PADRAO
        return cls(
            janela=janela,
            sobreposicao_meses=int(
                values.get(
                    "sobreposicao_meses",
                    cache_values.get(
                        "sobreposicao_meses", SOBREPOSICAO_MESES
                    ),
                )
            ),
            retencao_anos=int(
                values.get(
                    "retencao_anos",
                    cache_values.get("retencao_anos", RETENCAO_ANOS),
                )
            ),
            ttl_mes_corrente_dias=int(
                values.get(
                    "ttl_mes_corrente_dias",
                    cache_values.get(
                        "ttl_mes_corrente_dias", TTL_MES_CORRENTE_DIAS
                    ),
                )
            ),
            schema_version=int(values.get("schema_version", SCHEMA_VERSION)),
        )

    def meses(self: M2Config) -> int:
        """Return the configured display window in months."""
        return meses_janela(self.janela)

    def parametros(self: M2Config) -> dict[str, object]:
        """Return the parameters that affect the precomputed hash."""
        return {
            "schema_version": self.schema_version,
            "retencao_anos": self.retencao_anos,
        }


__all__ = [
    "JANELAS",
    "JANELA_PADRAO",
    "MESES_JANELA",
    "RETENCAO_ANOS",
    "SCHEMA_VERSION",
    "SOBREPOSICAO_MESES",
    "TTL_MES_CORRENTE_DIAS",
    "M2Config",
    "meses_janela",
]
