"""Portas e modelos de persistência do agregado monetário M2."""

from __future__ import annotations

from typing import Protocol


class M2Repository(Protocol):
    """Contrato-base para armazenar séries do agregado M2."""

    def read_snapshot(self: M2Repository) -> object | None:
        """Read the persisted M2 snapshot."""

    def write_snapshot(self: M2Repository, snapshot: object) -> None:
        """Persist one M2 snapshot."""


__all__ = ["M2Repository"]
