"""Testes do adaptador repository-first do MCP de taxas."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta
from unittest import mock

from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.disk_cache import DiskCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteRateRepository,
)
from b3_selic_pre.infrastructure.rates_cache import RateHistoryCacheReader
from b3_selic_pre.infrastructure.rates_factory import build_rates_services
from b3_selic_pre.presentation.mcp.server import McpServer

META = {
    "_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
    }
}


class _Settings:
    def __init__(self, data=None):
        self.data = data or {}

    def get(self, key, default=None):
        return self.data.get(key, default)


def _records(rate="13,65"):
    return [RateRecord(day252=1, day360=3, rate=rate)]


def _latest_business_day() -> str:
    day = datetime.now(UTC).date()
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day.isoformat()


def _line(method, params, request_id):
    return json.dumps(
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params,
        }
    )


def _call(name, arguments, request_id):
    return _line(
        "tools/call",
        {**META, "name": name, "arguments": arguments},
        request_id,
    )


def _run(lines, cache, settings):
    inp = io.StringIO("\n".join(lines) + "\n")
    out = io.StringIO()
    McpServer(cache=cache, settings_factory=lambda: settings).run(
        input_stream=inp, output_stream=out
    )
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_cache_reader_lists_repository_and_raw_and_reads_without_network(tmp_path):
    cache_dir = tmp_path / "rates"
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    today = datetime.now(UTC).date().isoformat()
    fetched = datetime.now(UTC).isoformat()
    repo.replace_curve(
        "2020-01-02",
        _records("10,00"),
        source="GetDownloadFile",
        fetched_at=fetched,
    )
    DiskCache(cache_dir).put(today, _records("14,00"), source="GetList")
    reader = RateHistoryCacheReader(
        repo, raw=DiskCache(cache_dir), cache_dir=str(cache_dir)
    )
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        entries = reader.list_entries()
        assert [entry.date for entry in entries] == ["2020-01-02", today]
        assert entries[0].source == "GetDownloadFile"
        assert entries[0].cached_at == fetched
        assert reader.get(today, read_only=True) == _records("14,00")
        assert reader.get("2020-01-02", read_only=True) == _records("10,00")
        mock_b3.fetch_rates_for_date.assert_not_called()
        mock_b3.fetch_reference_rates.assert_not_called()
        mock_b3.fetch_rates_download.assert_not_called()
    assert reader.last_cached_date() == today


def test_mcp_server_uses_repository_first_adapter_payloads(tmp_path):
    cache_dir = tmp_path / "rates"
    database = Database(tmp_path / "db.sqlite")
    services = build_rates_services(
        cache_dir, database=database, lock_path=tmp_path / "rates.lock"
    )
    today = _latest_business_day()
    fetched = datetime.now(UTC).isoformat()
    services.repository.replace_curve(
        "2020-01-02",
        _records("10,00"),
        source="GetDownloadFile",
        fetched_at=fetched,
    )
    DiskCache(cache_dir).put(
        today, _records("14,00"), source="GetList"
    )
    with mock.patch(
        "b3_selic_pre.infrastructure.cached_client.b3_client"
    ) as mock_b3:
        messages = _run(
            [
                _call("listar_datas", {}, 1),
                _call("consultar_curva", {"data": today}, 2),
                _call("evolucao", {"data": today}, 3),
                _call("data_referencia", {}, 4),
            ],
            services.cache_reader,
            _Settings({"data_referencia": "2020-01-02"}),
        )
        mock_b3.fetch_rates_for_date.assert_not_called()
    by_id = {message["id"]: message for message in messages}
    dates = by_id[1]["result"]["structuredContent"]["itens"]
    assert {item["data"] for item in dates} == {"2020-01-02", today}
    old = next(item for item in dates if item["data"] == "2020-01-02")
    assert old["fonte"] == "GetDownloadFile"
    assert old["cached_at"] == fetched
    curve = by_id[2]["result"]["structuredContent"]
    assert curve["data"] == today
    assert curve["itens"][0]["taxa_texto"] == "14,00"
    reference = by_id[4]["result"]["structuredContent"]
    assert reference["data_referencia"] == "2020-01-02"
    assert reference["disponivel"] is True
