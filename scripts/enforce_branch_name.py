#!/usr/bin/env python3
"""Read-only post-create detector for the repository's active branch policy.

This workflow is a last-resort detector for branch-creation paths that bypass
pre-tool validation. It never mutates refs. Any branch deletion must be
performed through Gateway GH-005 using the exact ref and observed head SHA.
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
    """Read one Git ref. This helper deliberately refuses all write methods."""
    if method != "GET":
        raise ValueError("Branch-name enforcement is read-only; use Gateway GH-005 for deletion.")
    request = urllib.request.Request(
        f"{API}/repos/{repository}/{path}",
        method="GET",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "bootstrap-branch-name-detector",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read()
    return json.loads(payload) if payload else None


def _write_summary(message: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(message.rstrip() + "\n")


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
    if branch == default_branch:
        print(f"Accepted repository default branch: {branch}")
        return 0

    try:
        active_policy = policy or load_branch_name_policy(repository_root or ROOT)
        accepted = active_policy.accepts(branch)
    except BranchPolicyError as exc:
        print(
            f"Could not safely load the target branch policy for {branch!r}: {exc}. "
            "No ref mutation was attempted.",
            file=sys.stderr,
        )
        return 2

    if accepted:
        print(f"Accepted branch under {active_policy.source}: {branch}")
        return 0

    encoded = urllib.parse.quote(branch, safe="")
    ref_path = f"git/ref/heads/{encoded}"
    try:
        ref = request_fn("GET", ref_path, repository, token)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print(
                f"Rejected branch {branch!r} disappeared before read-back; "
                "no ref mutation was attempted.",
                file=sys.stderr,
            )
            return 2
        raise

    expected_ref = f"refs/heads/{branch}"
    if not isinstance(ref, dict) or ref.get("ref") != expected_ref:
        print(
            f"Could not verify the exact created ref {expected_ref!r}; "
            "no ref mutation was attempted.",
            file=sys.stderr,
        )
        return 2

    obj = ref.get("object")
    head_sha = obj.get("sha") if isinstance(obj, dict) else None
    if (
        not isinstance(head_sha, str)
        or len(head_sha) != 40
        or any(char not in "0123456789abcdef" for char in head_sha)
    ):
        print(
            f"Could not verify a full head SHA for {expected_ref!r}; "
            "no ref mutation was attempted.",
            file=sys.stderr,
        )
        return 2

    message = (
        f"Branch policy violation: {branch!r} is rejected by {active_policy.source}.\n"
        f"Exact ref: {expected_ref}\n"
        f"Observed head SHA: {head_sha}\n"
        "No ref was deleted. If removal is appropriate, use Gateway GH-005 with "
        "this exact ref/SHA after confirming it is neither the default nor a protected ref."
    )
    print(message, file=sys.stderr)
    _write_summary(message)
    return 1


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not repository or not token or not event_path:
        print("GITHUB_REPOSITORY, read-only GITHUB_TOKEN, and GITHUB_EVENT_PATH are required.", file=sys.stderr)
        return 2
    try:
        with open(event_path, encoding="utf-8") as handle:
            event = json.load(handle)
        return enforce_created_ref(event, repository, token)
    except (OSError, ValueError, urllib.error.URLError, TimeoutError) as exc:
        print(f"Branch-name detection failed closed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
