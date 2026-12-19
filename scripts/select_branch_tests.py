#!/usr/bin/env python3
"""Select and run tests related to files changed in a branch push."""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent.parent

MODE_FULL = "full"
MODE_SELECTED = "selected"
MODE_NONE = "none"

GUARD_TESTS = (
    "tests/test_architecture.py",
    "tests/test_ui_test_budget.py",
)

SHARED_EXACT_PATHS = frozenset(
    {
        "pyproject.toml",
        "Makefile",
        "tests/architecture_allowlist.py",
        "tests/btd_fixtures.py",
        "tests/__init__.py",
        "src/b3_selic_pre/__init__.py",
    }
)

SHARED_PREFIXES = (
    "scripts/",
    ".github/",
)

TEST_MAP: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        (
            "src/b3_selic_pre/**/*m2*",
            "src/b3_selic_pre/**/monetario_tab.py",
        ),
        ("tests/test_m2_*.py",),
    ),
    (
        (
            "src/b3_selic_pre/**/*market*",
            "src/b3_selic_pre/presentation/gui/selic_pre_tab.py",
        ),
        ("tests/test_market_*.py",),
    ),
    (
        (
            "src/b3_selic_pre/**/*tesouro*",
            "src/b3_selic_pre/presentation/mcp/curve_handlers.py",
        ),
        ("tests/test_tesouro_*.py",),
    ),
    (
        ("src/b3_selic_pre/**/*reserves*",),
        ("tests/test_reserves_*.py",),
    ),
    (
        (
            "src/b3_selic_pre/**/*calendar*",
            "src/b3_selic_pre/**/feriados*",
        ),
        ("tests/test_calendar_*.py",),
    ),
    (
        ("src/b3_selic_pre/presentation/**/*chart*",),
        ("tests/test_chart_*.py", "tests/test_charts_*.py"),
    ),
    (
        (
            "src/b3_selic_pre/application/about.py",
            "src/b3_selic_pre/presentation/gui/about*.py",
        ),
        ("tests/test_about.py",),
    ),
    (
        ("src/b3_selic_pre/presentation/settings.py",),
        ("tests/test_settings.py",),
    ),
    (
        ("src/b3_selic_pre/infrastructure/xdg.py",),
        ("tests/test_xdg.py",),
    ),
    (
        (
            "src/b3_selic_pre/infrastructure/logging_setup.py",
            "src/b3_selic_pre/presentation/logging_utils.py",
        ),
        ("tests/test_logging.py", "tests/test_logging_utils.py"),
    ),
    (
        (
            "src/b3_selic_pre/presentation/cli*.py",
            "src/b3_selic_pre/application/cli_services.py",
        ),
        ("tests/test_cli*.py", "tests/test_*_cli.py"),
    ),
    (
        (
            "src/b3_selic_pre/presentation/mcp/**/*.py",
            "src/b3_selic_pre/application/mcp_*.py",
        ),
        ("tests/test_mcp_*.py", "tests/test_*_mcp.py"),
    ),
    (
        (
            "src/b3_selic_pre/application/analyze/**/*.py",
        ),
        (
            "tests/test_novo_resumo.py",
            "tests/test_evolucao_resumo.py",
            "tests/test_feature_summary.py",
            "tests/test_tesouro_analise*.py",
        ),
    ),
    (
        (
            "src/b3_selic_pre/application/errors.py",
        ),
        (
            "tests/test_application_errors.py",
            "tests/test_communication_errors.py",
        ),
    ),
    (
        (
            "src/b3_selic_pre/presentation/view_model.py",
        ),
        ("tests/test_view_model.py", "tests/test_tabs_headless.py"),
    ),
    (
        (
            "src/b3_selic_pre/infrastructure/b3_client.py",
            "src/b3_selic_pre/infrastructure/b3_download.py",
            "src/b3_selic_pre/infrastructure/b3_list.py",
            "src/b3_selic_pre/infrastructure/b3_retry.py",
        ),
        ("tests/test_b3_client.py",),
    ),
    (
        (
            "src/b3_selic_pre/infrastructure/disk_cache.py",
            "src/b3_selic_pre/infrastructure/cached_client.py",
            "src/b3_selic_pre/infrastructure/cache_payload.py",
        ),
        (
            "tests/test_disk_cache.py",
            "tests/test_market_infrastructure.py",
        ),
    ),
    (
        ("src/b3_selic_pre/infrastructure/action_lock.py",),
        ("tests/test_action_lock.py",),
    ),
    (
        ("src/b3_selic_pre/infrastructure/release_check.py",),
        ("tests/test_release_check.py",),
    ),
    (
        ("src/b3_selic_pre/infrastructure/links.py",),
        ("tests/test_links.py",),
    ),
)


@dataclass(frozen=True)
class Selection:
    """Result of selecting tests for a set of changed files."""

    mode: str
    files: tuple[str, ...] = ()


def _normalize_path(path: str) -> str:
    normalized = path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _is_documentation(path: str) -> bool:
    return path.endswith(".md") or path.startswith("docs/")


def _is_shared(path: str) -> bool:
    if path in SHARED_EXACT_PATHS:
        return True
    if path.startswith(SHARED_PREFIXES):
        return True
    return fnmatch.fnmatchcase(path, "**/conftest.py")


def _is_test_file(path: str) -> bool:
    if not path.startswith("tests/") or not path.endswith(".py"):
        return False
    return Path(path).name.startswith("test_")


def _expand_test_globs(globs: Iterable[str], root: Path) -> list[str]:
    resolved: list[str] = []
    for pattern in globs:
        matches = sorted(
            path.relative_to(root).as_posix()
            for path in root.glob(pattern)
            if path.is_file()
        )
        if not matches:
            return []
        resolved.extend(matches)
    return resolved


def _selected_for_source(path: str, root: Path) -> list[str] | None:
    matched_groups = [
        test_globs
        for patterns, test_globs in TEST_MAP
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
    ]
    if not matched_groups:
        return None
    tests: list[str] = []
    for test_globs in matched_groups:
        expanded = _expand_test_globs(test_globs, root)
        if not expanded:
            return None
        tests.extend(expanded)
    return tests


def select_tests(
    changed_files: Iterable[str],
    root: Path = PROJECT_ROOT,
) -> Selection:
    """Select tests for changed files, falling back to the full suite safely."""
    files = [_normalize_path(path) for path in changed_files if path.strip()]
    if not files:
        return Selection(MODE_NONE)
    if all(_is_documentation(path) for path in files):
        return Selection(MODE_NONE)

    selected: set[str] = set()
    includes_code_or_tests = False
    for path in files:
        if _is_documentation(path):
            continue
        if _is_shared(path):
            return Selection(MODE_FULL)
        if path.startswith("tests/"):
            if not _is_test_file(path):
                return Selection(MODE_FULL)
            selected.add(path)
            includes_code_or_tests = True
            continue
        if path.startswith("src/"):
            tests = _selected_for_source(path, root)
            if tests is None:
                return Selection(MODE_FULL)
            selected.update(tests)
            includes_code_or_tests = True
            continue
        return Selection(MODE_FULL)

    if includes_code_or_tests:
        for guard_test in GUARD_TESTS:
            if not (root / guard_test).is_file():
                return Selection(MODE_FULL)
            selected.add(guard_test)

    if not selected:
        return Selection(MODE_NONE)
    return Selection(MODE_SELECTED, tuple(sorted(selected)))


def _run_git(args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def changed_files_from_git(
    cwd: Path = PROJECT_ROOT,
    base: str = "origin/main",
) -> list[str] | None:
    """Return changed files vs base, or None when selection is not safe."""
    status = _run_git(["status", "--porcelain"], cwd)
    if status.returncode != 0 or status.stdout.strip():
        return None
    fetch = _run_git(["fetch", "--no-tags", "origin", "main"], cwd)
    if fetch.returncode != 0:
        return None
    verify = _run_git(
        ["rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"],
        cwd,
    )
    if verify.returncode != 0 or not verify.stdout.strip():
        return None
    merge_base = _run_git(["merge-base", base, "HEAD"], cwd)
    if merge_base.returncode != 0 or not merge_base.stdout.strip():
        return None
    diff = _run_git(["diff", "--name-only", f"{base}...HEAD"], cwd)
    if diff.returncode != 0:
        return None
    return [line.strip() for line in diff.stdout.splitlines() if line.strip()]


def build_pytest_command(
    selection: Selection,
    python: str = sys.executable,
) -> list[str] | None:
    """Build the pytest command without global coverage thresholds."""
    if selection.mode == MODE_NONE:
        return None
    command = [python, "-m", "pytest", "--tb=short"]
    if selection.mode == MODE_SELECTED:
        command.extend(selection.files)
    return command


def main(argv: Sequence[str] | None = None) -> int:
    """Run branch test selection and return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the selection without running pytest",
    )
    args = parser.parse_args(argv)

    changed = changed_files_from_git()
    selection = (
        Selection(MODE_FULL) if changed is None else select_tests(changed)
    )

    if args.dry_run:
        print(f"Selection mode: {selection.mode}")
        for path in selection.files:
            print(path)
        return 0

    command = build_pytest_command(selection)
    if command is None:
        print("Documentation-only change: no tests to run.")
        return 0
    if selection.mode == MODE_FULL:
        print("Running full test suite (fail-safe selection).")
    else:
        print(f"Running {len(selection.files)} selected test files.")
    return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
