"""Erros de contrato compartilhados pela camada de aplicação."""

from __future__ import annotations


class CommunicationError(Exception):
    """Falha prevista de comunicação com um serviço externo."""


class PersistenceError(Exception):
    """Falha operacional da persistência local, distinta de falha de fonte."""


class PersistenceBusyError(PersistenceError):
    """O banco local permaneceu bloqueado além do tempo limite."""


class PersistenceCorruptionError(PersistenceError):
    """O banco local está corrompido ou incompatível."""


class PersistenceMigrationError(PersistenceError):
    """Uma migração local falhou ou está inválida."""


class PersistenceValidationError(PersistenceError):
    """Dado ou identificador inválido rejeitado antes da persistência."""
