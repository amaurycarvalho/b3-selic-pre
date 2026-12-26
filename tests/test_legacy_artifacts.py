"""Testes do housekeeping seguro de artefatos derivados legados."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from b3_selic_pre.application.market.ports import MarketObservation
from b3_selic_pre.application.tesouro.ports import SourceMetadata
from b3_selic_pre.domain.models import VendaTesouroDireto
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.legacy_artifacts import (
    DOMAIN_LEGACY_ARTIFACTS,
    housekeeping_legacy_artifacts,
)
from b3_selic_pre.infrastructure.persistence.raw_retention import (
    RawRetentionStore,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteMarketRepository,
    SqliteTesouroRepository,
)


def _write(path, payload=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload if payload is not None else {"ok": True}),
        encoding="utf-8",
    )
    return path


def _seed(database):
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
                "xau_usd",
                "2026-10-30",
                "yahoo_gc_f",
                Decimal("2000.0"),
                "USD/oz",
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
        SourceMetadata(source_key="vendas", row_count=1),
    )


def _artifacts(root):
    return {
        "market/derived/k/series.json": _write(
            root / "market" / "derived" / "k" / "series.json"
        ),
        "market/reservas/precomputed/k/artifact.json": _write(
            root / "market" / "reservas" / "precomputed" / "k" / "artifact.json"
        ),
        "market/m2/precomputed/k/artifact.json": _write(
            root / "market" / "m2" / "precomputed" / "k" / "artifact.json"
        ),
        "tesouro/analytics/manifest.json": _write(
            root / "tesouro" / "analytics" / "manifest.json"
        ),
        "market/precomputed/k/artifact.json": _write(
            root / "market" / "precomputed" / "k" / "artifact.json"
        ),
        "market/raw/ouro_derivado/2026-10-30.json": _write(
            root / "market" / "raw" / "ouro_derivado" / "2026-10-30.json"
        ),
    }


def test_simulation_does_not_modify_cache_or_database(tmp_path):
    root = tmp_path / "cache"
    database = Database(tmp_path / "db.sqlite")
    _seed(database)
    paths = _artifacts(root)
    before = {str(path): path.read_bytes() for path in paths.values()}

    result = housekeeping_legacy_artifacts(
        root, database=database, dry_run=True
    )

    assert result["removed"] == []
    assert {str(path): path.read_bytes() for path in paths.values()} == before
    store = RawRetentionStore(database)
    assert all(
        store.get(DOMAIN_LEGACY_ARTIFACTS, relative) is None
        for relative in paths
    )
    assert any(
        entry["action"] == "preserved"
        and "seria verificado" in entry["reason"]
        for entry in result["entries"]
    )


def test_verified_artifacts_removed_after_grace_and_others_preserved(tmp_path):
    root = tmp_path / "cache"
    database = Database(tmp_path / "db.sqlite")
    _seed(database)
    paths = _artifacts(root)
    unknown = root / "market" / "derived" / "k" / "notes.txt"
    unknown.write_text("x", encoding="utf-8")
    corrupt = root / "market" / "precomputed" / "bad" / "artifact.json"
    corrupt.parent.mkdir(parents=True, exist_ok=True)
    corrupt.write_text("{bad", encoding="utf-8")
    rates = _write(
        root / "rates" / "2026-10-30.json",
        {"cached_at": "2026-10-30T12:00:00+00:00", "records": []},
    )
    symlink = root / "market" / "derived" / "link" / "series.json"
    symlink.parent.mkdir(parents=True, exist_ok=True)
    symlink.symlink_to(paths["market/derived/k/series.json"])
    now = datetime(2026, 10, 30, tzinfo=UTC)

    first = housekeeping_legacy_artifacts(
        root, database=database, dry_run=False, now=now
    )
    assert first["removed"] == []
    assert all(path.exists() for path in paths.values())

    later = now + timedelta(days=31)
    second = housekeeping_legacy_artifacts(
        root, database=database, dry_run=False, now=later
    )

    assert set(second["removed"]) == set(paths)
    assert all(not path.exists() for path in paths.values())
    assert unknown.exists() and corrupt.exists() and symlink.is_symlink()
    assert rates.exists()
    entries = {item["path"]: item for item in second["entries"]}
    assert "allowlist" in entries["market/derived/k/notes.txt"]["reason"]
    assert "symlink" in entries["market/derived/link/series.json"]["reason"]
    assert "corrompido" in entries[
        "market/precomputed/bad/artifact.json"
    ]["reason"]
    assert "rates/2026-10-30.json" not in entries
    assert SqliteMarketRepository(database).read_observations("usd_brl")
    assert SqliteTesouroRepository(database).read_sales()


def test_modified_after_verification_is_preserved(tmp_path):
    root = tmp_path / "cache"
    database = Database(tmp_path / "db.sqlite")
    _seed(database)
    target = _write(root / "market" / "derived" / "k" / "series.json")
    now = datetime(2026, 10, 30, tzinfo=UTC)
    housekeeping_legacy_artifacts(
        root, database=database, dry_run=False, now=now
    )
    _write(target, {"changed": True})

    result = housekeeping_legacy_artifacts(
        root,
        database=database,
        dry_run=False,
        now=now + timedelta(days=31),
    )

    assert result["removed"] == []
    assert target.exists()
    assert any(
        "modificado" in entry["reason"]
        for entry in result["entries"]
        if entry["path"] == "market/derived/k/series.json"
    )


def test_missing_normalized_equivalent_is_preserved(tmp_path):
    root = tmp_path / "cache"
    database = Database(tmp_path / "db.sqlite")
    target = _write(root / "market" / "m2" / "precomputed" / "k" / "artifact.json")

    result = housekeeping_legacy_artifacts(
        root,
        database=database,
        dry_run=False,
        now=datetime(2026, 10, 30, tzinfo=UTC),
    )

    assert result["removed"] == []
    assert target.exists()
    assert any(
        "equivalente normalizado ausente" in entry["reason"]
        for entry in result["entries"]
    )


def test_audit_report_distinguishes_normalized_pending_and_artifacts(
    tmp_path,
):
    from b3_selic_pre.application.calendar.ports import YearHolidays
    from b3_selic_pre.application.market.ports import MarketImportState
    from b3_selic_pre.domain.calendar import Holiday
    from b3_selic_pre.infrastructure.persistence.migration_report import (
        build_migration_report,
    )
    from b3_selic_pre.infrastructure.persistence.repositories import (
        SqliteHolidayRepository,
    )

    root = tmp_path / "cache"
    database = Database(tmp_path / "db.sqlite")
    _seed(database)
    market = SqliteMarketRepository(database)
    market.set_import_state(
        MarketImportState(
            "bcb_sgs_1",
            "hash",
            "2026-10-30T12:00:00+00:00",
            "2026-10-30",
        )
    )
    _write(
        root / "market" / "raw" / "bcb_sgs_1" / "2026-10-30.json",
        {"schema_version": 1},
    )
    _write(
        root / "market" / "raw" / "bcb_sgs_1" / "2026-10-31.json",
        {"schema_version": 1},
    )
    holidays = SqliteHolidayRepository(database)
    holidays.write(
        YearHolidays(
            year=2026,
            holidays=(Holiday(date(2026, 1, 1), "Confraternizacao"),),
            fetched_at="2026-10-30T12:00:00+00:00",
        )
    )
    _write(
        root / "calendar" / "holidays" / "2026.json",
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
    _write(root / "market" / "derived" / "k" / "series.json")
    db_before = database.path.read_bytes()

    report = build_migration_report(database, cache_root=root)

    assert database.path.read_bytes() == db_before
    market_entries = {
        item["key"]: item for item in report["domains"]["market"]["entries"]
    }
    assert market_entries["bcb_sgs_1/2026-10-30.json"]["state"] == (
        "already_present"
    )
    assert market_entries["bcb_sgs_1/2026-10-31.json"]["state"] == "pending"
    calendar_entries = report["domains"]["calendar"]["entries"]
    assert calendar_entries[0]["state"] == "already_present"
    artifact = report["domains"]["derived_artifacts"]["entries"][0]
    assert artifact["legacy"] is True
    assert "elegível" in artifact["reason"]
