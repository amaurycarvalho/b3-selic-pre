"""Testes headless do seletor de testes usados no CI de push."""

from types import SimpleNamespace

from scripts.select_branch_tests import (
    GUARD_TESTS,
    MODE_FULL,
    MODE_NONE,
    MODE_SELECTED,
    Selection,
    build_pytest_command,
    changed_files_from_git,
    main,
    select_tests,
)


def _result(returncode=0, stdout=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout)


def _fake_git(*results):
    calls = iter(results)
    recorded = []

    def run(args, cwd):
        recorded.append((args, cwd))
        return next(calls)

    return run, recorded


def test_mapped_source_selects_feature_tests_and_guards() -> None:
    selection = select_tests(
        ["src/b3_selic_pre/application/m2/config.py"]
    )

    assert selection.mode == MODE_SELECTED
    assert "tests/test_m2_domain.py" in selection.files
    for guard in GUARD_TESTS:
        assert guard in selection.files
    assert "tests/test_about.py" not in selection.files


def test_unknown_source_path_falls_back_to_full_suite() -> None:
    selection = select_tests(
        ["src/b3_selic_pre/application/formatting.py"]
    )

    assert selection.mode == MODE_FULL


def test_missing_mapping_glob_falls_back_to_full_suite(tmp_path) -> None:
    selection = select_tests(
        ["src/b3_selic_pre/application/m2/config.py"],
        root=tmp_path,
    )

    assert selection.mode == MODE_FULL


def test_shared_and_config_paths_fall_back_to_full_suite() -> None:
    paths = [
        "pyproject.toml",
        "Makefile",
        "scripts/check_commit_message.py",
        ".github/workflows/ci.yml",
        "tests/architecture_allowlist.py",
        "tests/btd_fixtures.py",
        "tests/conftest.py",
        "src/b3_selic_pre/__init__.py",
    ]
    for path in paths:
        assert select_tests([path]).mode == MODE_FULL, path


def test_docs_only_selects_no_tests() -> None:
    selection = select_tests(["README.md", "docs/guia.txt", "CHANGELOG.md"])

    assert selection.mode == MODE_NONE
    assert selection.files == ()


def test_docs_mixed_with_code_selects_code_tests() -> None:
    selection = select_tests(
        ["README.md", "src/b3_selic_pre/application/m2/config.py"]
    )

    assert selection.mode == MODE_SELECTED
    assert "tests/test_m2_domain.py" in selection.files


def test_changed_test_file_selects_itself_and_guards() -> None:
    selection = select_tests(["tests/test_about.py"])

    assert selection.mode == MODE_SELECTED
    assert "tests/test_about.py" in selection.files
    assert set(GUARD_TESTS).issubset(selection.files)


def test_empty_changed_files_selects_none() -> None:
    assert select_tests([]).mode == MODE_NONE


def test_dirty_working_tree_falls_back_to_full_suite(monkeypatch) -> None:
    run, _ = _fake_git(_result(stdout=" M README.md\n"))
    monkeypatch.setattr(
        "scripts.select_branch_tests._run_git",
        run,
    )

    assert changed_files_from_git() is None


def test_missing_base_ref_falls_back_to_full_suite(monkeypatch) -> None:
    run, _ = _fake_git(
        _result(),
        _result(),
        _result(returncode=1),
    )
    monkeypatch.setattr(
        "scripts.select_branch_tests._run_git",
        run,
    )

    assert changed_files_from_git() is None


def test_failed_fetch_falls_back_to_full_suite(monkeypatch) -> None:
    run, _ = _fake_git(_result(), _result(returncode=1))
    monkeypatch.setattr(
        "scripts.select_branch_tests._run_git",
        run,
    )

    assert changed_files_from_git() is None


def test_missing_merge_base_falls_back_to_full_suite(monkeypatch) -> None:
    run, _ = _fake_git(
        _result(),
        _result(),
        _result(stdout="abc123\n"),
        _result(returncode=1),
    )
    monkeypatch.setattr(
        "scripts.select_branch_tests._run_git",
        run,
    )

    assert changed_files_from_git() is None


def test_valid_git_diff_returns_changed_files(monkeypatch) -> None:
    run, recorded = _fake_git(
        _result(),
        _result(),
        _result(stdout="abc123\n"),
        _result(stdout="abc123\n"),
        _result(stdout="README.md\nsrc/b3_selic_pre/application/m2/config.py\n"),
    )
    monkeypatch.setattr(
        "scripts.select_branch_tests._run_git",
        run,
    )

    changed = changed_files_from_git()

    assert changed == [
        "README.md",
        "src/b3_selic_pre/application/m2/config.py",
    ]
    assert recorded[0][0] == ["status", "--porcelain"]
    assert recorded[1][0] == ["fetch", "--no-tags", "origin", "main"]
    assert recorded[4][0] == [
        "diff",
        "--name-only",
        "origin/main...HEAD",
    ]


def test_pytest_command_for_selected_runs_without_coverage() -> None:
    selection = Selection(MODE_SELECTED, ("tests/test_m2_domain.py",))

    command = build_pytest_command(selection, python="/usr/bin/python3")

    assert command == [
        "/usr/bin/python3",
        "-m",
        "pytest",
        "--tb=short",
        "tests/test_m2_domain.py",
    ]
    assert not any(
        "cov" in part for part in command
    )


def test_pytest_command_for_full_runs_without_coverage() -> None:
    command = build_pytest_command(
        Selection(MODE_FULL), python="/usr/bin/python3"
    )

    assert command == [
        "/usr/bin/python3",
        "-m",
        "pytest",
        "--tb=short",
    ]
    assert not any("cov" in part for part in command)


def test_pytest_command_is_absent_for_docs_only() -> None:
    assert build_pytest_command(Selection(MODE_NONE)) is None


def test_main_docs_only_does_not_run_pytest(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        "scripts.select_branch_tests.changed_files_from_git",
        lambda: ["README.md"],
    )
    monkeypatch.setattr(
        "scripts.select_branch_tests.subprocess.run",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("pytest should not run")
        ),
    )

    assert main([]) == 0
    assert "Documentation-only change" in capsys.readouterr().out
