"""Validate the current VERSION has one dated, correctly ordered CHANGELOG entry."""
from __future__ import annotations
import argparse
import re
from datetime import date
from pathlib import Path

VERSION_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?$")
HEADING_RE = re.compile(r"^## \[(?P<version>[^\]]+)\] - (?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})$")

def validate_release_changelog(version: str, changelog: str) -> str:
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version.strip()):
        raise ValueError('VERSION must contain a valid SemVer version')
    version = version.strip()
    lines = changelog.splitlines()
    unreleased = [index for index, line in enumerate(lines) if line.strip() == "## [Unreleased]"]
    if len(unreleased) != 1:
        raise ValueError('CHANGELOG.md must contain exactly one ## [Unreleased] section')
    headings = [(index, line.strip()) for index, line in enumerate(lines) if line.startswith("## [")]
    matches = [(index, line) for index, line in headings if line.startswith("## [" + version + "]")]
    if len(matches) != 1:
        raise ValueError(f'CHANGELOG.md must contain exactly one heading for VERSION {version}')
    index, line = matches[0]
    parsed = HEADING_RE.fullmatch(line)
    if parsed is None or parsed.group("version") != version:
        raise ValueError(f'CHANGELOG.md heading for {version} must match ## [{version}] - YYYY-MM-DD')
    try:
        date.fromisoformat(parsed.group("date"))
    except ValueError as error:
        raise ValueError('CHANGELOG.md release date must be a real ISO calendar date') from error
    if index <= unreleased[0]:
        raise ValueError('current version heading must appear below ## [Unreleased]')
    later_version_headings = [position for position, _ in headings if unreleased[0] < position < index]
    if later_version_headings:
        raise ValueError('current VERSION heading must be the first versioned section after ## [Unreleased]')
    return line

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo-root', default='.')
    parser.add_argument('--version-file', default='VERSION')
    parser.add_argument('--changelog-file', default='CHANGELOG.md')
    args = parser.parse_args()
    root = Path(args.repo_root).resolve()
    version = (root / args.version_file).read_text(encoding="utf-8").strip()
    changelog = (root / args.changelog_file).read_text(encoding="utf-8")
    heading = validate_release_changelog(version, changelog)
    print("Release changelog validated: " + heading)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
