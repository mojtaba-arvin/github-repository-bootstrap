#!/usr/bin/env python3
"""Verify a fresh, correlated Gateway permission check and workflow dispatch."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

REQUEST_MARKER = "gateway-request:v1"
RESULT_MARKER = "gateway-result:v1"
USER_RE = re.compile(r"^[A-Za-z0-9-]+$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")
MAX_PERMISSION_AGE_SECONDS = 900


def _json_request(url: str) -> tuple[dict[str, Any] | list[Any], dict[str, str]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "github-repository-bootstrap",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read(2_000_001).decode("utf-8"))
            if response.headers.get("Link", "").find('rel="next"') >= 0:
                raise ValueError("Gateway comments exceed the bounded one-page verification limit")
            if not isinstance(payload, (dict, list)):
                raise ValueError("GitHub returned an unexpected JSON shape")
            return payload, dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        response_headers = exc.headers or {}
        diagnostics = [
            f"http_status={exc.code}",
            f"rate_limit_remaining={response_headers.get('X-RateLimit-Remaining', 'unknown')}",
            f"retry_after={response_headers.get('Retry-After', 'unknown')}",
            f"request_id={response_headers.get('X-GitHub-Request-Id', 'unknown')}",
        ]
        raise ValueError("Unable to verify public Gateway evidence: " + "; ".join(diagnostics)) from exc
    except (OSError, urllib.error.URLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Unable to verify public Gateway evidence: {type(exc).__name__}") from exc


def _issue_author(issue: dict[str, Any], actor_login: str, actor_id: int, expected_state: str | tuple[str, ...]) -> None:
    allowed_states = (expected_state,) if isinstance(expected_state, str) else expected_state
    if "pull_request" in issue or issue.get("state") not in allowed_states:
        expected = " or ".join(allowed_states)
        raise ValueError(f"Gateway source Issue must be {expected}, not a pull request")
    author = issue.get("user") or {}
    if (author.get("type") != "User" or not isinstance(author.get("login"), str)
            or author["login"].casefold() != actor_login.casefold()
            or type(author.get("id")) is not int or author["id"] != actor_id):
        raise ValueError("Gateway Issue author does not match the authenticated human")


def _parse_envelope(issue: dict[str, Any], gateway_repository: str, target_repository: str) -> dict[str, Any]:
    body = issue.get("body")
    if not isinstance(body, str) or not body.startswith(REQUEST_MARKER + "\n"):
        raise ValueError("Gateway Issue does not contain a valid v1 request envelope")
    try:
        envelope = json.loads(body.split("\n", 1)[1])
    except json.JSONDecodeError as exc:
        raise ValueError("Gateway Issue request envelope is malformed") from exc
    if not isinstance(envelope, dict) or envelope.get("schema_version") != 1:
        raise ValueError("Gateway Issue request schema is invalid")
    if envelope.get("target", {}).get("repository", "").casefold() != target_repository.casefold():
        raise ValueError("Gateway Issue targets a different destination repository")
    if not issue.get("repository_url", "").rstrip("/").endswith(gateway_repository):
        raise ValueError("Gateway Issue belongs to a different Gateway repository")
    request_id = envelope.get("request_id")
    if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("Gateway request ID is invalid")
    return envelope


def _result_comment(
    comments: list[dict[str, Any]], gateway_repository: str, request_id: str,
    actor_id: int, expected_status: str,
) -> tuple[str, int, dict[str, Any]]:
    matching = []
    for comment in comments:
        body = comment.get("body")
        user = comment.get("user") or {}
        if isinstance(body, str) and body.startswith(RESULT_MARKER) and re.search(
            rf"^Request: {re.escape(request_id)}$", body, re.M
        ):
            app_match = re.search(
                r"^Gateway App: ([A-Za-z0-9-]+)" + re.escape("[bot]") + r"$", body, re.M
            )
            expected_author = f"{app_match.group(1)}[bot]" if app_match else ""
            if not expected_author or user.get("login") != expected_author or user.get("type") != "Bot":
                raise ValueError("Gateway result comment author does not match its exact attested App identity")
            matching.append(body)
    if len(matching) != 1:
        raise ValueError("Gateway request must have exactly one correlated result comment")
    body = matching[0]
    app_match = re.search(r"^Gateway App: ([A-Za-z0-9-]+)" + re.escape("[bot]") + r"$", body, re.M)
    run_match = re.search(
        rf"^Workflow run: https://github[.]com/{re.escape(gateway_repository)}/actions/runs/([1-9][0-9]*)$",
        body, re.M,
    )
    if not app_match or not run_match:
        raise ValueError("Gateway result is missing its App identity or exact Apply run attestation")
    if (not re.search(rf"^Actor ID: {actor_id}$", body, re.M)
            or not re.search(rf"^Status: {re.escape(expected_status)}$", body, re.M)):
        raise ValueError("Gateway result does not attest the expected actor and successful status")
    marker = "JSON result:\n"
    if marker not in body:
        raise ValueError("Gateway result comment is missing its structured result")
    try:
        result = json.loads(body.split(marker, 1)[1])
    except json.JSONDecodeError as exc:
        raise ValueError("Gateway result JSON is malformed") from exc
    return app_match.group(1), int(run_match.group(1)), result


def _parse_timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Gateway Issue timestamp is unavailable")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Gateway Issue timestamp is malformed") from exc


def _valid_apply_run(run: dict[str, Any], run_id: int) -> bool:
    return (
        run.get("id") == run_id
        and run.get("path") == ".github/workflows/gateway-inbox-apply.yml"
        and run.get("event") == "workflow_dispatch"
        and run.get("status") == "completed"
        and run.get("conclusion") == "success"
    )


def _valid_gateway_app_identity(app_user: dict[str, Any], app_slug: str, actor_id: int) -> bool:
    return (
        app_user.get("login") == app_slug + "[bot]"
        and app_user.get("type") == "Bot"
        and type(app_user.get("id")) is int
        and app_user.get("id") == actor_id
    )


def _wait_for_issue_result(
    gateway_repository: str, issue_number: int, request_id: str,
    actor_id: int, expected_status: str, *, require_closed: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    api = "https://api.github.com"
    for attempt in range(30):
        issue, _ = _json_request(f"{api}/repos/{gateway_repository}/issues/{issue_number}")
        comments, _ = _json_request(
            f"{api}/repos/{gateway_repository}/issues/{issue_number}/comments?per_page=100"
        )
        try:
            _, run_id, _ = _result_comment(
                comments, gateway_repository, request_id, actor_id, expected_status
            )
            if not require_closed or issue.get("state") == "closed":
                return issue, comments, run_id
        except ValueError:
            pass
        if attempt < 29:
            time.sleep(2)
    raise ValueError("Gateway result comment did not reach a closed, terminal state within 60 seconds")


def _wait_for_apply_run(gateway_repository: str, run_id: int) -> dict[str, Any]:
    api = "https://api.github.com"
    for attempt in range(30):
        run, _ = _json_request(f"{api}/repos/{gateway_repository}/actions/runs/{run_id}")
        if isinstance(run, dict) and run.get("status") == "completed":
            return run
        if attempt < 29:
            time.sleep(2)
    raise ValueError("Gateway Apply run did not reach a terminal state within 60 seconds")


def validate_attestation(
    *,
    gateway_repository: str,
    gateway_repo: dict[str, Any],
    permission_issue: dict[str, Any],
    permission_comments: list[dict[str, Any]],
    dispatch_issue: dict[str, Any],
    dispatch_comments: list[dict[str, Any]],
    policy: dict[str, Any],
    target_repo: dict[str, Any],
    target_repository: str,
    permission_issue_number: int,
    dispatch_issue_number: int,
    default_branch: str,
    current_default_sha: str,
    ref: str,
    workflow_sha: str,
    workflow_request_id: str,
    workflow_run_id: int,
    workflow_run_branch: str,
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
    if current_default_sha != workflow_sha or ref != f"refs/heads/{default_branch}" or workflow_run_branch != default_branch:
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

    if permission_issue.get("number") != permission_issue_number or dispatch_issue.get("number") != dispatch_issue_number:
        raise ValueError("Gateway Issue number does not match the requested source")
    _issue_author(permission_issue, actor_login, actor_id, "closed")
    _issue_author(dispatch_issue, actor_login, actor_id, ("open", "closed"))
    permission_envelope = _parse_envelope(permission_issue, gateway_repository, target_repository)
    dispatch_envelope = _parse_envelope(dispatch_issue, gateway_repository, target_repository)
    permission_request_id = permission_envelope.get("request_id")
    if permission_envelope.get("operation") != "rest.request":
        raise ValueError("Permission Issue is not a registered REST permission lookup")
    if permission_envelope.get("params") != {
        "method": "GET", "path": f"/collaborators/{actor_login}/permission",
    }:
        raise ValueError("Permission Issue does not request the exact actor permission endpoint")

    if dispatch_envelope.get("request_id") != workflow_request_id or dispatch_envelope.get("operation") != "workflow.dispatch":
        raise ValueError("Dispatch Issue does not match the exact Gateway request ID")
    dispatch_params = dispatch_envelope.get("params") or {}
    expected_inputs = {
        "gateway_permission_issue_number": str(permission_issue_number),
        "preview_only": "false",
    }
    if (dispatch_params.get("workflow") != "initialize-template.yml"
            or dispatch_params.get("ref") != default_branch
            or dispatch_params.get("request_id_input") != "gateway_request_id"
            or dispatch_params.get("source_issue_number_input") != "gateway_source_issue_number"
            or dispatch_params.get("actor_id_input") != "gateway_requester_id"
            or dispatch_params.get("actor_login_input") != "gateway_requester_login"
            or dispatch_params.get("inputs") != expected_inputs):
        raise ValueError("Dispatch Issue does not match the exact Gateway initialization workflow contract")

    permission_created = _parse_timestamp(permission_issue.get("created_at"))
    dispatch_created = _parse_timestamp(dispatch_issue.get("created_at"))
    age = (dispatch_created - permission_created).total_seconds()
    if age < 0 or age > MAX_PERMISSION_AGE_SECONDS:
        raise ValueError("Gateway permission attestation is older than the 15-minute freshness window")

    permission_app, _, permission_result = _result_comment(
        permission_comments, gateway_repository, permission_request_id, actor_id, "ok"
    )
    dispatch_app, _, dispatch_result = _result_comment(
        dispatch_comments, gateway_repository, workflow_request_id, actor_id, "dispatched"
    )
    if permission_app != dispatch_app:
        raise ValueError("Permission and dispatch attestations were produced by different Gateway Apps")

    permission_data = permission_result.get("data") if isinstance(permission_result, dict) else None
    permission_response = permission_data.get("data") if isinstance(permission_data, dict) else None
    permission_user = permission_response.get("user") if isinstance(permission_response, dict) else None
    if (permission_result.get("request_id") != permission_request_id
            or permission_result.get("operation") != "rest.request"
            or permission_result.get("capability_id") != "GH-003"
            or permission_result.get("repository", "").casefold() != target_repository.casefold()
            or permission_result.get("status") != "ok"
            or not isinstance(permission_data, dict)
            or permission_data.get("method") != "GET"
            or permission_data.get("path") != f"/collaborators/{actor_login}/permission"
            or not isinstance(permission_response, dict)
            or permission_response.get("permission") != "admin"
            or not isinstance(permission_user, dict)
            or permission_user.get("login", "").casefold() != actor_login.casefold()
            or type(permission_user.get("id")) is not int
            or permission_user.get("id") != actor_id):
        raise ValueError("Gateway permission result does not prove admin access for the exact human and target")

    dispatch_data = dispatch_result.get("data") if isinstance(dispatch_result, dict) else None
    if (dispatch_result.get("request_id") != workflow_request_id
            or dispatch_result.get("operation") != "workflow.dispatch"
            or dispatch_result.get("capability_id") != "GH-001"
            or dispatch_result.get("repository", "").casefold() != target_repository.casefold()
            or dispatch_result.get("status") != "dispatched"
            or not isinstance(dispatch_data, dict)
            or dispatch_data.get("run_id") != workflow_run_id
            or dispatch_data.get("repository", "").casefold() != target_repository.casefold()
            or dispatch_data.get("request_id") != workflow_request_id
            or dispatch_data.get("workflow_path") != ".github/workflows/initialize-template.yml"
            or dispatch_data.get("head_sha") != workflow_sha
            or dispatch_data.get("head_branch") != default_branch):
        raise ValueError("Gateway dispatch result does not attest the exact initialization workflow run and SHA")

    expected_app_login = permission_app + "[bot]"
    if workflow_actor != expected_app_login or type(workflow_actor_id) is not int or workflow_actor_id <= 0:
        raise ValueError("Workflow dispatcher is not the exact Gateway App attested by Gateway results")
    return actor_id


def verify_from_github(
    gateway_repository: str, permission_issue_number: int, dispatch_issue_number: int,
    target_repository: str, default_branch: str, current_default_sha: str, ref: str,
    workflow_sha: str, workflow_request_id: str, workflow_run_id: int, workflow_run_branch: str,
    actor_login: str, actor_id: int, workflow_actor: str, workflow_actor_id: int,
) -> int:
    if not REPOSITORY_RE.fullmatch(gateway_repository):
        raise ValueError("gateway_repository must be OWNER/REPOSITORY")
    api = "https://api.github.com"
    gateway_repo, _ = _json_request(f"{api}/repos/{gateway_repository}")
    permission_issue, _ = _json_request(f"{api}/repos/{gateway_repository}/issues/{permission_issue_number}")
    permission_envelope = _parse_envelope(permission_issue, gateway_repository, target_repository)
    permission_request_id = permission_envelope.get("request_id")
    permission_issue, permission_comments, permission_apply_id = _wait_for_issue_result(
        gateway_repository, permission_issue_number, permission_request_id, actor_id, "ok",
        require_closed=True,
    )
    dispatch_issue, dispatch_comments, dispatch_apply_id = _wait_for_issue_result(
        gateway_repository, dispatch_issue_number, workflow_request_id, actor_id, "dispatched",
        require_closed=False,
    )
    policy_url = f"https://raw.githubusercontent.com/{gateway_repository}/{gateway_repo.get('default_branch','main')}/.github/control-plane-policy.json"
    policy_request = urllib.request.Request(policy_url, headers={"User-Agent":"github-repository-bootstrap"})
    try:
        with urllib.request.urlopen(policy_request, timeout=15) as response:
            policy = json.loads(response.read(200_001).decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Unable to read Gateway trusted actor policy: {type(exc).__name__}") from exc
    permission_app, _, _ = _result_comment(permission_comments, gateway_repository, permission_request_id, actor_id, "ok")
    dispatch_app, _, _ = _result_comment(dispatch_comments, gateway_repository, workflow_request_id, actor_id, "dispatched")
    if permission_app != dispatch_app:
        raise ValueError("Permission and dispatch attestations were produced by different Gateway Apps")
    app_user, _ = _json_request(
        f"{api}/users/{urllib.parse.quote(permission_app + '[bot]', safe='')}"
    )
    if not _valid_gateway_app_identity(app_user, permission_app, workflow_actor_id):
        raise ValueError("Workflow dispatcher does not match the exact verified Gateway App identity")
    permission_apply_run = _wait_for_apply_run(gateway_repository, permission_apply_id)
    dispatch_apply_run = _wait_for_apply_run(gateway_repository, dispatch_apply_id)
    if not _valid_apply_run(permission_apply_run, permission_apply_id):
        raise ValueError("Gateway permission Apply run did not complete successfully with the canonical workflow")
    if not _valid_apply_run(dispatch_apply_run, dispatch_apply_id):
        raise ValueError("Gateway dispatch Apply run did not complete successfully with the canonical workflow")
    target_repo, _ = _json_request(f"{api}/repos/{target_repository}")
    return validate_attestation(
        gateway_repository=gateway_repository, gateway_repo=gateway_repo,
        permission_issue=permission_issue, permission_comments=permission_comments,
        dispatch_issue=dispatch_issue, dispatch_comments=dispatch_comments,
        policy=policy, target_repo=target_repo,
        target_repository=target_repository, permission_issue_number=permission_issue_number,
        dispatch_issue_number=dispatch_issue_number, default_branch=default_branch,
        current_default_sha=current_default_sha, ref=ref, workflow_sha=workflow_sha,
        workflow_request_id=workflow_request_id, workflow_run_id=workflow_run_id,
        workflow_run_branch=workflow_run_branch, actor_login=actor_login, actor_id=actor_id,
        workflow_actor=workflow_actor, workflow_actor_id=workflow_actor_id,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-repository", required=True)
    parser.add_argument("--permission-issue-number", type=int, required=True)
    parser.add_argument("--dispatch-issue-number", type=int, required=True)
    parser.add_argument("--target-repository", required=True)
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--current-default-sha", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--workflow-sha", required=True)
    parser.add_argument("--workflow-request-id", required=True)
    parser.add_argument("--workflow-run-id", type=int, required=True)
    parser.add_argument("--workflow-run-branch", required=True)
    parser.add_argument("--actor-login", required=True)
    parser.add_argument("--actor-id", type=int, required=True)
    parser.add_argument("--workflow-actor", required=True)
    parser.add_argument("--workflow-actor-id", type=int, required=True)
    args = parser.parse_args()
    try:
        actor_id = verify_from_github(
            args.gateway_repository, args.permission_issue_number, args.dispatch_issue_number,
            args.target_repository, args.default_branch, args.current_default_sha, args.ref,
            args.workflow_sha, args.workflow_request_id, args.workflow_run_id,
            args.workflow_run_branch, args.actor_login, args.actor_id,
            args.workflow_actor, args.workflow_actor_id,
        )
        print(actor_id)
        return 0
    except (ValueError, TypeError) as exc:
        print(f"Gateway initialization attestation rejected: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
