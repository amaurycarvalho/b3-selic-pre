"""Seed compartilhado de todos os domínios para testes de persistência."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from b3_selic_pre.application.tesouro.ports import SourceMetadata
from b3_selic_pre.domain.calendar import Holiday
from b3_selic_pre.domain.models import VendaTesouroDireto
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.application.calendar.ports import YearHolidays
from b3_selic_pre.application.market.ports import (
    FocusExpectationRecord,
    MarketObservation,
)
from b3_selic_pre.domain.models import RateRecord
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteHolidayRepository,
    SqliteMarketRepository,
    SqliteRateRepository,
    SqliteTesouroRepository,
)
from b3_selic_pre.infrastructure.tesouro_cache import TesouroCache


def seed_all_domains(database: Database) -> dict[str, object]:
    """Persist one representative record of every migrated domain."""
    database.initialize()
    tesouro = SqliteTesouroRepository(database)
    tesouro.replace_sales(
        [
            VendaTesouroDireto(
                "Tesouro Selic 2029",
                "2029-01-02",
                "2026-10-30",
                Decimal("15000.123456"),
                Decimal("2.00"),
                Decimal("30000.00"),
            )
        ],
        SourceMetadata(
            source_key="vendas",
            dataset_name="dataset",
            import_sha256="vendas-hash",
            row_count=1,
        ),
    )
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
            ),
            MarketObservation(
                "reserves_usd",
                "2026-10-30",
                "bcb_sgs_13621",
                Decimal("364540.00"),
                "USD_milhoes",
                "oficial",
                "2026-10-30T12:00:00+00:00",
            ),
            MarketObservation(
                "m2",
                "2026-10-01",
                "bcb_sgs_27810",
                Decimal("7910949081.00"),
                "BRL_mil",
                "oficial",
                "2026-10-30T12:00:00+00:00",
            ),
        ]
    )
    market.upsert_focus_expectations(
        [
            FocusExpectationRecord(
                "Câmbio",
                2027,
                "2026-10-30",
                "mediana",
                "bcb_focus",
                Decimal("5.8"),
                "2026-10-30T12:00:00+00:00",
            )
        ]
    )
    rates = SqliteRateRepository(database)
    rates.replace_curve(
        "2026-10-30",
        [RateRecord(day252=1, day360=3, rate="13,65")],
        source="GetList",
        fetched_at="2026-10-30T12:00:00+00:00",
    )
    holidays = SqliteHolidayRepository(database)
    holidays.write(
        YearHolidays(
            year=2026,
            holidays=(
                Holiday(date(2026, 1, 1), "Confraternizacao", "ANBIMA"),
                Holiday(date(2026, 12, 24), "Vespera de Natal", "B3"),
            ),
            source="ANBIMA",
            source_url="https://example.test/2026",
            fetched_at="2026-10-30T12:00:00+00:00",
        )
    )
    return {"tesouro": tesouro, "market": market, "rates": rates, "holidays": holidays}


def assert_all_domains(database: Database) -> None:
    """Assert that every migrated domain still has its seeded data."""
    tesouro = SqliteTesouroRepository(database)
    assert len(tesouro.read_sales()) == 1
    assert tesouro.metadata("vendas").import_sha256 == "vendas-hash"
    market = SqliteMarketRepository(database)
    assert market.read_observations("usd_brl")[0].value == Decimal("5.4321")
    assert market.read_observations("reserves_usd")[0].value == Decimal(
        "364540.00"
    )
    assert market.read_observations("m2")[0].value == Decimal("7910949081.00")
    assert market.read_focus_expectations()[0].value == Decimal("5.8")
    rates = SqliteRateRepository(database)
    curve = rates.read_curve("2026-10-30")
    assert curve is not None
    assert curve.records[0].rate == "13,65"
    holidays = SqliteHolidayRepository(database)
    year = holidays.read(2026)
    assert year is not None
    assert {item.category for item in year.holidays} == {"ANBIMA", "B3"}


__all__ = ["assert_all_domains", "seed_all_domains"]
