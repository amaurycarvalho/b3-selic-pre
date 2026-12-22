"""Despacho dos métodos MCP e das chamadas de tools."""

from __future__ import annotations

from b3_selic_pre.application import mcp_services
from b3_selic_pre.presentation.mcp import protocol
from b3_selic_pre.presentation.mcp import tools as tool_module
from b3_selic_pre.presentation.mcp.catalog import (
    TOOL_DEFINITIONS,
    TOOL_NAMES,
)

INSTRUCTIONS = (
    "Servidor somente leitura das taxas referenciais SELIC Pré. "
    "Atende apenas com dados do cache local; não acessa a B3 ou a CVM "
    "durante as chamadas. Use data_referencia e listar_datas para descobrir "
    "o que está disponível. Para vendas do Tesouro Direto, use tesouro_vendas "
    "após preparar o cache com `b3-selic-pre tesouro`."
)


class Dispatcher:
    """Executa métodos de protocolo e tools, devolvendo resultados MCP."""

    def __init__(
        self: Dispatcher,
        cache: object,
        settings_factory: object,
        tesouro_cache: object | None = None,
        tesouro_cache_factory: object | None = None,
        tesouro_services: object | None = None,
        market_services: object | None = None,
        reserves_services: object | None = None,
        m2_services: object | None = None,
        holiday_cache: object | None = None,
        calendar_service: object | None = None,
    ) -> None:
        """Crie o dispatcher com o cache e a fábrica de settings."""
        self.cache = cache
        self.settings_factory = settings_factory
        self.tesouro_cache = tesouro_cache
        self.tesouro_cache_factory = tesouro_cache_factory
        self.tesouro_services = tesouro_services
        self.market_services = market_services
        self.reserves_services = reserves_services
        self.m2_services = m2_services
        self.holiday_cache = holiday_cache
        self.calendar_service = calendar_service

    def dispatch(
        self: Dispatcher,
        message: dict[str, object],
        event: object,
        legacy: bool = False,
        client_capabilities: dict[str, object] | None = None,
    ) -> dict[str, object]:
        """Dispatch one request to the matching protocol method."""
        method = message.get("method")
        params = message.get("params")
        if legacy:
            return self._dispatch_legacy(
                method, params, event, client_capabilities
            )
        if method == "initialize":
            raise protocol.initialize_error()
        if method not in ("server/discover", "tools/list", "tools/call"):
            raise protocol.JsonRpcError(
                protocol.METHOD_NOT_FOUND,
                f"Method not found: {method}",
            )
        protocol.validate_meta(params)
        if method == "server/discover":
            return protocol.discover_result(INSTRUCTIONS)
        if method == "tools/list":
            return self._list_tools(params)
        return self._call_tool(params, event)

    def _dispatch_legacy(
        self: Dispatcher,
        method: object,
        params: object,
        event: object,
        client_capabilities: dict[str, object] | None,
    ) -> dict[str, object]:
        if method == "initialize":
            requested = (
                params.get("protocolVersion") if isinstance(params, dict) else None
            )
            return protocol.legacy_initialize_result(requested, INSTRUCTIONS)
        if method == "ping":
            return {}
        if method in ("tools/list", "tools/call"):
            translated = self._legacy_params(params, client_capabilities)
            protocol.validate_meta(translated)
            if method == "tools/list":
                return protocol.legacy_result(self._list_tools(translated))
            return protocol.legacy_result(self._call_tool(translated, event))
        raise protocol.JsonRpcError(
            protocol.METHOD_NOT_FOUND,
            f"Method not found: {method}",
        )

    @staticmethod
    def _legacy_params(
        params: object,
        client_capabilities: dict[str, object] | None,
    ) -> dict[str, object]:
        translated = dict(params) if isinstance(params, dict) else {}
        raw_meta = translated.get("_meta")
        meta = dict(raw_meta) if isinstance(raw_meta, dict) else {}
        meta[protocol.META_VERSION] = protocol.PROTOCOL_VERSION
        meta[protocol.META_CAPABILITIES] = dict(client_capabilities or {})
        translated["_meta"] = meta
        return translated

    @staticmethod
    def _list_tools(params: object) -> dict[str, object]:
        cursor = params.get("cursor") if isinstance(params, dict) else None
        try:
            page, next_cursor = mcp_services.paginate(
                TOOL_DEFINITIONS, cursor, None
            )
        except ValueError as exc:
            raise protocol.InvalidParams(str(exc)) from exc
        payload: dict[str, object] = {"tools": page}
        if next_cursor is not None:
            payload["nextCursor"] = next_cursor
        return protocol.result(payload)

    def _call_tool(
        self: Dispatcher,
        params: object,
        event: object,
    ) -> dict[str, object]:
        if not isinstance(params, dict):
            raise protocol.InvalidParams("params deve ser um objeto")
        name = params.get("name")
        if not isinstance(name, str):
            raise protocol.InvalidParams("name obrigatório")
        if name not in TOOL_NAMES:
            raise protocol.InvalidParams(f"Unknown tool: {name}")
        context = tool_module.ToolContext(
            cache=self.cache,
            settings_factory=self.settings_factory,
            tesouro_cache=self.tesouro_cache,
            tesouro_cache_factory=self.tesouro_cache_factory,
            tesouro_services=self.tesouro_services,
            tesouro_repository=getattr(
                self.tesouro_services, "repository", None
            ),
            market_services=self.market_services,
            reserves_services=self.reserves_services,
            m2_services=self.m2_services,
            holiday_cache=self.holiday_cache,
            calendar_service=self.calendar_service,
        )
        try:
            payload = tool_module.call_tool(
                name,
                params.get("arguments"),
                context,
                event,
            )
        except mcp_services.DomainError as exc:
            return protocol.tool_result(exc.payload(), is_error=False)
        except protocol.JsonRpcError:
            raise
        except ValueError as exc:
            raise protocol.InvalidParams(str(exc)) from exc
        return protocol.tool_result(payload)
