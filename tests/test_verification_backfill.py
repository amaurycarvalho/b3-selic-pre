"""Testes do backfill idempotente de carimbos de verificação."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal

from b3_selic_pre.application.calendar.ports import YearHolidays
from b3_selic_pre.application.market.ports import MarketObservation
from b3_selic_pre.domain.calendar import Holiday
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    DOMAIN_CALENDAR,
    DOMAIN_MARKET,
    DOMAIN_RATES,
    DOMAIN_TESOURO,
    RawRetentionStore,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteHolidayRepository,
    SqliteMarketRepository,
    SqliteRateRepository,
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.persistence.verification_backfill import (
    backfill_verifications,
)
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache
from b3_selic_pre.infrastructure.tesouro_importer import TesouroImporter

HEADER = (
    "Tipo Titulo;Vencimento do Titulo;Data de Liquidacao da Venda;"
    "PU;Quantidade;Valor"
)
VENDAS = (
    HEADER
    + "\nTesouro Selic 2029;02/01/2029;01/10/2026;"
    "15000,123456;2,00;30000,00\n"
).encode()


def _write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _tesouro_cache(tmp_path):
    cache = TesouroCache(tmp_path / "tesouro")
    cache.save(
        VENDAS,
        {
            "schema_version": 1,
            "dataset_name": "vendas",
            "dataset_id": "id",
            "resource_id": "rid",
            "resource_url": "https://example.test/vendas.csv",
            "downloaded_at": "2026-10-30T10:00:00+00:00",
            "checked_at": "2026-10-30T11:00:00+00:00",
            "size_bytes": len(VENDAS),
            "row_count": 1,
        },
    )
    return cache


def test_backfill_rates_creates_only_compatible_stamp_and_is_idempotent(
    tmp_path,
):
    database = Database(tmp_path / "db.sqlite")
    repo = SqliteRateRepository(database)
    repo.replace_curve(
        "2026-10-30",
        [RateRecord(1, 3, "13,65")],
        source="GetList",
        fetched_at="2026-10-30T12:00:00+00:00",
    )
    rates_dir = tmp_path / "rates"
    matching = _write(
        rates_dir / "2026-10-30.json",
        {
            "cached_at": "2026-10-30T12:00:00+00:00",
            "ttl_minutes": None,
            "records": [{"day252": 1, "day360": 3, "rate": "13,65"}],
        },
    )
    _write(
        rates_dir / "2026-10-29.json",
        {
            "cached_at": "2026-10-29T12:00:00+00:00",
            "ttl_minutes": None,
            "records": [{"day252": 1, "day360": 3, "rate": "12,00"}],
        },
    )

    first = backfill_verifications(
        database,
        rates_dir=rates_dir,
        market_dir=tmp_path / "missing-market",
        calendar_dir=tmp_path / "missing-calendar",
        tesouro_dir=tmp_path / "missing-tesouro",
        verified_at="2026-10-31T00:00:00+00:00",
    )

    assert first["rates"] == ["2026-10-30"]
    store = RawRetentionStore(database)
    state = store.get(DOMAIN_RATES, "2026-10-30")
    assert state is not None
    assert state.verified_at == "2026-10-31T00:00:00+00:00"
    assert state.verified_hash == hashlib.sha256(
        matching.read_bytes()
    ).hexdigest()
    assert store.get(DOMAIN_RATES, "2026-10-29") is None

    second = backfill_verifications(
        database,
        rates_dir=rates_dir,
        market_dir=tmp_path / "missing-market",
        calendar_dir=tmp_path / "missing-calendar",
        tesouro_dir=tmp_path / "missing-tesouro",
        verified_at="2026-11-30T00:00:00+00:00",
    )
    assert second["rates"] == []
    assert store.get(DOMAIN_RATES, "2026-10-30").verified_at == (
        "2026-10-31T00:00:00+00:00"
    )


def test_backfill_market_and_calendar_stamps_current_files(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    market = SqliteMarketRepository(database)
    market.write_observations(
        [
            MarketObservation(
                "usd_brl",
                "2026-10-30",
                "bcb_sgs_1",
                Decimal("5.4321"),
                "BRL/USD",
                "oficial",
                "2026-10-30T12:00:00+00:00",
            )
        ]
    )
    raw = MarketRawCache(tmp_path / "market")
    raw.write_quote(
        "bcb_sgs_1",
        MarketQuote(
            "2026-10-30",
            "usd",
            5.4321,
            "BRL/USD",
            "BCB SGS 1",
            "oficial",
            "2026-10-30T12:00:00+00:00",
        ),
    )
    calendar = SqliteHolidayRepository(database)
    calendar.write(
        YearHolidays(
            year=2026,
            holidays=(Holiday(date(2026, 1, 1), "Confraternizacao"),),
            fetched_at="2026-10-30T12:00:00+00:00",
        )
    )
    _write(
        tmp_path / "calendar" / "holidays" / "2026.json",
        {
            "schema_version": 1,
            "year": 2026,
            "source": "ANBIMA",
            "fetched_at": "2026-10-30T12:00:00+00:00",
            "published": True,
            "holidays": [
                {
                    "date": "2026-01-01",
                    "name": "Confraternizacao",
                    "category": "ANBIMA",
                }
            ],
        },
    )

    result = backfill_verifications(
        database,
        rates_dir=tmp_path / "missing-rates",
        market_dir=tmp_path / "market" / "raw",
        calendar_dir=tmp_path / "calendar" / "holidays",
        tesouro_dir=tmp_path / "missing-tesouro",
    )

    assert result["market"] == ["bcb_sgs_1/2026-10-30.json"]
    assert result["calendar"] == ["2026"]
    store = RawRetentionStore(database)
    assert store.get(DOMAIN_MARKET, "bcb_sgs_1/2026-10-30.json") is not None
    assert store.get(DOMAIN_CALENDAR, "2026") is not None


def test_backfill_tesouro_compatible_divergent_and_existing_stamp(tmp_path):
    database = Database(tmp_path / "db.sqlite")
    cache = _tesouro_cache(tmp_path)
    repo = SqliteTesouroRepository(database)
    importer = TesouroImporter(repo, str(tmp_path / "tesouro"))
    assert importer.import_resource("vendas") is True
    store = RawRetentionStore(database)
    store.delete(DOMAIN_TESOURO, "vendas:csv")
    store.delete(DOMAIN_TESOURO, "vendas:metadata")

    first = backfill_verifications(
        database,
        rates_dir=tmp_path / "missing-rates",
        market_dir=tmp_path / "missing-market",
        calendar_dir=tmp_path / "missing-calendar",
        tesouro_dir=tmp_path / "tesouro",
        verified_at="2026-10-31T00:00:00+00:00",
    )

    assert first["tesouro"] == ["vendas:csv"]
    csv_state = store.get(DOMAIN_TESOURO, "vendas:csv")
    meta_state = store.get(DOMAIN_TESOURO, "vendas:metadata")
    assert csv_state is not None and meta_state is not None
    assert csv_state.verified_at == "2026-10-31T00:00:00+00:00"

    again = backfill_verifications(
        database,
        rates_dir=tmp_path / "missing-rates",
        market_dir=tmp_path / "missing-market",
        calendar_dir=tmp_path / "missing-calendar",
        tesouro_dir=tmp_path / "tesouro",
        verified_at="2026-11-30T00:00:00+00:00",
    )
    assert again["tesouro"] == []
    assert store.get(DOMAIN_TESOURO, "vendas:csv").verified_at == (
        "2026-10-31T00:00:00+00:00"
    )

    store.delete(DOMAIN_TESOURO, "vendas:csv")
    cache.csv_path.write_bytes(VENDAS + b"changed")
    diverged = backfill_verifications(
        database,
        rates_dir=tmp_path / "missing-rates",
        market_dir=tmp_path / "missing-market",
        calendar_dir=tmp_path / "missing-calendar",
        tesouro_dir=tmp_path / "tesouro",
    )
    assert diverged["tesouro"] == []
    assert store.get(DOMAIN_TESOURO, "vendas:csv") is None
