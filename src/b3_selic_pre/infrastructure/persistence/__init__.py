"""Fundação de persistência local em SQLite."""

from __future__ import annotations

from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    default_database_path,
)
from b3_selic_pre.infrastructure.persistence.diagnostics import (
    build_diagnostics,
)
from b3_selic_pre.infrastructure.persistence.factory import (
    PersistenceFactory,
    build_persistence_factory,
)
from b3_selic_pre.infrastructure.persistence.migrations import (
    DEFAULT_MIGRATIONS,
    Migration,
    apply_migrations,
)
from b3_selic_pre.infrastructure.persistence.transaction import (
    transaction,
    transaction_on,
)

__all__ = [
    "DEFAULT_MIGRATIONS",
    "Database",
    "Migration",
    "PersistenceFactory",
    "apply_migrations",
    "build_diagnostics",
    "build_persistence_factory",
    "default_database_path",
    "transaction",
    "transaction_on",
]
