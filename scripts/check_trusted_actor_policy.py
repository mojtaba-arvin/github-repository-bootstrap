#!/usr/bin/env python3
"""Require admin-authored, synchronized policy/manifest changes for Task-v1 actor allowlists."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

POLICY_PATH = ".github/agent-policy.json"
MANIFEST_PATH = "bootstrap-manifest.json"
API = "https://api.github.com"


def validate_actor_transition(
    base_policy: dict[str, Any],
    head_policy: dict[str, Any],
    base_manifest: dict[str, Any],
    head_manifest: dict[str, Any],
    changed_paths: set[str],
    author_permission: str | None,
) -> bool:
    """Validate an actor-list transition; return False when no actor list changed."""
    base_policy_ids = base_policy.get("trusted_actor_ids")
    head_policy_ids = head_policy.get("trusted_actor_ids")
    base_manifest_ids = base_manifest.get("identity", {}).get("trusted_actor_ids")
    head_manifest_ids = head_manifest.get("identity", {}).get("trusted_actor_ids")

    if base_policy_ids == head_policy_ids and base_manifest_ids == head_manifest_ids:
        return False

    required_paths = {POLICY_PATH, MANIFEST_PATH}
    if not required_paths.issubset(changed_paths):
        raise ValueError("trusted actor changes must update agent-policy.json and bootstrap-manifest.json together")
    if author_permission != "admin":
        raise ValueError("only a repository admin may author a trusted actor allowlist change")

    for label, actor_ids in (
        ("base policy", base_policy_ids),
        ("head policy", head_policy_ids),
        ("base manifest", base_manifest_ids),
        ("head manifest", head_manifest_ids),
    ):
        if not isinstance(actor_ids, list) or any(type(value) is not int or value <= 0 for value in actor_ids):
            raise ValueError(f"{label} trusted actor IDs must be positive numeric user IDs")
        if len(actor_ids) != len(set(actor_ids)):
            raise ValueError(f"{label} trusted actor IDs must be unique")

    if base_policy_ids != base_manifest_ids:
        raise ValueError("base policy and manifest trusted actor allowlists are inconsistent")
    if head_policy_ids != head_manifest_ids:
        raise ValueError("updated policy and manifest trusted actor allowlists must match")
    return True


def api_get(endpoint: str, token: str) -> Any:
    request = urllib.request.Request(
        f"{API}/{endpoint.lstrip('/')}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def fetch_file_json(repository: str, path: str, ref: str, token: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"ref": ref})
    encoded_path = urllib.parse.quote(path, safe="/")
    payload = api_get(f"repos/{repository}/contents/{encoded_path}?{query}", token)
    if not isinstance(payload, dict) or payload.get("type") != "file" or payload.get("encoding") != "base64":
        raise ValueError(f"GitHub did not return a readable file for {path}")
    import base64
    import binascii
    try:
        document = json.loads(base64.b64decode(payload["content"], validate=False))
    except (KeyError, binascii.Error, ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"GitHub returned invalid JSON for {path}") from exc
    if not isinstance(document, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return document


def changed_file_paths(repository: str, number: int, token: str) -> set[str]:
    result: set[str] = set()
    page = 1
    while True:
        query = urllib.parse.urlencode({"per_page": 100, "page": page})
        payload = api_get(f"repos/{repository}/pulls/{number}/files?{query}", token)
        if not isinstance(payload, list):
            raise ValueError("GitHub returned an invalid pull-request files response")
        if not payload:
            return result
        for item in payload:
            if not isinstance(item, dict) or not isinstance(item.get("filename"), str):
                raise ValueError("GitHub returned a malformed pull-request file entry")
            result.add(item["filename"])
        if len(payload) < 100:
            return result
        page += 1
        if page > 100:
            raise ValueError("pull-request file pagination exceeded 100 pages; failing closed")


def main() -> int:
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        repository = os.environ["GITHUB_REPOSITORY"]
        token = os.environ["GITHUB_TOKEN"]
        pr = event["pull_request"]
        number = pr["number"]
        author = pr["user"]["login"]
        head = pr["head"]
        base = pr["base"]
        head_repo = head["repo"]["full_name"]
        head_sha = head["sha"]
        base_sha = base["sha"]

        changed = changed_file_paths(repository, number, token)
        relevant = {POLICY_PATH, MANIFEST_PATH}
        if not (changed & relevant):
            print("No Task-v1 actor allowlist files changed.")
            return 0

        base_policy = fetch_file_json(repository, POLICY_PATH, base_sha, token)
        head_policy = fetch_file_json(head_repo, POLICY_PATH, head_sha, token)
        base_manifest = fetch_file_json(repository, MANIFEST_PATH, base_sha, token)
        head_manifest = fetch_file_json(head_repo, MANIFEST_PATH, head_sha, token)
        permission_payload = api_get(
            f"repos/{repository}/collaborators/{urllib.parse.quote(author, safe='')}/permission",
            token,
        )
        permission = permission_payload.get("permission") if isinstance(permission_payload, dict) else None

        changed_actor_policy = validate_actor_transition(
            base_policy, head_policy, base_manifest, head_manifest, changed, permission
        )
        if changed_actor_policy:
            print(f"Verified synchronized Task-v1 actor allowlist change authored by repository admin {author}.")
        else:
            print("No Task-v1 actor allowlist values changed.")
        return 0
    except (KeyError, OSError, ValueError, TypeError, urllib.error.URLError) as exc:
        print(f"Trusted actor policy validation failed closed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
