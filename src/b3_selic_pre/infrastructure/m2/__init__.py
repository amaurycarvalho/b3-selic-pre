"""Adaptadores e composição dos serviços do agregado monetário M2."""

from b3_selic_pre.infrastructure.m2.factory import (
    M2Services,
    build_m2_services,
)

__all__ = ["M2Services", "build_m2_services"]
