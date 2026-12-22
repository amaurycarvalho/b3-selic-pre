"""Portas e modelos de persistência do Tesouro Direto."""

from __future__ import annotations

from typing import Protocol


class TesouroRepository(Protocol):
    """Contrato-base para armazenar snapshots do Tesouro Direto."""

    def read_snapshot(self: TesouroRepository, name: str) -> object | None:
        """Read one persisted snapshot by logical name."""

    def write_snapshot(
        self: TesouroRepository, name: str, snapshot: object
    ) -> None:
        """Persist one snapshot by logical name."""


__all__ = ["TesouroRepository"]
