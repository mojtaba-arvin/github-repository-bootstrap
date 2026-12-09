#!/usr/bin/env python3
"""Verify a Gateway-authenticated repository-admin attestation for template initialization."""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

REQUEST_MARKER = "gateway-request:v1"
RESULT_MARKER = "gateway-result:v1"
USER_RE = re.compile(r"^[A-Za-z0-9-]+$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")


def _json_request(url: str) -> tuple[dict[str, Any] | list[Any], dict[str, str]]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "github-repository-bootstrap",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read(2_000_001).decode("utf-8"))
            if response.headers.get("Link", "").find('rel="next"') >= 0:
                raise ValueError("Gateway comments exceed the bounded one-page verification limit")
            if not isinstance(payload, (dict, list)):
                raise ValueError("GitHub returned an unexpected JSON shape")
            return payload, dict(response.headers.items())
    except (OSError, urllib.error.URLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Unable to verify public Gateway evidence: {type(exc).__name__}") from exc


def _parse_issue_request(issue: dict[str, Any], gateway_repository: str, target_repository: str,
                         actor_login: str, actor_id: int) -> str:
    if "pull_request" in issue or issue.get("state") != "closed":
        raise ValueError("Gateway permission request must be a closed, successful Issue")
    author = issue.get("user") or {}
    if author.get("type") != "User" or author.get("login", "").casefold() != actor_login.casefold():
        raise ValueError("Gateway Issue author does not match the initiating human")
    if type(author.get("id")) is not int or author["id"] != actor_id:
        raise ValueError("Gateway Issue author ID does not match the initiating human")
    body = issue.get("body")
    if not isinstance(body, str) or not body.startswith(REQUEST_MARKER + "\n"):
        raise ValueError("Gateway Issue does not contain a valid v1 request envelope")
    try:
        envelope = json.loads(body.split("\n", 1)[1])
    except json.JSONDecodeError as exc:
        raise ValueError("Gateway Issue request envelope is malformed") from exc
    if (envelope.get("schema_version") != 1 or envelope.get("operation") != "rest.request"
            or envelope.get("target", {}).get("repository", "").casefold() != target_repository.casefold()):
        raise ValueError("Gateway Issue is not the expected permission lookup for this destination")
    request_id = envelope.get("request_id")
    if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("Gateway permission request ID is invalid")
    params = envelope.get("params") or {}
    expected_path = f"/collaborators/{actor_login}/permission"
    if params != {"method": "GET", "path": expected_path}:
        raise ValueError("Gateway Issue does not request the exact actor permission endpoint")
    if issue.get("repository_url", "").rstrip("/").endswith(gateway_repository) is False:
        raise ValueError("Gateway permission Issue belongs to a different repository")
    return request_id


def validate_attestation(
    *,
    gateway_repository: str,
    gateway_repo: dict[str, Any],
    issue: dict[str, Any],
    comments: list[dict[str, Any]],
    policy: dict[str, Any],
    apply_run: dict[str, Any],
    app_user: dict[str, Any],
    target_repo: dict[str, Any],
    target_repository: str,
    default_branch: str,
    current_default_sha: str,
    ref: str,
    workflow_sha: str,
    actor_login: str,
    actor_id: int,
    workflow_actor: str,
    workflow_actor_id: int,
) -> int:
    if not REPOSITORY_RE.fullmatch(gateway_repository) or not REPOSITORY_RE.fullmatch(target_repository):
        raise ValueError("Gateway and target repository identities must be OWNER/REPOSITORY")
    if gateway_repo.get("full_name", "").casefold() != gateway_repository.casefold() or gateway_repo.get("visibility") != "public":
        raise ValueError("Configured Gateway must be the exact verified public repository")
    if target_repo.get("full_name", "").casefold() != target_repository.casefold() or target_repo.get("visibility") != "public":
        raise ValueError("Public Gateway may initialize only the exact verified public target")
    if target_repo.get("fork") is not False:
        raise ValueError("Template initialization is not allowed from a fork")
    if target_repo.get("default_branch") != default_branch or not default_branch:
        raise ValueError("Target default branch changed or is unavailable")
    if current_default_sha != workflow_sha or ref != f"refs/heads/{default_branch}":
        raise ValueError("Workflow must run from the exact current default-branch SHA")
    if type(actor_id) is not int or actor_id <= 0 or not USER_RE.fullmatch(actor_login):
        raise ValueError("Initiating human identity is invalid")
    if type(workflow_actor_id) is not int or workflow_actor_id <= 0:
        raise ValueError("Gateway App dispatcher ID is invalid")
    if policy.get("owner", "").casefold() != gateway_repository.split("/", 1)[0].casefold():
        raise ValueError("Gateway control-plane policy owner does not match its repository")
    trusted = policy.get("trusted_actor_ids")
    if not isinstance(trusted, list) or any(type(value) is not int or value <= 0 for value in trusted):
        raise ValueError("Gateway trusted actor policy is malformed")
    if actor_id not in trusted:
        raise ValueError("Initiating human is not currently trusted by Gateway")

    request_id = _parse_issue_request(issue, gateway_repository, target_repository, actor_login, actor_id)
    matching = []
    for comment in comments:
        body = comment.get("body")
        user = comment.get("user") or {}
        if isinstance(body, str) and body.startswith(RESULT_MARKER) and f"Request: {request_id}" in body:
            if user.get("login") != "github-actions[bot]" or user.get("type") != "Bot":
                raise ValueError("Gateway result comment was not published by GitHub Actions")
            matching.append(body)
    if len(matching) != 1:
        raise ValueError("Gateway permission request must have exactly one correlated result comment")
    body = matching[0]
    app_match = re.search(r"^Gateway App: ([A-Za-z0-9-]+)" + re.escape("[bot]") + r"$", body, re.M)
    run_match = re.search(
        rf"^Workflow run: https://github[.]com/{re.escape(gateway_repository)}/actions/runs/([1-9][0-9]*)$",
        body, re.M,
    )
    if not app_match or not run_match:
        raise ValueError("Gateway result is missing its App identity or exact Apply run attestation")
    if not re.search(rf"^Actor ID: {actor_id}$", body, re.M) or not re.search(r"^Status: ok$", body, re.M):
        raise ValueError("Gateway result does not attest the expected actor and successful status")
    app_slug = app_match.group(1)
    expected_app_login = app_slug + "[bot]"
    if (app_user.get("login") != expected_app_login or type(app_user.get("id")) is not int
            or app_user["id"] != workflow_actor_id or workflow_actor != expected_app_login):
        raise ValueError("Workflow dispatcher is not the exact Gateway App attested by the permission result")

    run_id = int(run_match.group(1))
    if (apply_run.get("id") != run_id or apply_run.get("path") != ".github/workflows/gateway-inbox-apply.yml"
            or apply_run.get("event") != "workflow_dispatch" or apply_run.get("status") != "completed"
            or apply_run.get("conclusion") != "success"):
        raise ValueError("Correlated Gateway Apply run did not complete successfully")

    marker = "JSON result:\n"
    if marker not in body:
        raise ValueError("Gateway result comment is missing its structured result")
    try:
        result = json.loads(body.split(marker, 1)[1])
    except json.JSONDecodeError as exc:
        raise ValueError("Gateway result JSON is malformed") from exc
    data = result.get("data") or {}
    permission_data = data.get("data") or {}
    user = permission_data.get("user") or {}
    if (result.get("status") != "ok" or result.get("request_id") != request_id
            or result.get("repository", "").casefold() != target_repository.casefold()
            or result.get("operation") != "rest.request" or result.get("capability_id") != "GH-003"
            or data.get("method") != "GET"
            or data.get("path") != f"/collaborators/{actor_login}/permission"
            or permission_data.get("permission") != "admin"
            or user.get("login", "").casefold() != actor_login.casefold()
            or type(user.get("id")) is not int or user["id"] != actor_id):
        raise ValueError("Gateway result does not prove admin permission for this actor on this target")
    return actor_id


def verify_from_github(gateway_repository: str, issue_number: int, target_repository: str,
                       default_branch: str, current_default_sha: str, ref: str, workflow_sha: str,
                       actor_login: str, actor_id: int, workflow_actor: str, workflow_actor_id: int) -> int:
    if not REPOSITORY_RE.fullmatch(gateway_repository):
        raise ValueError("gateway_repository must be OWNER/REPOSITORY")
    api = "https://api.github.com"
    gateway_repo, _ = _json_request(f"{api}/repos/{gateway_repository}")
    issue, _ = _json_request(f"{api}/repos/{gateway_repository}/issues/{issue_number}")
    comments, _ = _json_request(f"{api}/repos/{gateway_repository}/issues/{issue_number}/comments?per_page=100")
    policy_url = f"https://raw.githubusercontent.com/{gateway_repository}/{gateway_repo.get('default_branch','main')}/.github/control-plane-policy.json"
    policy_request = urllib.request.Request(policy_url, headers={"User-Agent":"github-repository-bootstrap"})
    try:
        with urllib.request.urlopen(policy_request, timeout=15) as response:
            policy = json.loads(response.read(200_001).decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Unable to read Gateway trusted actor policy: {type(exc).__name__}") from exc
    if not isinstance(comments, list):
        raise ValueError("Gateway comments response is malformed")
    request_id = _parse_issue_request(issue, gateway_repository, target_repository, actor_login, actor_id)
    matching = [x.get("body","") for x in comments if isinstance(x.get("body"),str) and
                x["body"].startswith(RESULT_MARKER) and f"Request: {request_id}" in x["body"]]
    if len(matching) != 1:
        raise ValueError("Gateway permission result comment is not uniquely available")
    app_match = re.search(r"^Gateway App: ([A-Za-z0-9-]+)" + re.escape("[bot]") + r"$", matching[0], re.M)
    run_match = re.search(
        rf"^Workflow run: https://github[.]com/{re.escape(gateway_repository)}/actions/runs/([1-9][0-9]*)$",
        matching[0], re.M,
    )
    if not app_match or not run_match:
        raise ValueError("Gateway result comment lacks the App or Apply-run attestation")
    app_user, _ = _json_request(f"{api}/users/{urllib.parse.quote(app_match.group(1) + '[bot]', safe='')}")
    apply_run, _ = _json_request(f"{api}/repos/{gateway_repository}/actions/runs/{run_match.group(1)}")
    target_repo, _ = _json_request(f"{api}/repos/{target_repository}")
    return validate_attestation(
        gateway_repository=gateway_repository, gateway_repo=gateway_repo, issue=issue, comments=comments,
        policy=policy, apply_run=apply_run, app_user=app_user, target_repo=target_repo,
        target_repository=target_repository, default_branch=default_branch,
        current_default_sha=current_default_sha, ref=ref, workflow_sha=workflow_sha,
        actor_login=actor_login, actor_id=actor_id, workflow_actor=workflow_actor,
        workflow_actor_id=workflow_actor_id,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-repository", required=True)
    parser.add_argument("--permission-issue-number", type=int, required=True)
    parser.add_argument("--target-repository", required=True)
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--current-default-sha", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--workflow-sha", required=True)
    parser.add_argument("--actor-login", required=True)
    parser.add_argument("--actor-id", type=int, required=True)
    parser.add_argument("--workflow-actor", required=True)
    parser.add_argument("--workflow-actor-id", type=int, required=True)
    args = parser.parse_args()
    try:
        actor_id = verify_from_github(
            args.gateway_repository, args.permission_issue_number, args.target_repository,
            args.default_branch, args.current_default_sha, args.ref, args.workflow_sha,
            args.actor_login, args.actor_id, args.workflow_actor, args.workflow_actor_id,
        )
        print(actor_id)
        return 0
    except (ValueError, TypeError) as exc:
        print(f"Gateway initialization attestation rejected: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
