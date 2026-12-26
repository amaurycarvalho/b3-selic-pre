"""Testes de CLI para auditoria de migração e limpeza legada."""

from __future__ import annotations

import json


def test_cli_migration_audit_and_legacy_cleanup_dry_run(tmp_path, monkeypatch, capsys):
    from b3_selic_pre.presentation import cli

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    (tmp_path / "cache" / "b3-selic-pre" / "market" / "derived" / "k").mkdir(
        parents=True
    )
    (tmp_path / "cache" / "b3-selic-pre" / "market" / "derived" / "k" / "series.json").write_text(
        "{}", encoding="utf-8"
    )

    code = cli.main(["auditoria-migracao"])
    output = capsys.readouterr().out
    report = json.loads(output)
    assert code == 0
    assert report["readonly"] is True
    assert "domains" in report

    code = cli.main(["limpeza-legado"])
    result = json.loads(capsys.readouterr().out)
    assert code == 0
    assert result["dry_run"] is True
    assert result["removed"] == []
