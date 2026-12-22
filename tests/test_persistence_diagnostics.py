"""Testes do diagnóstico SQLite headless e do comando CLI."""

from __future__ import annotations

import io
import json
import sqlite3
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from b3_selic_pre.infrastructure.persistence import security
from b3_selic_pre.infrastructure.persistence.diagnostics import (
    build_diagnostics,
)
from b3_selic_pre.infrastructure.persistence.security import SQLITE_LIMITS
from b3_selic_pre.presentation import cli


def test_diagnostics_reports_required_fields():
    report = build_diagnostics()
    assert report["sqlite_version"] == sqlite3.sqlite_version
    assert report["python_version"] == sys.version
    for name in ("DEFENSIVE", "TRUSTED_SCHEMA", "ENABLE_LOAD_EXTENSION"):
        option = report["options"][name]
        assert set(option) >= {"available", "applied"}
    assert report["options"]["foreign_keys"]["applied"] is True
    assert report["options"]["trusted_schema_pragma"]["applied"] is True
    expected_limits = {
        name: target for name, _constant, target in SQLITE_LIMITS
    }
    assert report["limits"] == expected_limits
    assert report["limit_targets"] == expected_limits
    extensions = report["extensions"]
    assert extensions["api_available"] is True
    assert extensions["loading_disabled"] is True
    json.dumps(report)


def test_diagnostics_distinguishes_unavailable_option():
    original = security._apply_option

    def fake(connection, constant_name, value):
        if constant_name == "SQLITE_DBCONFIG_TRUSTED_SCHEMA":
            return {
                "available": False,
                "applied": False,
                "reason": "não suportada",
            }
        return original(connection, constant_name, value)

    with mock.patch.object(security, "_apply_option", side_effect=fake):
        report = build_diagnostics()
    option = report["options"]["TRUSTED_SCHEMA"]
    assert option["available"] is False
    assert option["applied"] is False


def test_diagnostics_does_not_block_on_version_difference():
    with mock.patch.object(sqlite3, "sqlite_version", "0.0.0"):
        report = build_diagnostics()
    assert report["sqlite_version"] == "0.0.0"
    assert report["limits"]["SQL_LENGTH"] == 1_000_000


class _Settings:
    def log_retention_days(self):
        return 7


def _run_cli(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with mock.patch(
        "b3_selic_pre.presentation.cli.Settings", return_value=_Settings()
    ), mock.patch(
        "b3_selic_pre.presentation.cli.configure_logging",
        return_value=Path("/tmp/b3-selic-pre.log"),
    ), mock.patch(
        "b3_selic_pre.presentation.cli.configure_stderr_logging"
    ), mock.patch(
        "b3_selic_pre.presentation.cli.install_exception_hooks"
    ), mock.patch(
        "b3_selic_pre.presentation.cli.log_invocation"
    ):
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = cli.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def test_cli_diagnostics_prints_json_and_returns_zero():
    code, output, _stderr = _run_cli(["diagnostico"])
    assert code == 0
    payload = json.loads(output)
    assert payload["sqlite_version"] == sqlite3.sqlite_version
    assert "limits" in payload


def test_cli_diagnostics_alias_works():
    code, output, _stderr = _run_cli(["diagnostico-sqlite"])
    assert code == 0
    assert json.loads(output)["sqlite_version"] == sqlite3.sqlite_version


def test_cli_diagnostics_rejects_arbitrary_sql_option():
    code, _output, stderr = _run_cli(["diagnostico", "--sql", "DROP TABLE x"])
    assert code == 2
    assert "unrecognized arguments" in stderr
