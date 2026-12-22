"""Testes do caminho MCP alimentado pelo repositório SQLite."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from b3_selic_pre.application import mcp_services
from b3_selic_pre.domain.models import (
    EstoqueTesouroDireto,
    ResgateTesouroDireto,
    VendaTesouroDireto,
)
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.tesouro_factory import (
    build_tesouro_services,
)
from b3_selic_pre.presentation.mcp.context import ToolContext
from b3_selic_pre.presentation.mcp.tool_handlers import (
    tesouro_estoque,
    tesouro_resgates,
    tesouro_vendas,
)

NOW = datetime.now(UTC).isoformat()


def _meta(key):
    from b3_selic_pre.application.tesouro.ports import SourceMetadata

    return SourceMetadata(
        source_key=key,
        resource_id=f"id-{key}",
        checked_at=NOW,
        downloaded_at=NOW,
        last_modified=NOW,
        last_data_date="2026-10-03",
        import_sha256=f"h-{key}",
        row_count=1,
    )


def _services(tmp_path):
    services = build_tesouro_services(
        tmp_path / "cache",
        database=Database(tmp_path / "tesouro.db"),
    )
    repo = services.repository
    assert isinstance(repo, SqliteTesouroRepository)
    repo.replace_sales(
        [
            VendaTesouroDireto(
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-10-01",
                Decimal("15000.123456"),
                Decimal("2.00"),
                Decimal("30000.00"),
            )
        ],
        _meta("vendas"),
    )
    repo.replace_redemptions(
        [
            ResgateTesouroDireto(
                "recompra",
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-10-01",
                None,
                Decimal("2.00"),
                Decimal("20000.00"),
            )
        ],
        _meta("recompra"),
    )
    repo.replace_inventory_ckan(
        [
            EstoqueTesouroDireto(
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-09",
                Decimal("15000.123456"),
                Decimal("2.00"),
                Decimal("30000.00"),
            )
        ],
        _meta("estoque"),
    )
    return services


def _context(services=None):
    return ToolContext(
        cache=object(),
        settings_factory=object,
        tesouro_services=services,
    )


def test_mcp_sales_reads_from_repository(tmp_path):
    services = _services(tmp_path)

    payload = tesouro_vendas({}, _context(services))

    assert payload["dataset"] == "vendas"
    assert payload["total_registros"] == 1
    assert payload["registros"][0]["pu"] == "15000.123456"
    assert payload["resource_id"] == "id-vendas"


def test_mcp_resgates_and_stock_read_from_repository(tmp_path):
    services = _services(tmp_path)

    resgates = tesouro_resgates({}, _context(services))
    estoque = tesouro_estoque({"mes": "2026-09"}, _context(services))

    assert resgates["total_registros"] == 1
    assert resgates["registros"][0]["tipo_resgate"] == "recompra"
    assert estoque["total_registros"] == 1
    assert estoque["registros"][0]["mes"] == "2026-09"


def test_mcp_empty_repository_without_raw_cache_is_cache_vazio(
    tmp_path,
):
    services = build_tesouro_services(
        tmp_path / "cache",
        database=Database(tmp_path / "tesouro.db"),
    )
    for handler in (tesouro_vendas, tesouro_resgates, tesouro_estoque):
        with pytest.raises(mcp_services.DomainError) as exc:
            handler({}, _context(services))
        assert exc.value.payload()["motivo"] == "cache_vazio"
