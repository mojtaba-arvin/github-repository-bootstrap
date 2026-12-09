#!/usr/bin/env python3
"""Require owner-authored or owner-dispatched, synchronized Task-v1 actor allowlist changes."""
from __future__ import annotations

import base64
import importlib.util
import binascii
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

POLICY_PATH = ".github/agent-policy.json"
MANIFEST_PATH = "bootstrap-manifest.json"
INITIALIZER_WORKFLOW = ".github/workflows/initialize-template.yml"
API = "https://api.github.com"
BOT_LOGIN = "github-actions[bot]"
BOT_RUN_MARKER = re.compile(r"<!--\s*bootstrap-initialization-run-id:([1-9][0-9]*)\s+permission-issue:([1-9][0-9]*)\s+dispatch-issue:([1-9][0-9]*)\s+request-id:([A-Za-z0-9][A-Za-z0-9._:-]{7,127})\s+actor-login:([A-Za-z0-9-]+)\s+actor-id:([1-9][0-9]*)\s*-->")


def validate_actor_transition(
    base_policy: dict[str, Any],
    head_policy: dict[str, Any],
    base_manifest: dict[str, Any],
    head_manifest: dict[str, Any],
    changed_paths: set[str],
    author_association: str | None,
    bot_authorized: bool = False,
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
    if author_association != "OWNER" and not bot_authorized:
        raise ValueError("only a verified repository OWNER or Gateway-attested initialization bot may change trusted actors")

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


def validate_bot_initialization(
    *,
    author_login: str,
    body: str,
    run: dict[str, Any],
    repository: str,
    owner: dict[str, Any],
    base_ref: str,
    base_sha: str,
    gateway_repository: str,
) -> bool:
    """Accept the Actions bot only when the exact Gateway dispatch and admin proof validate."""
    if not isinstance(run, dict) or not isinstance(owner, dict):
        raise ValueError("attested workflow run or repository owner metadata is malformed")
    if author_login != BOT_LOGIN:
        raise ValueError("PR author is neither the repository owner nor the GitHub Actions bot")
    marker = BOT_RUN_MARKER.search(body or "")
    if not marker:
        raise ValueError("bot initialization PR is missing its Gateway attestation marker")
    run_id = int(marker.group(1))
    permission_issue_number = int(marker.group(2))
    dispatch_issue_number = int(marker.group(3))
    workflow_request_id = marker.group(4)
    actor_login = marker.group(5)
    actor_id = int(marker.group(6))
    if owner.get("type") not in {"User", "Organization"} or type(owner.get("id")) is not int:
        raise ValueError("destination repository owner metadata is malformed")
    if run.get("id") != run_id or run.get("event") != "workflow_dispatch":
        raise ValueError("attested run is not the matching workflow_dispatch execution")
    run_path = run.get("path")
    if not isinstance(run_path, str) or run_path.split("@", 1)[0] != INITIALIZER_WORKFLOW:
        raise ValueError("attested run did not execute the destination initialization workflow")
    actor = run.get("actor")
    if not isinstance(actor, dict) or type(actor.get("id")) is not int or not isinstance(actor.get("login"), str):
        raise ValueError("attested workflow run has no valid Gateway App actor")
    run_repository = run.get("repository")
    run_repository_name = run_repository.get("full_name") if isinstance(run_repository, dict) else None
    if not isinstance(run_repository_name, str) or run_repository_name.casefold() != repository.casefold():
        raise ValueError("attested workflow run belongs to a different repository")
    if run.get("head_branch") != base_ref or run.get("head_sha") != base_sha:
        raise ValueError("attested workflow run does not match the PR's exact base branch and SHA")
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise ValueError("attested initialization workflow has not completed successfully")
    spec = importlib.util.spec_from_file_location(
        "gateway_attestation", Path(__file__).parent / "github-repository-bootstrap/gateway_attestation.py"
    )
    if spec is None or spec.loader is None:
        raise ValueError("Gateway attestation validator is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify_from_github(
        gateway_repository=gateway_repository,
        permission_issue_number=permission_issue_number,
        dispatch_issue_number=dispatch_issue_number,
        target_repository=repository,
        default_branch=base_ref,
        current_default_sha=base_sha,
        ref=f"refs/heads/{base_ref}",
        workflow_sha=base_sha,
        workflow_request_id=workflow_request_id,
        workflow_run_id=run_id,
        workflow_run_branch=run.get("head_branch", ""),
        actor_login=actor_login,
        actor_id=actor_id,
        workflow_actor=actor["login"],
        workflow_actor_id=actor["id"],
    )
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


def wait_for_workflow_run(repository: str, run_id: int, token: str) -> dict[str, Any]:
    for attempt in range(30):
        run = api_get(f"repos/{repository}/actions/runs/{run_id}", token)
        if isinstance(run, dict) and run.get("status") == "completed":
            return run
        if attempt < 29:
            time.sleep(2)
    raise ValueError("owner-dispatched initialization run did not complete within 60 seconds")


def fetch_file_json(repository: str, path: str, ref: str, token: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"ref": ref})
    encoded_path = urllib.parse.quote(path, safe="/")
    payload = api_get(f"repos/{repository}/contents/{encoded_path}?{query}", token)
    if not isinstance(payload, dict) or payload.get("type") != "file" or payload.get("encoding") != "base64":
        raise ValueError(f"GitHub did not return a readable file for {path}")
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
        actor_lists_changed = (
            base_policy.get("trusted_actor_ids") != head_policy.get("trusted_actor_ids")
            or base_manifest.get("identity", {}).get("trusted_actor_ids")
            != head_manifest.get("identity", {}).get("trusted_actor_ids")
        )
        if not actor_lists_changed:
            print("No Task-v1 actor allowlist values changed.")
            return 0

        bot_authorized = False
        author = pr.get("user", {}).get("login", "")
        author_association = pr.get("author_association")
        if author_association != "OWNER":
            body = pr.get("body") or ""
            marker = BOT_RUN_MARKER.search(body)
            if author != BOT_LOGIN or not marker:
                raise ValueError("trusted actor changes require a repository OWNER-authored PR")
            run_id = int(marker.group(1))
            gateway_repository = head_manifest.get("gateway", {}).get("repository")
            if not isinstance(gateway_repository, str):
                raise ValueError("updated manifest does not identify its Gateway repository")
            repository_data = api_get(f"repos/{repository}", token)
            run = wait_for_workflow_run(repository, run_id, token)
            bot_authorized = validate_bot_initialization(
                author_login=author,
                body=body,
                run=run,
                repository=repository,
                owner=repository_data.get("owner", {}),
                base_ref=base.get("ref", ""),
                base_sha=base_sha,
                gateway_repository=gateway_repository,
            )

        changed_actor_policy = validate_actor_transition(
            base_policy,
            head_policy,
            base_manifest,
            head_manifest,
            changed,
            author_association,
            bot_authorized,
        )
        if changed_actor_policy:
            print("Verified synchronized Task-v1 actor allowlist change from an authorized owner path.")
        else:
            print("No Task-v1 actor allowlist values changed.")
        return 0
    except (KeyError, OSError, ValueError, TypeError, urllib.error.URLError) as exc:
        print(f"Trusted actor policy validation failed closed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
