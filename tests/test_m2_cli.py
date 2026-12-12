"""Testes do subcomando m2 da CLI."""

import json
from argparse import Namespace
from pathlib import Path

from b3_selic_pre.application.m2.indicators import compute_indicators
from b3_selic_pre.application.m2.payloads import m2_payload
from b3_selic_pre.domain.m2 import (
    ATIVO_M2,
    FONTE_M2_PRIMARIA,
    METODO_M2,
    UNIDADE_M2,
)
from b3_selic_pre.domain.market import MarketQuote
from b3_selic_pre.presentation import cli_commands, cli_parser


class FakeController:
    def __init__(self, payload=None, fail_refresh=False):
        self.payload = payload if payload is not None else _payload()
        self.load_calls = 0
        self.refresh_calls = 0
        self.force_calls = []
        self.fail_refresh = fail_refresh

    def load_cache_only(self):
        self.load_calls += 1
        return self.payload

    def refresh(self, force=False):
        self.refresh_calls += 1
        self.force_calls.append(force)
        if self.fail_refresh:
            raise OSError("rede")
        return self.payload


def _quote(day, value):
    return MarketQuote(
        data=day,
        ativo=ATIVO_M2,
        valor=value,
        unidade=UNIDADE_M2,
        origem=FONTE_M2_PRIMARIA,
        metodo=METODO_M2,
        extraido_em="2026-10-30T12:00:00+00:00",
    )


def _monthly(count=14, start="2025-09-01", base=5_000_000_000.0):
    year, month = (int(part) for part in start.split("-")[:2])
    points = []
    for index in range(count):
        total = year * 12 + month - 1 + index
        current_year, month_index = divmod(total, 12)
        points.append(
            _quote(
                f"{current_year:04d}-{month_index + 1:02d}-01",
                base + index * 10_000_000.0,
            )
        )
    return points


def _payload(points=None):
    points = points or _monthly()
    window = {"inicio": points[0].data, "fim": points[-1].data}
    return m2_payload(
        points,
        compute_indicators(points),
        window,
        "Fontes de mercado",
        "2026-10-30T12:00:00",
    )


def _args(**overrides):
    values = {
        "inicio": None,
        "fim": None,
        "janela": "1a",
        "formato": "csv",
        "indicadores": False,
        "base100": False,
        "saida": None,
        "no_cache": False,
        "atualizar": False,
    }
    values.update(overrides)
    return Namespace(**values)


def test_parser_lists_m2_defaults_and_help():
    parser = cli_parser.build_parser()
    args = parser.parse_args(["m2"])

    assert args.comando == "m2"
    assert args.janela == "1a"
    assert args.formato == "csv"
    assert args.base100 is False
    assert "m2" in parser.format_help()
    assert parser.parse_args(["m2", "--janela", "10a"]).janela == "10a"
    assert (
        parser.parse_args(["m2", "--base-100"]).base100 is True
    )


def test_invalid_dates_return_2_without_loading(capsys):
    controller = FakeController()

    code = cli_commands.m2(_args(inicio="31/12/2026"), controller)

    assert code == 2
    assert "AAAA-MM-DD" in capsys.readouterr().err
    assert controller.load_calls == 0


def test_inicio_after_fim_returns_2(capsys):
    code = cli_commands.m2(
        _args(inicio="2026-12-31", fim="2026-01-01"), FakeController()
    )

    assert code == 2
    assert "posterior" in capsys.readouterr().err


def test_no_network_by_default(capsys):
    controller = FakeController()

    code = cli_commands.m2(_args(), controller)

    assert code == 0
    assert controller.load_calls == 1
    assert controller.refresh_calls == 0
    assert "DATA;VALOR;UNIDADE;ORIGEM;METODO" in capsys.readouterr().out


def test_atualizar_and_no_cache_refresh_with_force():
    controller = FakeController()

    assert cli_commands.m2(_args(atualizar=True), controller) == 0
    assert cli_commands.m2(_args(no_cache=True), controller) == 0

    assert controller.refresh_calls == 2
    assert controller.force_calls == [True, True]


def test_default_window_is_twelve_months(capsys):
    code = cli_commands.m2(_args(), FakeController())

    output = capsys.readouterr().out
    assert code == 0
    assert "2026-10-01" in output
    assert "2025-09-01" not in output


def test_ten_year_window_includes_older_points(capsys):
    code = cli_commands.m2(_args(janela="10a"), FakeController())

    output = capsys.readouterr().out
    assert code == 0
    assert "2025-09-01" in output


def test_json_stdout_contains_indicators(capsys):
    code = cli_commands.m2(
        _args(formato="json", indicadores=True), FakeController()
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["indicadores"]["nivel_atual"] is not None
    assert payload["serie"]["itens"][-1]["data"] == "2026-10-01"


def test_base100_csv_first_point_is_100(capsys):
    code = cli_commands.m2(_args(base100=True), FakeController())

    output = capsys.readouterr().out
    assert code == 0
    assert "2025-10-01;100;indice_base_100" in output


def test_default_directory_names(tmp_path):
    controller = FakeController()

    assert cli_commands.m2(_args(saida=str(tmp_path)), controller) == 0
    assert (tmp_path / "m2-serie.csv").exists()
    assert (
        cli_commands.m2(
            _args(saida=str(tmp_path), formato="json"), controller
        )
        == 0
    )
    assert (tmp_path / "m2.json").exists()


def test_single_artifact_can_be_written_to_file(tmp_path):
    target = tmp_path / "m2.csv"

    code = cli_commands.m2(_args(saida=str(target)), FakeController())

    assert code == 0
    assert target.exists()


def test_write_failure_returns_1(tmp_path, capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("sem permissão")

    from b3_selic_pre.presentation import cli_m2

    monkeypatch.setattr(cli_m2, "write_artifacts", fail)
    code = cli_commands.m2(
        _args(saida=str(tmp_path / "saida")), FakeController()
    )

    assert code == 1
    assert "Falha ao gravar" in capsys.readouterr().err


def test_no_data_returns_1_and_guides_update(capsys):
    payload = _payload(points=_monthly(count=1, start="2010-01-01"))

    code = cli_commands.m2(
        _args(inicio="2026-01-01", fim="2026-12-01"),
        FakeController(payload),
    )

    assert code == 1
    assert "--atualizar" in capsys.readouterr().err


def test_refresh_failure_returns_1(capsys):
    code = cli_commands.m2(
        _args(atualizar=True), FakeController(fail_refresh=True)
    )

    assert code == 1
    assert "Falha ao consultar o M2" in capsys.readouterr().err


def test_m2_handler_is_wired_in_cli_root():
    source = Path("src/b3_selic_pre/presentation/cli.py").read_text(
        encoding="utf-8"
    )
    assert 'if args.comando == "m2"' in source
    assert "_dispatch_m2" in source
    assert "build_m2_services" in source
