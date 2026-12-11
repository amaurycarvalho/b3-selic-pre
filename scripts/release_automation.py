"""Automated release preparation, changelog generation, and release notes."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from scripts.conventional_commits import ConventionalCommit, parse_message

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
PYPROJECT = ROOT / "pyproject.toml"
INIT = ROOT / "src" / "b3_selic_pre" / "__init__.py"
SPEC = ROOT / "b3-selic-pre.spec"
DEFAULT_REPOSITORY = "amaurycarvalho/b3-selic-pre"

CHANGELOG_HEADER = """# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

"""

SECTION_BY_TYPE = {
    "feat": "Added",
    "fix": "Fixed",
    "perf": "Changed",
    "refactor": "Changed",
    "revert": "Changed",
    "build": "Changed",
    "ci": "Changed",
    "docs": "Changed",
    "style": "Changed",
    "test": "Changed",
    "chore": "Changed",
}
SECTION_ORDER = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")


class ReleaseError(RuntimeError):
    """Raised when release automation cannot continue safely."""


@dataclass(frozen=True)
class ReleaseCommit:
    """A commit selected for the next release."""

    sha: str
    message: ConventionalCommit


def _run(
    args: list[str],
    *,
    check: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        args,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ReleaseError(f"command failed: {' '.join(args)}\n{detail}")
    return result


def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return _run(["git", *args], check=check)


def _git_output(*args: str) -> str:
    return _git(*args).stdout.strip()


def repository_url() -> str:
    """Return the GitHub repository URL."""
    github_repository = os.environ.get("GITHUB_REPOSITORY")
    if github_repository:
        server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
        return f"{server}/{github_repository}"

    remote = _git("remote", "get-url", "origin", check=False)
    if remote.returncode == 0 and remote.stdout.strip():
        url = remote.stdout.strip()
        ssh = re.match(r"^git@([^:]+):(.+?)(?:\.git)?$", url)
        if ssh:
            return f"https://{ssh.group(1)}/{ssh.group(2)}"
        if url.startswith("git@"):
            return url
        return re.sub(r"\.git$", "", url.rstrip("/"))
    return f"https://github.com/{DEFAULT_REPOSITORY}"


def latest_tag() -> str | None:
    """Return the latest reachable semver tag, if any."""
    result = _git(
        "describe",
        "--tags",
        "--abbrev=0",
        "--match",
        "v[0-9]*",
        "HEAD",
        check=False,
    )
    tag = result.stdout.strip()
    return tag or None


def tag_exists(tag: str) -> bool:
    """Return whether a tag exists locally."""
    return _git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}", check=False).returncode == 0


def _parse_version(value: str) -> tuple[int, int, int]:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        raise ReleaseError(f"invalid semver version: {value!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def current_pyproject_version() -> str:
    """Read the current version from pyproject.toml."""
    text = PYPROJECT.read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
    if not match:
        raise ReleaseError("could not find version in pyproject.toml")
    return match.group(1)


def bump_version(version: str, part: str) -> str:
    """Return the next semantic version."""
    major, minor, patch = _parse_version(version)
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ReleaseError(f"unknown version part: {part!r}")


def _commits_from_git(since_tag: str | None) -> list[ReleaseCommit]:
    range_spec = f"{since_tag}..HEAD" if since_tag else "HEAD"
    result = _run(["git", "log", "--format=%H%x1f%s%x1f%b%x1e", range_spec])
    commits: list[ReleaseCommit] = []
    for record in result.stdout.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        fields = record.split("\x1f", 2)
        if len(fields) != 3:
            continue
        sha, subject, body = fields
        if subject.startswith("Merge "):
            continue
        message = parse_message(f"{subject}\n\n{body}" if body.strip() else subject)
        if message.is_release:
            continue
        if not message.is_conventional:
            raise ReleaseError(
                f"commit {sha[:7]} is not a Conventional Commit: {subject!r}"
            )
        commits.append(ReleaseCommit(sha=sha, message=message))
    return commits


def determine_bump(commits: list[ReleaseCommit]) -> str | None:
    """Determine the semantic version bump for a list of commits."""
    if not commits:
        return None
    if any(commit.message.breaking for commit in commits):
        return "major"
    if any(commit.message.type == "feat" for commit in commits):
        return "minor"
    return "patch"


def next_version(commits: list[ReleaseCommit]) -> str | None:
    """Return the next version derived from the latest tag and commits."""
    tag = latest_tag()
    base_version = tag[1:] if tag else current_pyproject_version()
    part = determine_bump(commits)
    if part is None:
        return None
    return bump_version(base_version, part)


def _entry(commit: ReleaseCommit, repo_url: str) -> str:
    message = commit.message
    prefix = f"**{message.scope}:** " if message.scope else ""
    breaking = "**BREAKING:** " if message.breaking else ""
    link = f"([{commit.sha[:7]}]({repo_url}/commit/{commit.sha}))"
    return f"- {breaking}{prefix}{message.description} {link}"


def render_release_section(
    version: str,
    release_date: str,
    commits: list[ReleaseCommit],
    repo_url: str,
) -> str:
    """Render a Keep a Changelog release section."""
    sections: dict[str, list[str]] = {}
    for commit in reversed(commits):
        section = SECTION_BY_TYPE.get(commit.message.type or "chore", "Changed")
        sections.setdefault(section, []).append(_entry(commit, repo_url))

    lines = [f"## [{version}] - {release_date}", ""]
    for section in SECTION_ORDER:
        entries = sections.get(section)
        if not entries:
            continue
        lines.extend([f"### {section}", "", *entries, ""])
    return "\n".join(lines).rstrip() + "\n"


def upsert_changelog(text: str, version: str, section: str, repo_url: str) -> str:
    """Insert or replace a release section and refresh compare links."""
    existing = re.compile(
        rf"(?ms)^## \[{re.escape(version)}\][^\n]*\n.*?(?=^## \[|\Z)"
    )
    text = existing.sub("", text).rstrip() + "\n"

    unreleased = re.search(r"(?m)^## \[Unreleased\][^\n]*\n", text)
    if unreleased:
        next_heading = re.search(r"(?m)^## \[", text[unreleased.end() :])
        insert_at = unreleased.end() + next_heading.start() if next_heading else len(text)
    else:
        first_heading = re.search(r"(?m)^## \[", text)
        insert_at = first_heading.start() if first_heading else len(text)

    before = text[:insert_at].rstrip()
    after = text[insert_at:].lstrip()
    pieces = [before, "", section.rstrip()]
    if after:
        pieces.extend(["", after])
    text = "\n".join(pieces).rstrip() + "\n"

    text = re.sub(
        rf"(?m)^\[(?:Unreleased|{re.escape(version)})\]: .*\n?",
        "",
        text,
    ).rstrip()
    links = (
        f"[Unreleased]: {repo_url}/compare/v{version}...HEAD\n"
        f"[{version}]: {repo_url}/releases/tag/v{version}"
    )
    archive_line = "See [CHANGELOG Archive](CHANGELOG-ARCHIVE.md) for older releases."
    if archive_line in text:
        text = text.replace(archive_line, f"{links}\n\n{archive_line}")
    else:
        text = f"{text}\n\n{links}"
    return re.sub(r"\n{3,}", "\n\n", text).rstrip() + "\n"


def replace_pyproject_version(text: str, version: str) -> str:
    """Replace the project version in pyproject.toml."""
    return re.sub(
        r'(?m)^version\s*=\s*"[^"]+"',
        f'version = "{version}"',
        text,
        count=1,
    )


def replace_init_version(text: str, version: str, release_date: str) -> str:
    """Replace __version__ and __release_date__ in the package initializer."""
    text = re.sub(
        r'(?m)^__version__\s*=\s*"[^"]+"',
        f'__version__ = "{version}"',
        text,
        count=1,
    )
    return re.sub(
        r'(?m)^__release_date__\s*=\s*"[^"]+"',
        f'__release_date__ = "{release_date}"',
        text,
        count=1,
    )


def replace_spec_version(text: str, version: str) -> str:
    """Replace macOS bundle versions in the PyInstaller spec."""
    text = re.sub(
        r"('CFBundleShortVersionString':\s*)'[^']+'",
        rf"\1'{version}'",
        text,
        count=1,
    )
    return re.sub(
        r"('CFBundleVersion':\s*)'[^']+'",
        rf"\1'{version}'",
        text,
        count=1,
    )


def update_version_files(version: str, release_date: str) -> list[Path]:
    """Update every checked-in version reference."""
    replacements = (
        (PYPROJECT, lambda text: replace_pyproject_version(text, version)),
        (INIT, lambda text: replace_init_version(text, version, release_date)),
        (SPEC, lambda text: replace_spec_version(text, version)),
    )
    changed: list[Path] = []
    for path, replace in replacements:
        original = path.read_text(encoding="utf-8")
        updated = replace(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            changed.append(path)
    return changed


def update_changelog(version: str, section: str, repo_url: str) -> Path:
    """Update CHANGELOG.md with a new release section."""
    text = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.exists() else CHANGELOG_HEADER
    CHANGELOG.write_text(upsert_changelog(text, version, section, repo_url), encoding="utf-8")
    return CHANGELOG


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def _emit_outputs(outputs: dict[str, str]) -> None:
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as handle:
            handle.writelines(f"{key}={value}\n" for key, value in outputs.items())
    print(json.dumps(outputs, ensure_ascii=False))


def _head_commit() -> tuple[str, ConventionalCommit]:
    result = _run(["git", "log", "-1", "--format=%H%x1f%s%x1f%b"])
    fields = result.stdout.strip("\n").split("\x1f", 2)
    if len(fields) != 3:
        raise ReleaseError("could not read HEAD commit")
    sha, subject, body = fields
    return sha, parse_message(f"{subject}\n\n{body}" if body.strip() else subject)


def detect() -> dict[str, str]:
    """Detect whether HEAD is a release commit or has pending release work."""
    sha, head = _head_commit()
    if head.is_release:
        version = head.release_version or ""
        tag = f"v{version}"
        return {
            "sha": sha,
            "is_release": "true",
            "tag_exists": str(tag_exists(tag)).lower(),
            "version": version,
            "tag": tag,
            "has_pending": "false",
            "next_version": "",
        }

    commits = _commits_from_git(latest_tag())
    version = next_version(commits)
    return {
        "sha": sha,
        "is_release": "false",
        "tag_exists": "false",
        "version": "",
        "tag": "",
        "has_pending": str(bool(commits)).lower(),
        "next_version": version or "",
    }


def _pr_body(version: str, section: str) -> str:
    return (
        f"## Release v{version}\n\n"
        f"{section}\n"
        "---\n\n"
        "Assisted-by: b3-selic-pre release automation\n"
    )


def _gh_json(args: list[str]) -> list[dict[str, object]]:
    result = _run(["gh", *args])
    return json.loads(result.stdout or "[]")


def _create_or_update_pr(branch: str, base: str, version: str, body: str) -> dict[str, object]:
    title = f"chore(release): v{version}"
    pulls = _gh_json(
        [
            "pr",
            "list",
            "--head",
            branch,
            "--base",
            base,
            "--state",
            "open",
            "--json",
            "number,url",
        ]
    )
    if pulls:
        number = str(pulls[0]["number"])
        _run(["gh", "pr", "edit", number, "--title", title, "--body", body])
        return {"number": number, "url": str(pulls[0]["url"])}

    _run(
        [
            "gh",
            "pr",
            "create",
            "--base",
            base,
            "--head",
            branch,
            "--title",
            title,
            "--body",
            body,
        ]
    )
    created = _gh_json(["pr", "view", "--json", "number,url"])
    pull = created[0] if isinstance(created, list) else created
    return {"number": str(pull.get("number", "")), "url": str(pull.get("url", ""))}


def _enable_auto_merge(number: str) -> bool:
    if not os.environ.get("RELEASE_TOKEN"):
        return False
    result = _run(
        ["gh", "pr", "merge", number, "--auto", "--squash", "--delete-branch"],
        check=False,
    )
    if result.returncode != 0:
        print(
            f"WARNING: could not enable auto-merge for PR {number}: "
            f"{(result.stderr or result.stdout).strip()}",
            file=sys.stderr,
        )
        return False
    return True


def prepare(
    *,
    base: str = "main",
    branch: str = "chore/release",
    auto_merge: bool = False,
    dry_run: bool = False,
    release_date: str | None = None,
) -> dict[str, str]:
    """Create or update the release pull request."""
    dirty = _git("status", "--porcelain").stdout.strip()
    if dirty and not dry_run:
        raise ReleaseError("working tree is dirty; commit or stash changes first")

    commits = _commits_from_git(latest_tag())
    version = next_version(commits)
    if version is None:
        print("No releasable commits since the latest tag.")
        return {"release_pr": "false", "version": "", "branch": ""}

    tag = f"v{version}"
    if tag_exists(tag):
        raise ReleaseError(f"tag {tag} already exists")

    date = release_date or _today()
    repo_url = repository_url()
    section = render_release_section(version, date, commits, repo_url)

    if dry_run:
        print(section)
        return {"release_pr": "false", "version": version, "branch": branch, "dry_run": "true"}

    base_ref = f"origin/{base}"
    if _git("rev-parse", "--verify", "--quiet", base_ref, check=False).returncode != 0:
        base_ref = base
    _git("switch", "-C", branch, base_ref)

    changed = update_version_files(version, date)
    changed.append(update_changelog(version, section, repo_url))
    _git("add", *[str(path.relative_to(ROOT)) for path in changed])
    _git(
        "commit",
        "-m",
        f"chore(release): v{version}",
        "-m",
        f"Release v{version}\n\nAssisted-by: b3-selic-pre release automation",
    )
    _git("push", "--force", "origin", f"HEAD:refs/heads/{branch}")

    body = _pr_body(version, section)
    pull = _create_or_update_pr(branch, base, version, body)
    number = str(pull.get("number", ""))
    merged = _enable_auto_merge(number) if auto_merge and number else False

    return {
        "release_pr": "true",
        "version": version,
        "tag": tag,
        "branch": branch,
        "pr_number": number,
        "pr_url": str(pull.get("url", "")),
        "auto_merge": str(merged).lower(),
    }


def _changelog_section(version: str) -> str | None:
    if not CHANGELOG.exists():
        return None
    text = CHANGELOG.read_text(encoding="utf-8")
    match = re.search(
        rf"(?ms)^## \[{re.escape(version)}\][^\n]*\n.*?(?=^## \[|\Z)",
        text,
    )
    return match.group(0).strip() if match else None


def notes(version: str, output: str | None) -> str:
    """Extract release notes from CHANGELOG.md."""
    section = _changelog_section(version) or f"Release v{version}"
    if output:
        Path(output).write_text(section + "\n", encoding="utf-8")
    else:
        print(section)
    return section


def main(argv: list[str] | None = None) -> int:
    """Run the release automation CLI."""
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    detect_parser = subparsers.add_parser("detect", help="detect release commit or pending work")
    detect_parser.set_defaults(command="detect")

    prepare_parser = subparsers.add_parser("prepare", help="create or update the release PR")
    prepare_parser.add_argument("--base", default="main")
    prepare_parser.add_argument("--branch", default="chore/release")
    prepare_parser.add_argument("--auto-merge", action="store_true")
    prepare_parser.add_argument("--dry-run", action="store_true")
    prepare_parser.add_argument("--date", dest="release_date")

    notes_parser = subparsers.add_parser("notes", help="extract release notes")
    notes_parser.add_argument("--version", required=True)
    notes_parser.add_argument("--output")

    args = parser.parse_args(argv)
    try:
        if args.command == "detect":
            _emit_outputs(detect())
        elif args.command == "prepare":
            _emit_outputs(
                prepare(
                    base=args.base,
                    branch=args.branch,
                    auto_merge=args.auto_merge,
                    dry_run=args.dry_run,
                    release_date=args.release_date,
                )
            )
        elif args.command == "notes":
            notes(args.version, args.output)
    except ReleaseError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
