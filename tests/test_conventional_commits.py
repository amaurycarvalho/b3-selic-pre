"""Tests for Conventional Commit parsing and attribution-trailer policy."""

from scripts.conventional_commits import (
    parse_message,
    parse_trailers,
    validate_message,
    validate_trailers,
)


def test_valid_feature_commit() -> None:
    assert validate_message("feat(ui): add holidays tab") == []


def test_invalid_type_is_rejected() -> None:
    errors = validate_message("feature: add holidays tab")

    assert any("unsupported commit type" in error for error in errors)


def test_breaking_change_footer_is_detected() -> None:
    commit = parse_message(
        "feat(api): remove legacy parameter\n\nBREAKING CHANGE: clients must migrate"
    )

    assert commit.breaking is True


def test_human_coauthor_is_allowed() -> None:
    trailers = {"Co-authored-by": ("Maria Silva <maria@example.com>",)}

    assert validate_trailers(trailers) == []


def test_tool_coauthor_is_rejected() -> None:
    trailers = {"Co-authored-by": ("Claude <noreply@anthropic.com>",)}

    errors = validate_trailers(trailers)

    assert any("Assisted-by" in error for error in errors)


def test_bot_coauthor_is_rejected() -> None:
    trailers = {"Co-authored-by": ("github-actions[bot] <actions@github.com>",)}

    errors = validate_trailers(trailers)

    assert any("Assisted-by" in error for error in errors)


def test_assisted_by_is_allowed() -> None:
    trailers = {"Assisted-by": ("opencode",)}

    assert validate_trailers(trailers) == []


def test_release_commit_is_parsed() -> None:
    commit = parse_message("chore(release): v1.3.0")

    assert commit.is_release is True
    assert commit.release_version == "1.3.0"


def test_release_commit_with_github_pull_request_suffix_is_parsed() -> None:
    commit = parse_message("chore(release): v1.3.0 (#42)")

    assert commit.is_release is True
    assert commit.release_version == "1.3.0"


def test_release_please_title_is_parsed() -> None:
    commit = parse_message("chore(main): release b3-selic-pre v1.5.0")

    assert commit.is_release is True
    assert commit.release_version == "1.5.0"
    assert commit.scope == "main"


def test_release_please_title_without_v_and_with_pr_suffix_is_parsed() -> None:
    commit = parse_message("chore(main): release b3-selic-pre 1.5.0 (#42)")

    assert commit.is_release is True
    assert commit.release_version == "1.5.0"


def test_release_please_title_without_component_is_parsed() -> None:
    commit = parse_message("chore(main): release 1.5.0")

    assert commit.is_release is True
    assert commit.release_version == "1.5.0"


def test_release_please_footer_is_validated_as_release_body() -> None:
    body = (
        "This PR was generated with Release Please. See documentation.\n\n"
        "Assisted-by: release-please"
    )

    assert parse_trailers(body) == {"Assisted-by": ("release-please",)}
    assert validate_message(
        f"chore(main): release b3-selic-pre v1.5.0\n\n{body}"
    ) == []


def test_release_please_commit_allows_github_actions_bot_coauthor() -> None:
    message = (
        "chore(main): release b3-selic-pre v1.5.0 (#42)\n\n"
        "This PR was generated with Release Please. See documentation.\n\n"
        "Assisted-by: release-please\n\n"
        "Co-authored-by: github-actions[bot] "
        "<41898282+github-actions[bot]@users.noreply.github.com>"
    )

    assert validate_message(message) == []


def test_chore_title_without_release_version_is_not_release() -> None:
    commit = parse_message("chore(main): release documentation")

    assert commit.is_release is False


def test_release_commit_allows_github_actions_bot_coauthor() -> None:
    message = (
        "chore(release): v1.3.0 (#42)\n\n"
        "Release v1.3.0\n\n"
        "Assisted-by: b3-selic-pre release automation\n\n"
        "Co-authored-by: github-actions[bot] "
        "<41898282+github-actions[bot]@users.noreply.github.com>"
    )

    assert validate_message(message) == []


def test_normal_commit_rejects_github_actions_bot_coauthor() -> None:
    message = (
        "feat: add feature\n\n"
        "Co-authored-by: github-actions[bot] "
        "<41898282+github-actions[bot]@users.noreply.github.com>"
    )

    errors = validate_message(message)

    assert any("Assisted-by" in error for error in errors)


def test_parse_trailers_ignores_examples_outside_footer() -> None:
    body = (
        "Example:\n\n"
        "```text\n"
        "Co-authored-by: OpenCode <noreply@opencode.ai>\n"
        "```\n\n"
        "Assisted-by: opencode"
    )

    assert parse_trailers(body) == {"Assisted-by": ("opencode",)}


def test_parse_trailers_handles_blank_lines_between_footers() -> None:
    body = (
        "Release v1.3.0\n\n"
        "Assisted-by: b3-selic-pre release automation\n\n"
        "Co-authored-by: github-actions[bot] "
        "<41898282+github-actions[bot]@users.noreply.github.com>"
    )

    trailers = parse_trailers(body)

    assert trailers["Assisted-by"] == ("b3-selic-pre release automation",)
    assert trailers["Co-authored-by"] == (
        (
            "github-actions[bot] "
            "<41898282+github-actions[bot]@users.noreply.github.com>"
        ),
    )
