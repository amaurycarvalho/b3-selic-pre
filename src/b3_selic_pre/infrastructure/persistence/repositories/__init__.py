"""Repositórios SQLite da infraestrutura de persistência."""

from __future__ import annotations

from b3_selic_pre.infrastructure.persistence.repositories.base import (
    SqliteRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.market_repository import (
    SqliteMarketRepository,
)
from b3_selic_pre.infrastructure.persistence.repositories.tesouro_repository import (
    SqliteTesouroRepository,
)

__all__ = [
    "SqliteMarketRepository",
    "SqliteRepository",
    "SqliteTesouroRepository",
]
