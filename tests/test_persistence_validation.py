"""Testes de validação de entradas e separação de falhas de persistência."""

from __future__ import annotations

import base64
import sqlite3
from pathlib import Path

import pytest

from b3_selic_pre.application.errors import (
    CommunicationError,
    PersistenceError,
)
from b3_selic_pre.application.tesouro import TesouroDataError, parse_vendas
from b3_selic_pre.application.tesouro import _parsing as tesouro_parsing
from b3_selic_pre.infrastructure import b3_download, b3_list
from b3_selic_pre.infrastructure.b3_download import (
    parse_csv,
    parse_download_payload,
)
from b3_selic_pre.infrastructure.b3_list import normalize_records
from b3_selic_pre.infrastructure.persistence.database import (
    Database,
    default_database_path,
)
from b3_selic_pre.presentation.logging_utils import is_communication_error

HEADER = (
    "Tipo Titulo;Vencimento do Titulo;Data de Liquidacao da Venda;"
    "PU;Quantidade;Valor"
)


def _csv(*rows: str) -> bytes:
    return ("\n".join((HEADER, *rows)) + "\n").encode("utf-8")


def _row(pu: str = "10,00") -> str:
    return f"Tesouro Selic;02/01/2029;01/10/2026;{pu};1,00;10,00"


@pytest.mark.parametrize(
    "pu",
    [
        "NaN",
        "Infinity",
        "-Infinity",
        "10,1234567",
        "999999999999999999,00",
        "",
    ],
)
def test_tesouro_parser_rejects_non_finite_scale_and_limit(pu):
    with pytest.raises(TesouroDataError):
        parse_vendas(_csv(_row(pu)))


def test_tesouro_parser_accepts_pu_with_six_decimals():
    sales = parse_vendas(_csv(_row("15000,123456")))

    assert str(sales[0].pu) == "15000.123456"


def test_tesouro_parser_rejects_value_above_two_decimals():
    with pytest.raises(TesouroDataError, match="escala"):
        parse_vendas(
            _csv(
                "Tesouro Selic;02/01/2029;01/10/2026;10,00;"
                "1,001;10,00"
            )
        )


def test_tesouro_parser_accepts_volumes_above_100k_rows(monkeypatch):
    rows = ["Tesouro Selic;02/01/2029;01/10/2026;10,00;1,00;10,00"] * 1001
    monkeypatch.setattr(tesouro_parsing, "MAX_TESOURO_ROWS", 1000)
    with pytest.raises(TesouroDataError, match="linhas"):
        parse_vendas(_csv(*rows))
    monkeypatch.setattr(tesouro_parsing, "MAX_TESOURO_ROWS", 250_000)
    assert len(parse_vendas(_csv(*rows))) == 1001


def test_tesouro_parser_rejects_oversized_payload_and_rows(monkeypatch):
    valid = _csv(_row())
    monkeypatch.setattr(
        tesouro_parsing, "MAX_TESOURO_PAYLOAD_BYTES", len(valid) - 1
    )
    with pytest.raises(TesouroDataError, match="tamanho"):
        parse_vendas(valid)
    large = _csv(_row(), _row())
    monkeypatch.setattr(
        tesouro_parsing, "MAX_TESOURO_PAYLOAD_BYTES", len(large)
    )
    monkeypatch.setattr(tesouro_parsing, "MAX_TESOURO_ROWS", 1)
    with pytest.raises(TesouroDataError, match="linhas"):
        parse_vendas(large)


def test_tesouro_validation_preserves_raw_cache_file(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    raw_file = cache_dir / "vendastesourodireto.csv"
    original = _csv(_row())
    raw_file.write_bytes(original)
    with pytest.raises(TesouroDataError):
        parse_vendas(_csv(_row("NaN")))
    assert raw_file.read_bytes() == original
    assert not (cache_dir / "b3-selic-pre.db").exists()


@pytest.mark.parametrize("rate", ["abc", "1e5", "1.2.3", "9" * 40])
def test_b3_csv_rejects_invalid_rate(rate):
    text = (
        "Descrição;Dias Úteis;Dias Corridos;Preço/Taxa\n"
        f"Selic;1;1;{rate}\n"
    )
    with pytest.raises(ValueError):
        parse_csv(text)


def test_b3_parsers_reject_oversized_payload_and_rows(monkeypatch):
    monkeypatch.setattr(b3_download, "MAX_B3_PAYLOAD_BYTES", 10)
    with pytest.raises(ValueError, match="tamanho"):
        parse_csv("header\nrow\nstill-too-long")
    with pytest.raises(ValueError, match="tamanho"):
        parse_download_payload(b"x" * 11)
    monkeypatch.setattr(b3_download, "MAX_B3_PAYLOAD_BYTES", 1_000_000)
    monkeypatch.setattr(b3_download, "MAX_B3_CSV_ROWS", 1)
    text = (
        "Descrição;Dias Úteis;Dias Corridos;Preço/Taxa\n"
        "Selic;1;1;14,90\n"
        "Selic;2;2;14,80\n"
    )
    with pytest.raises(ValueError, match="linhas"):
        parse_csv(text)
    encoded = base64.b64encode(text.encode("latin-1"))
    with pytest.raises(ValueError, match="linhas"):
        parse_download_payload(encoded)


def test_b3_normalize_records_validates_rate_and_record_limit(monkeypatch):
    with pytest.raises(ValueError):
        normalize_records(
            {"results": [{"day252": 1, "day360": 1, "rate": "NaN"}]}
        )
    with pytest.raises(ValueError):
        normalize_records(
            {"results": [{"day252": 1, "day360": 1, "rate": None}]}
        )
    with pytest.raises(ValueError):
        normalize_records(
            {"results": [{"day252": 1, "day360": 1, "rate": True}]}
        )
    monkeypatch.setattr(b3_list, "MAX_B3_CSV_ROWS", 1)
    with pytest.raises(ValueError, match="limite"):
        normalize_records(
            {
                "results": [
                    {"day252": 1, "day360": 1, "rate": "14,9"},
                    {"day252": 2, "day360": 2, "rate": "14,8"},
                ]
            }
        )


def test_production_database_path_derives_only_from_data_base(tmp_path):
    from unittest import mock

    with mock.patch(
        "b3_selic_pre.infrastructure.persistence.database.data_base",
        return_value=tmp_path,
    ):
        assert default_database_path() == (
            tmp_path / "b3-selic-pre" / "database" / "b3-selic-pre.db"
        )
        assert Database().path == default_database_path()


def test_third_party_sqlite_is_not_attached_to_main_connection(tmp_path):
    main = Database(tmp_path / "main.db")
    foreign = tmp_path / "third-party.db"
    foreign_connection = sqlite3.connect(str(foreign))
    try:
        foreign_connection.execute("CREATE TABLE foreign_data (id INTEGER)")
        foreign_connection.execute("INSERT INTO foreign_data VALUES (1)")
        foreign_connection.commit()
    finally:
        foreign_connection.close()
    before = foreign.read_bytes()
    with main.connection() as connection:
        with pytest.raises(sqlite3.Error):
            connection.execute(
                "ATTACH DATABASE ? AS third_party", (str(foreign),)
            )
        tables = connection.execute(
            "SELECT name FROM sqlite_master"
        ).fetchall()
    assert tables == []
    assert foreign.read_bytes() == before


def test_persistence_failure_is_not_source_failure_and_preserves_raw(
    tmp_path,
):
    raw_file = tmp_path / "raw.csv"
    raw_file.write_bytes(b"raw-content")
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory", encoding="utf-8")
    database = Database(blocker / "b3-selic-pre.db")
    with pytest.raises(PersistenceError) as context:
        with database.connection():
            pass
    assert not isinstance(context.value, CommunicationError)
    assert not is_communication_error(context.value)
    assert raw_file.read_bytes() == b"raw-content"
