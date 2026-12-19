"""Testes de regressão do workflow de CI."""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"

RELEASE_PR_CLAUSES = (
    "github.event_name == 'pull_request'",
    "github.event.pull_request.user.login == 'b3-selic-pre-release[bot]'",
    "github.event.pull_request.user.type == 'Bot'",
    "github.event.pull_request.head.repo.full_name == github.repository",
    "startsWith(github.event.pull_request.head.ref, 'release-please--')",
)


def _job_block(name: str) -> str:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(
        index
        for index, line in enumerate(lines)
        if line == f"  {name}:"
    )
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if re.match(r"^  [A-Za-z0-9_-]+:$", lines[index])
        ),
        len(lines),
    )
    return "\n".join(lines[start:end])


def test_branch_test_uses_selected_test_target_and_full_fetch() -> None:
    block = _job_block("branch-test")

    assert "fetch-depth: 0" in block
    assert "run: make test-ci" in block
    assert "run: make test\n" not in block
    assert 'python-version: ["3.12", "3.13"]' in block
    assert "needs: branch-complexity" in block


def test_branch_lint_and_complexity_remain_unchanged() -> None:
    lint_block = _job_block("branch-lint")
    complexity_block = _job_block("branch-complexity")

    assert "run: make lint" in lint_block
    assert "run: make complexity" in complexity_block
    assert "needs: branch-lint" in complexity_block


def test_quality_gate_keeps_required_job_matrix_and_checks() -> None:
    block = _job_block("quality-gate")

    assert "    if: github.event_name == 'pull_request'" in block
    assert "needs: commit-lint" in block
    assert 'python-version: ["3.12", "3.13"]' in block
    assert "run: make quality-gate" in block
    assert "run: make test" in block
    assert "actions/upload-artifact" in block


def test_quality_gate_release_pr_condition_has_all_clauses() -> None:
    block = _job_block("quality-gate")

    for clause in RELEASE_PR_CLAUSES:
        assert clause in block, clause
    assert "pull_request_target" not in block


def test_release_pr_condition_is_on_steps_not_whole_job() -> None:
    block = _job_block("quality-gate")
    header, _, steps = block.partition("steps:")

    for clause in RELEASE_PR_CLAUSES[1:]:
        assert clause not in header
    assert "if: ${{ !(github.event_name == 'pull_request'" in steps
    assert steps.count("b3-selic-pre-release[bot]") >= 6


def test_release_pr_has_lightweight_skip_confirmation_step() -> None:
    block = _job_block("quality-gate")

    assert "name: Skip quality gate for release-please pull request" in block
    assert (
        "if: ${{ github.event_name == 'pull_request' && "
        "github.event.pull_request.user.login == "
        "'b3-selic-pre-release[bot]'"
    ) in block
    assert "commit-lint remains required" in block
