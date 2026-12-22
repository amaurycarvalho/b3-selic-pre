"""Fábrica de persistência com inicialização lazy e injeção de dependências."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from b3_selic_pre.application.errors import PersistenceError
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.migrations import Migration


class PersistenceFactory:
    """Provide a lazily initialized database and injectable repositories."""

    def __init__(
        self: PersistenceFactory,
        database: Database | None = None,
        repositories: Mapping[str, object] | None = None,
        migrations: Iterable[Migration] | None = None,
    ) -> None:
        """Store inputs without creating or migrating the database yet."""
        self._database = database
        self._repositories = dict(repositories or {})
        self._migrations = (
            tuple(migrations) if migrations is not None else None
        )
        self._initialized = False

    @property
    def initialized(self: PersistenceFactory) -> bool:
        """Return whether the database has already been initialized."""
        return self._initialized

    @property
    def database(self: PersistenceFactory) -> Database:
        """Create and migrate the database on first use."""
        if self._database is None:
            self._database = Database()
        if not self._initialized:
            self._database.initialize(self._migrations)
            self._initialized = True
        return self._database

    def initialize(self: PersistenceFactory) -> Database:
        """Force lazy initialization and return the database."""
        return self.database

    def register_repository(
        self: PersistenceFactory, name: str, repository: object
    ) -> None:
        """Register an injected repository under a logical domain name."""
        if not isinstance(name, str) or not name:
            raise PersistenceError("Nome de repositório inválido.")
        self._repositories[name] = repository

    def repository(self: PersistenceFactory, name: str) -> object:
        """Return a registered repository or raise an explicit error."""
        try:
            return self._repositories[name]
        except KeyError as exc:
            raise PersistenceError(
                f"Repositório não registrado: {name!r}."
            ) from exc

    def repositories(self: PersistenceFactory) -> dict[str, object]:
        """Return a copy of the registered repositories."""
        return dict(self._repositories)


def build_persistence_factory(
    database: Database | None = None,
    repositories: Mapping[str, object] | None = None,
    migrations: Iterable[Migration] | None = None,
) -> PersistenceFactory:
    """Create a persistence factory with optional injected dependencies."""
    return PersistenceFactory(database, repositories, migrations)


__all__ = ["PersistenceFactory", "build_persistence_factory"]
