"""Tests for release versioning and changelog rendering."""

from scripts.conventional_commits import parse_message
from scripts.release_automation import (
    ReleaseCommit,
    bump_version,
    determine_bump,
    render_release_section,
    replace_init_version,
    replace_pyproject_version,
    replace_spec_version,
    upsert_changelog,
)

REPO_URL = "https://github.com/amaurycarvalho/b3-selic-pre"


def _commit(sha: str, message: str) -> ReleaseCommit:
    return ReleaseCommit(sha=sha, message=parse_message(message))


def test_bump_version() -> None:
    assert bump_version("1.2.3", "major") == "2.0.0"
    assert bump_version("1.2.3", "minor") == "1.3.0"
    assert bump_version("1.2.3", "patch") == "1.2.4"


def test_determine_bump_prioritizes_breaking_then_feature_then_patch() -> None:
    assert determine_bump([_commit("a" * 40, "feat!: remove api")]) == "major"
    assert determine_bump([_commit("a" * 40, "feat: add api")]) == "minor"
    assert determine_bump([_commit("a" * 40, "fix: correct api")]) == "patch"
    assert determine_bump([]) is None


def test_render_release_section_groups_types() -> None:
    commits = [
        _commit("a" * 40, "feat(ui): add tab"),
        _commit("b" * 40, "fix: correct load"),
        _commit("c" * 40, "docs: update readme"),
    ]

    section = render_release_section("1.3.0", "2026-12-11", commits, REPO_URL)

    assert "## [1.3.0] - 2026-12-11" in section
    assert "### Added" in section
    assert "**ui:** add tab" in section
    assert "### Fixed" in section
    assert "correct load" in section
    assert "### Changed" in section
    assert "update readme" in section


def test_upsert_changelog_inserts_after_unreleased_and_updates_links() -> None:
    text = "# Changelog\n\n## [Unreleased]\n\n## [1.2.0] - 2026-10-30\n\n### Added\n\n- old\n"
    section = "## [1.3.0] - 2026-12-11\n\n### Added\n\n- new\n"

    updated = upsert_changelog(text, "1.3.0", section, REPO_URL)

    assert updated.index("## [Unreleased]") < updated.index("## [1.3.0]")
    assert updated.index("## [1.3.0]") < updated.index("## [1.2.0]")
    assert f"[Unreleased]: {REPO_URL}/compare/v1.3.0...HEAD" in updated
    assert f"[1.3.0]: {REPO_URL}/releases/tag/v1.3.0" in updated


def test_upsert_changelog_is_idempotent() -> None:
    text = "# Changelog\n\n## [Unreleased]\n\n## [1.2.0] - 2026-10-30\n\n- old\n"
    section = "## [1.3.0] - 2026-12-11\n\n### Added\n\n- new\n"

    first = upsert_changelog(text, "1.3.0", section, REPO_URL)
    second = upsert_changelog(first, "1.3.0", section, REPO_URL)

    assert first == second


def test_version_replacements() -> None:
    assert replace_pyproject_version('version = "1.2.0"', "1.3.0") == 'version = "1.3.0"'
    assert replace_init_version(
        '__version__ = "1.2.0"\n__release_date__ = "2026-10-30"',
        "1.3.0",
        "2026-12-11",
    ) == '__version__ = "1.3.0"\n__release_date__ = "2026-12-11"'
    assert (
        replace_spec_version(
            "'CFBundleShortVersionString': '1.2.0',\n"
            "'CFBundleVersion': '1.2.0',",
            "1.3.0",
        )
        == "'CFBundleShortVersionString': '1.3.0',\n"
        "'CFBundleVersion': '1.3.0',"
    )
