#!/usr/bin/env python3
"""Remove newly-created branch refs rejected by the repository's branch policy.

GitHub personal-account repositories cannot enforce branch_name_pattern metadata
rulesets. This create-event guard is therefore post-create cleanup, not a
pre-receive rejection. It resolves the consumer's local validator before using
Bootstrap's own default policy and never deletes a ref when policy loading fails.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from branch_name_policy import BranchNamePolicy, BranchPolicyError, load_branch_name_policy  # noqa: E402

API = "https://api.github.com"


def valid_branch_name(name: str, repository_root: str | Path | None = None) -> bool:
    """Compatibility wrapper using the active repository policy."""
    return load_branch_name_policy(repository_root).accepts(name)


def github_request(method: str, path: str, repository: str, token: str) -> Any:
    request = urllib.request.Request(
        f"{API}/repos/{repository}/{path}",
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "bootstrap-branch-name-enforcement",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read()
    return json.loads(payload) if payload else None


def enforce_created_ref(
    event: dict[str, Any],
    repository: str,
    token: str,
    request_fn: Callable[[str, str, str, str], Any] = github_request,
    *,
    policy: BranchNamePolicy | None = None,
    repository_root: str | Path | None = None,
) -> int:
    if event.get("ref_type") != "branch":
        print("Ignored non-branch create event.")
        return 0

    branch = event.get("ref")
    repo_info = event.get("repository")
    default_branch = repo_info.get("default_branch") if isinstance(repo_info, dict) else None
    if not isinstance(branch, str) or not branch:
        print("Create event did not contain a branch name; failing closed.", file=sys.stderr)
        return 2
    if not isinstance(default_branch, str) or not default_branch:
        print("Create event did not contain the repository default branch; failing closed.", file=sys.stderr)
        return 2
    try:
        active_policy = policy or load_branch_name_policy(repository_root or ROOT)
        accepted = active_policy.accepts(branch)
    except BranchPolicyError as exc:
        print(
            f"Could not safely load the target branch policy; refusing to delete "
            f"{branch!r}: {exc}",
            file=sys.stderr,
        )
        return 2

    if branch == default_branch:
        if accepted:
            print(f"Accepted repository default branch under {active_policy.source}: {branch}")
            return 0
        print(
            f"Repository default branch {branch!r} is rejected by {active_policy.source}; "
            "refusing to delete the default branch.",
            file=sys.stderr,
        )
        return 2

    if accepted:
        print(f"Accepted branch under {active_policy.source}: {branch}")
        return 0

    encoded = urllib.parse.quote(branch, safe="/")
    ref_path = f"git/refs/heads/{encoded}"
    try:
        request_fn("DELETE", ref_path, repository, token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise

    try:
        request_fn("GET", ref_path.replace("git/refs/", "git/ref/"), repository, token)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print(
                f"Policy violation: deleted branch rejected by "
                f"{active_policy.source}: {branch!r}.",
                file=sys.stderr,
            )
            return 1
        raise

    print(
        f"Deletion verification failed; rejected branch still exists: {branch!r}.",
        file=sys.stderr,
    )
    return 2


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not repository or not token or not event_path:
        print("GITHUB_REPOSITORY, GITHUB_TOKEN, and GITHUB_EVENT_PATH are required.", file=sys.stderr)
        return 2
    try:
        with open(event_path, encoding="utf-8") as handle:
            event = json.load(handle)
        return enforce_created_ref(event, repository, token)
    except (OSError, ValueError, urllib.error.URLError, TimeoutError) as exc:
        print(f"Branch-name enforcement failed closed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
