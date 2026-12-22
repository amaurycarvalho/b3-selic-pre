"""Renderização JSON do diagnóstico SQLite para a CLI."""

from __future__ import annotations

import json
from collections.abc import Callable


def diagnostico(build_diagnostics: Callable[[], dict[str, object]]) -> int:
    """Print the diagnostics payload as JSON and return success."""
    print(json.dumps(build_diagnostics(), ensure_ascii=False, indent=2))
    return 0


__all__ = ["diagnostico"]
