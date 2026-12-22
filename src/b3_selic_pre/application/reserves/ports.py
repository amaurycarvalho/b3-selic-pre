"""Portas e modelos de persistência das reservas internacionais."""

from __future__ import annotations

from typing import Protocol


class ReservesRepository(Protocol):
    """Contrato-base para armazenar séries de reservas internacionais."""

    def read_snapshot(self: ReservesRepository) -> object | None:
        """Read the persisted reserves snapshot."""

    def write_snapshot(self: ReservesRepository, snapshot: object) -> None:
        """Persist one reserves snapshot."""


__all__ = ["ReservesRepository"]
