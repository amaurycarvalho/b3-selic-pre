"""Estado de era de protocolo limitado a uma conexão MCP stdio."""

from __future__ import annotations

import threading

_MODERN_METHODS = ("server/discover", "tools/list", "tools/call")


class ConnectionState:
    """Protocol era and negotiated state scoped to one stdio connection."""

    def __init__(self: ConnectionState) -> None:
        """Start a connection without a selected protocol era."""
        self._lock = threading.Lock()
        self._mode: str | None = None
        self._capabilities: dict[str, object] = {}

    def resolve(
        self: ConnectionState,
        message: dict[str, object],
    ) -> tuple[bool, dict[str, object]]:
        """Select the era from the first request and capture legacy caps."""
        method = message.get("method")
        params = message.get("params")
        with self._lock:
            if self._mode is None:
                if method == "initialize":
                    self._mode = "legacy"
                elif method in _MODERN_METHODS or (
                    isinstance(params, dict)
                    and isinstance(params.get("_meta"), dict)
                ):
                    self._mode = "modern"
            if (
                self._mode == "legacy"
                and method == "initialize"
                and isinstance(params, dict)
            ):
                capabilities = params.get("capabilities")
                if isinstance(capabilities, dict):
                    self._capabilities = dict(capabilities)
            return self._mode == "legacy", dict(self._capabilities)
