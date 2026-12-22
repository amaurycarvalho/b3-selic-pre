"""Testes da importação incremental do cache bruto e da ponte lazy."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from b3_selic_pre.application.errors import PersistenceValidationError
from b3_selic_pre.application.market.ports import MarketObservation
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.domain.reserves import (
    ATIVO_RESERVAS,
    FONTE_RESERVAS,
    UNIDADE_RESERVAS,
)
from b3_selic_pre.infrastructure.market.raw_cache import MarketRawCache
from b3_selic_pre.infrastructure.persistence.database import Database
from b3_selic_pre.infrastructure.persistence.market_bridge import (
    MarketRepositoryBridge,
)
from b3_selic_pre.infrastructure.persistence.market_importer import (
    ALL_SOURCES,
    MarketImporter,
)
from b3_selic_pre.infrastructure.persistence.repositories import (
    SqliteMarketRepository,
)


def _repo(tmp_path):
    return SqliteMarketRepository(Database(tmp_path / "market.db"))


def _quote(day, value, ativo="usd", unidade="BRL/USD", origem="BCB SGS 1"):
    return MarketQuote(
        day,
        ativo,
        value,
        unidade,
        origem,
        "oficial",
        "2026-10-30T12:00:00+00:00",
    )


def _raw(tmp_path):
    return MarketRawCache(tmp_path)


def _snapshot_files(cache_dir):
    raw = cache_dir / "raw"
    return {
        str(path.relative_to(cache_dir)): path.read_bytes()
        for path in sorted(raw.rglob("*"))
        if path.is_file()
    }


def test_import_all_sources_and_preserve_raw_files(tmp_path):
    raw = _raw(tmp_path)
    raw.write_quote("bcb_sgs_1", _quote("2026-10-30", 5.4321))
    raw.write_quote(
        "b3_bdi",
        _quote("2026-10-30", 5.43, origem="B3 BDI"),
    )
    raw.write_quote(
        "dol_front",
        _quote("2026-10-30", 5.42, origem="B3 DOL"),
    )
    raw.write_quote(
        "yahoo_gc_f",
        _quote(
            "2026-10-30",
            2800.800048828125,
            ativo="xau_usd",
            unidade="USD/oz",
            origem="Yahoo GC=F",
        ),
    )
    raw.write_snapshot(
        "bcb_sgs_13621",
        [_quote("2026-10-30", 364540.0, ATIVO_RESERVAS, UNIDADE_RESERVAS, FONTE_RESERVAS)],
        source=FONTE_RESERVAS,
    )
    raw.write_snapshot(
        "bcb_sgs_27810",
        [_quote("2026-10-01", 7910949081.0, "m2", "BRL_mil", "BCB SGS 27810")],
        unidade="BRL_mil",
        metodo="oficial",
        source="BCB SGS 27810",
    )
    raw.write_document(
        "bcb_focus",
        "focus.json",
        {
            "schema_version": 2,
            "expectations": [
                {
                    "ano": 2027,
                    "mediana": 5.5958,
                    "minimo": 4.8,
                    "maximo": 6.42,
                    "data_publicacao": "2026-10-30",
                    "indicador": "Câmbio",
                }
            ],
        },
    )
    before = _snapshot_files(tmp_path)
    repo = _repo(tmp_path / "data")
    importer = MarketImporter(repo, tmp_path)

    result = importer.import_all()

    assert set(result) == set(ALL_SOURCES)
    assert result["bcb_sgs_1"] is True
    assert result["bcb_sgs_13621"] is True
    assert result["bcb_sgs_27810"] is True
    assert result["bcb_focus"] is True
    assert repo.read_observations("usd_brl", source_key="b3_bdi")[0].value == Decimal("5.43")
    assert repo.read_observations("dol_front")[0].source_key == "dol_front"
    assert repo.read_observations("xau_usd")[0].value == Decimal(
        "2800.800048828125"
    )
    assert repo.read_reserves()[0].value == Decimal("364540.00")
    focus = repo.read_focus_expectations()
    assert {item.statistic for item in focus} == {
        "mediana",
        "minimo",
        "maximo",
    }
    assert all(
        item.publication_date == "2026-10-30" for item in focus
    )
    assert _snapshot_files(tmp_path) == before


def test_unchanged_hash_skips_and_changed_content_is_incremental(tmp_path):
    raw = _raw(tmp_path)
    raw.write_quote("bcb_sgs_1", _quote("2026-10-29", 5.1))
    raw.write_quote("bcb_sgs_1", _quote("2026-10-30", 5.2))
    repo = _repo(tmp_path)
    importer = MarketImporter(repo, tmp_path)

    assert importer.import_source("bcb_sgs_1") is True
    first_state = repo.import_state("bcb_sgs_1")
    assert first_state is not None
    assert importer.import_source("bcb_sgs_1") is False
    assert repo.import_state("bcb_sgs_1").imported_at == first_state.imported_at

    raw.write_quote("bcb_sgs_1", _quote("2026-10-30", 5.3))
    assert importer.import_source("bcb_sgs_1") is True
    rows = repo.read_observations("usd_brl")
    assert [item.reference_date for item in rows] == [
        "2026-10-29",
        "2026-10-30",
    ]
    assert rows[-1].value == Decimal("5.3")
    assert repo.import_state("bcb_sgs_1").content_hash != first_state.content_hash


def test_malformed_entries_are_rejected_without_partial_writes(tmp_path):
    raw = _raw(tmp_path)
    raw.write_quote("bcb_sgs_1", _quote("2026-10-29", 5.1))
    directory = tmp_path / "raw" / "bcb_sgs_1"
    (directory / "2026-10-30.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "fonte": "bcb_sgs_1",
                "data": "2026-10-30",
                "valor": 5.12345,
                "unidade": "BRL/USD",
                "metodo": "oficial",
                "extraido_em": "t",
            }
        ),
        encoding="utf-8",
    )
    before = _snapshot_files(tmp_path)
    repo = _repo(tmp_path)
    with pytest.raises(PersistenceValidationError):
        MarketImporter(repo, tmp_path).import_source("bcb_sgs_1")
    assert repo.read_observations("usd_brl") == []
    assert _snapshot_files(tmp_path) == before

    (directory / "2026-10-31.json").write_text("{invalido", encoding="utf-8")
    with pytest.raises(PersistenceValidationError):
        MarketImporter(repo, tmp_path).import_source("bcb_sgs_1")


def test_absence_does_not_become_zero_and_legacy_gold_is_not_persisted(
    tmp_path,
):
    raw = _raw(tmp_path)
    raw.write_snapshot(
        "bcb_sgs_13621",
        [_quote("2026-10-29", 364540.0, ATIVO_RESERVAS, UNIDADE_RESERVAS, FONTE_RESERVAS)],
        source=FONTE_RESERVAS,
    )
    raw.write_quote(
        "ouro_derivado",
        _quote("2026-10-29", 647.7443792305726, "ouro", "BRL/g", "derivado"),
    )
    repo = _repo(tmp_path)
    importer = MarketImporter(repo, tmp_path)
    assert importer.import_all()["ouro_derivado" if False else "bcb_sgs_13621"]
    assert [item.reference_date for item in repo.read_reserves()] == [
        "2026-10-29"
    ]
    with pytest.raises(PersistenceValidationError):
        importer.import_source("ouro_derivado")
    assert repo.read_observations("gold_brl_g") == []


def test_focus_v1_imports_with_unknown_publication_and_v2_history(tmp_path):
    raw = _raw(tmp_path)
    legacy_payload = {
        "expectations": [
            {"ano": 2027, "mediana": 5.1, "minimo": 4.9, "maximo": 5.4}
        ]
    }
    raw.write_document("bcb_focus", "focus.json", legacy_payload)
    repo = _repo(tmp_path)
    importer = MarketImporter(repo, tmp_path)
    assert importer.import_source("bcb_focus") is True
    legacy = repo.latest_focus_expectations()
    assert {item.publication_date for item in legacy} == {""}
    assert {item.statistic for item in legacy} == {
        "mediana",
        "minimo",
        "maximo",
    }

    v2 = {
        "schema_version": 2,
        "expectations": [
            {
                "ano": 2027,
                "mediana": 5.7,
                "minimo": 5.2,
                "maximo": 6.1,
                "data_publicacao": "2026-10-30",
                "indicador": "Câmbio",
            }
        ],
    }
    raw.write_document("bcb_focus", "focus.json", v2)
    assert importer.import_source("bcb_focus") is True
    latest = repo.latest_focus_expectations()
    mediana = next(item for item in latest if item.statistic == "mediana")
    assert mediana.value == Decimal("5.7")
    assert mediana.publication_date == "2026-10-30"
    assert len(repo.read_focus_expectations()) == 6


def test_bridge_lazy_rebuild_is_read_only_and_tracks_changes(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    raw = _raw(cache_dir)
    raw.write_quote("bcb_sgs_1", _quote("2026-10-29", 5.1))
    repo = _repo(tmp_path / "data")
    bridge = MarketRepositoryBridge(
        repo, raw, lock_path=tmp_path / "market.lock"
    )
    before = sorted(
        str(path.relative_to(cache_dir))
        for path in cache_dir.rglob("*")
    )

    assert bridge.ensure_ready() is True
    assert len(repo.read_observations("usd_brl")) == 1
    assert sorted(
        str(path.relative_to(cache_dir))
        for path in cache_dir.rglob("*")
    ) == before

    raw.write_quote("bcb_sgs_1", _quote("2026-10-30", 5.2))
    bridge.ensure_ready()
    rows = repo.read_observations("usd_brl")
    assert [item.reference_date for item in rows] == [
        "2026-10-29",
        "2026-10-30",
    ]
    assert len(bridge.import_all()) == len(ALL_SOURCES)


def test_bridge_empty_state_and_repository_rebinding(tmp_path):
    raw = _raw(tmp_path)
    repo = _repo(tmp_path)
    bridge = MarketRepositoryBridge(repo, raw)
    assert bridge.ensure_ready() is True
    assert repo.read_observations("usd_brl") == []

    other = _repo(tmp_path / "other")
    other.write_observations(
        [
            MarketObservation(
                "usd_brl",
                "2026-10-30",
                "bcb_sgs_1",
                Decimal("5.4321"),
                "BRL/USD",
                "oficial",
                "t",
            )
        ]
    )
    assert bridge.ensure_ready(other) is True
    assert len(bridge.read(lambda repository: repository.read_series("usd_brl"), other)) == 1
    assert MarketRepositoryBridge(None, raw).ensure_ready() is False


def test_importer_records_verification_for_dates_snapshots_and_focus(tmp_path):
    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_FOCUS,
        DOMAIN_M2,
        DOMAIN_MARKET,
        DOMAIN_RESERVES,
        RawRetentionStore,
    )

    raw = _raw(tmp_path)
    raw.write_quote("bcb_sgs_1", _quote("2026-10-30", 5.4321))
    raw.write_snapshot(
        "bcb_sgs_13621",
        [
            _quote(
                "2026-10-30",
                364540.0,
                ATIVO_RESERVAS,
                UNIDADE_RESERVAS,
                FONTE_RESERVAS,
            )
        ],
        source=FONTE_RESERVAS,
    )
    raw.write_snapshot(
        "bcb_sgs_27810",
        [
            _quote(
                "2026-10-01",
                7910949081.0,
                "m2",
                "BRL_mil",
                "BCB SGS 27810",
            )
        ],
        unidade="BRL_mil",
        metodo="oficial",
        source="BCB SGS 27810",
    )
    raw.write_document(
        "bcb_focus",
        "focus.json",
        {
            "schema_version": 2,
            "expectations": [
                {
                    "ano": 2027,
                    "mediana": 5.5958,
                    "data_publicacao": "2026-10-30",
                }
            ],
        },
    )
    repo = _repo(tmp_path)
    MarketImporter(repo, tmp_path).import_all()
    store = RawRetentionStore(repo.database)

    assert store.get(
        DOMAIN_MARKET, "bcb_sgs_1/2026-10-30.json"
    ) is not None
    assert store.get(
        DOMAIN_RESERVES, "bcb_sgs_13621/snapshot.json"
    ) is not None
    assert store.get(
        DOMAIN_M2, "bcb_sgs_27810/snapshot.json"
    ) is not None
    assert store.get(
        DOMAIN_FOCUS, "bcb_focus/focus.json"
    ) is not None


def test_bridge_import_cleans_expired_verified_raw_without_emptying_repository(
    tmp_path,
):
    from datetime import UTC, datetime, timedelta

    from b3_selic_pre.infrastructure.persistence.raw_retention import (
        DOMAIN_M2,
        DOMAIN_MARKET,
        RawRetentionStore,
    )

    raw = _raw(tmp_path)
    raw.write_quote("bcb_sgs_1", _quote("2026-10-30", 5.4321))
    raw.write_quote("dol_front", _quote("2026-10-30", 5.42, origem="B3 DOL"))
    raw.write_snapshot(
        "bcb_sgs_27810",
        [
            _quote(
                "2026-10-01",
                7910949081.0,
                "m2",
                "BRL_mil",
                "BCB SGS 27810",
            )
        ],
        unidade="BRL_mil",
        metodo="oficial",
        source="BCB SGS 27810",
    )
    repo = _repo(tmp_path)
    bridge = MarketRepositoryBridge(repo, raw, cache_dir=tmp_path)
    bridge.import_all()
    store = RawRetentionStore(repo.database)
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    for domain, key in (
        (DOMAIN_MARKET, "bcb_sgs_1/2026-10-30.json"),
        (DOMAIN_MARKET, "dol_front/2026-10-30.json"),
        (DOMAIN_M2, "bcb_sgs_27810/snapshot.json"),
    ):
        state = store.get(domain, key)
        assert state is not None
        store.record(domain, key, state.verified_hash, verified_at=old)

    bridge.import_all()

    assert not (tmp_path / "raw" / "bcb_sgs_1" / "2026-10-30.json").exists()
    assert not (tmp_path / "raw" / "dol_front" / "2026-10-30.json").exists()
    assert (tmp_path / "raw" / "bcb_sgs_27810" / "snapshot.json").exists()
    assert repo.read_observations("usd_brl")
    assert repo.read_observations("dol_front")
    assert repo.read_observations("m2")
    assert bridge.ensure_ready()
    assert repo.read_observations("usd_brl")
    assert repo.read_observations("dol_front")
    assert repo.read_observations("m2")
    assert not (tmp_path / "raw" / "bcb_sgs_1" / "2026-10-30.json").exists()
