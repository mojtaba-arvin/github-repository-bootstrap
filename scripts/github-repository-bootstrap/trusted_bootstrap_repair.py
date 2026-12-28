"""Execute a trusted-bootstrap-repair:v1 proposal without running PR-head code."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from pending_actions import canonical_branch_for_issue


GATEWAY_REPOSITORY = "mojtaba-arvin/github-agent-gateway"
GATEWAY_APP_LOGIN = "mojtaba-repository-automation[bot]"


class TrustedBootstrapRepairError(ValueError):
    """Raised when Gateway dispatch provenance or target facts are untrusted."""


TRACKING_ISSUE_REFERENCE = re.compile(r"(?im)^\s*Refs\s+#([1-9][0-9]*)\s*$")

ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
SENSITIVE_HEADER = re.compile(
    r"(?i)^\s*(?:authorization|proxy-authorization|cookie|set-cookie|"
    r"x-github-token|x-oauth-token|x-api-key|private-key)\s*:"
)
TOKEN_VALUE = re.compile(
    r"(?i)\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,}|"
    r"Bearer\s+[A-Za-z0-9._~+/-]+=*)"
)
SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(access_token|refresh_token|token|password|client_secret|private_key)"
    r"(\s*[=:]\s*)[^\s,;]+"
)


def sanitize_api_error(stderr: str) -> str:
    """Return bounded GitHub CLI diagnostics without headers or credential material."""
    if not isinstance(stderr, str):
        return "no safe diagnostic detail available"
    text = ANSI_ESCAPE.sub("", stderr)
    status_match = re.search(
        r"\bHTTP\s+([1-5][0-9]{2})\s*:\s*([^\r\n(]+)",
        text,
        re.IGNORECASE,
    )
    status = status_match.group(1) if status_match else None
    if status_match:
        message = status_match.group(2)
    else:
        candidates = []
        for line in text.splitlines():
            if SENSITIVE_HEADER.match(line):
                continue
            cleaned = re.sub(r"(?i)^\s*(?:gh|error):\s*", "", line).strip()
            if cleaned:
                candidates.append(cleaned)
        message = candidates[-1] if candidates else ""
    message = TOKEN_VALUE.sub("[REDACTED]", message)
    message = SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]", message)
    message = "".join(char if char.isprintable() or char == "\t" else " " for char in message)
    message = re.sub(r"\s+", " ", message).strip()[:800]
    if status:
        return f"HTTP {status}: {message or 'request rejected'}"
    return message or "no safe diagnostic detail available"



def candidate_pr_references_tracking_issue(body: str, issue_number: int) -> bool:
    """Require the evidence PR to reference exactly the task's tracking Issue."""
    if not isinstance(body, str):
        return False
    matches = TRACKING_ISSUE_REFERENCE.findall(body)
    return len(matches) == 1 and int(matches[0]) == issue_number


def find_candidate_pr(
    repository: str,
    default_branch: str,
    base_sha: str,
    head_sha: str,
    actor_id: int,
    actor_login: str,
) -> dict[str, Any]:
    """Find exactly one open candidate PR by its immutable head/base and authenticated author."""
    open_prs = gh_api_list(f"repos/{repository}/pulls?state=open&base={default_branch}")
    matches = []
    for candidate in open_prs:
        head = candidate.get("head") or {}
        base = candidate.get("base") or {}
        head_repo = head.get("repo") or {}
        author = candidate.get("user") or {}
        if (
            candidate.get("state") == "open"
            and candidate.get("draft") is not True
            and head.get("sha") == head_sha
            and base.get("ref") == default_branch
            and base.get("sha") == base_sha
            and head_repo.get("full_name") == repository
            and str(author.get("id")) == str(actor_id)
            and author.get("login") == actor_login
        ):
            matches.append(candidate)
    if len(matches) != 1:
        raise TrustedBootstrapRepairError(
            "exactly one open candidate PR must match the request's repository, base/head SHAs, and actor"
        )
    return matches[0]


def resolve_tracking_issue(repository: str, issue_number: int) -> tuple[dict[str, Any], str]:
    """Resolve the candidate's linked open Issue and its canonical repair branch."""
    issue = gh_api(f"repos/{repository}/issues/{issue_number}")
    if (
        issue.get("number") != issue_number
        or "pull_request" in issue
        or issue.get("state") != "open"
    ):
        raise TrustedBootstrapRepairError("candidate PR must reference an open tracking Issue, not a pull request")
    title = issue.get("title")
    if not isinstance(title, str):
        raise TrustedBootstrapRepairError("tracking Issue title is missing")
    try:
        branch = canonical_branch_for_issue(issue_number, title)
    except ValueError as exc:
        raise TrustedBootstrapRepairError("tracking Issue title does not resolve to a canonical branch") from exc
    if not branch.startswith("fix/"):
        raise TrustedBootstrapRepairError("trusted repair profile requires a fix-type tracking Issue")
    return issue, branch


def gh_api(path: str, *, method: str = "GET", fields: dict[str, str] | None = None) -> dict[str, Any]:
    command = ["gh", "api", path]
    if method != "GET":
        command.extend(["--method", method])
    for key, value in (fields or {}).items():
        command.extend(["-f", f"{key}={value}"])
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode:
        detail = sanitize_api_error(result.stderr)
        raise RuntimeError(
            f"GitHub API {method} {path} failed with exit {result.returncode}: {detail}"
        )
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"GitHub API {method} {path} returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"GitHub API {method} {path} returned a non-object response")
    return value


def gh_api_list(path: str) -> list[dict[str, Any]]:
    result = subprocess.run(["gh", "api", path], check=False, capture_output=True, text=True)
    if result.returncode:
        detail = sanitize_api_error(result.stderr)
        raise RuntimeError(f"GitHub API GET {path} failed with exit {result.returncode}: {detail}")
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"GitHub API GET {path} returned invalid JSON") from exc
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise RuntimeError(f"GitHub API GET {path} returned an invalid list")
    return value


def public_gateway_issue(issue_number: int) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{GATEWAY_REPOSITORY}/issues/{issue_number}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "trusted-bootstrap-repair-v1",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise TrustedBootstrapRepairError("Gateway source Issue response is invalid")
    return payload


def decode_contents(repository: str, path: str, ref: str) -> tuple[bytes, str]:
    from urllib.parse import quote

    encoded_path = "/".join(quote(part, safe="") for part in path.split("/"))
    payload = gh_api(f"repos/{repository}/contents/{encoded_path}?ref={quote(ref, safe='')}")
    if payload.get("type") != "file" or payload.get("encoding") != "base64":
        raise TrustedBootstrapRepairError(f"expected a regular base64 file at {path}")
    content = payload.get("content")
    blob_sha = payload.get("sha")
    if not isinstance(content, str) or not isinstance(blob_sha, str):
        raise TrustedBootstrapRepairError(f"file metadata is incomplete at {path}")
    try:
        data = base64.b64decode(content, validate=False)
    except (ValueError, TypeError) as exc:
        raise TrustedBootstrapRepairError(f"file content is invalid at {path}") from exc
    return data, blob_sha


def verify_gateway_dispatch(
    *,
    source_issue_number: int,
    request_id: str,
    requester_id: int,
    requester_login: str,
    task_body: str,
    target_repository: str,
    workflow_path: str,
    workflow_ref: str,
) -> tuple[int, str]:
    issue = public_gateway_issue(source_issue_number)
    if "pull_request" in issue:
        raise TrustedBootstrapRepairError("Gateway source must be an Issue, not a pull request")
    author = issue.get("user") or {}
    if str(author.get("id")) != str(requester_id) or author.get("login") != requester_login:
        raise TrustedBootstrapRepairError("Gateway source Issue author does not match authenticated requester")
    body = issue.get("body") or ""
    lines = body.splitlines()
    if not lines or lines[0].strip() != "gateway-request:v1":
        raise TrustedBootstrapRepairError("source Issue is not a gateway-request:v1 request")
    try:
        envelope = json.loads("\n".join(lines[1:]))
    except json.JSONDecodeError as exc:
        raise TrustedBootstrapRepairError("Gateway source Issue envelope is invalid") from exc
    params = envelope.get("params") or {}
    inputs = params.get("inputs") or {}
    if (
        envelope.get("schema_version") != 1
        or envelope.get("request_id") != request_id
        or envelope.get("operation") != "workflow.dispatch"
        or (envelope.get("target") or {}).get("repository") != target_repository
        or params.get("workflow") != workflow_path
        or params.get("ref") != workflow_ref
        or params.get("request_id_input") != "gateway_request_id"
        or params.get("source_issue_number_input") != "gateway_source_issue_number"
        or params.get("actor_id_input") != "gateway_requester_id"
        or params.get("actor_login_input") != "gateway_requester_login"
        or params.get("installation_id_input") != "gateway_installation_id"
        or inputs.get("gateway_request_id", request_id) != request_id
        or str(inputs.get("gateway_source_issue_number", source_issue_number)) != str(source_issue_number)
        or str(inputs.get("gateway_requester_id", requester_id)) != str(requester_id)
        or inputs.get("gateway_requester_login", requester_login) != requester_login
        or inputs.get("task_body") != task_body
    ):
        raise TrustedBootstrapRepairError("Gateway source Issue does not bind this exact workflow dispatch")
    return int(author["id"]), str(author["login"])


def prepare_repair(
    *,
    repository: str,
    default_branch: str,
    base_sha: str,
    request_body: str,
    gateway_source_issue_number: int,
    gateway_request_id: str,
    gateway_requester_id: int,
    gateway_requester_login: str,
    gateway_installation_id: int,
    workflow_path: str,
    workflow_ref: str,
    event_path: Path,
) -> dict[str, Any]:
    from gateway.trusted_bootstrap_repair import (
        TrustedBootstrapRepairError,
        parse_trusted_bootstrap_repair,
        validate_trusted_bootstrap_repair,
    )

    event = json.loads(event_path.read_text(encoding="utf-8"))
    if type(gateway_installation_id) is not int or gateway_installation_id <= 0:
        raise TrustedBootstrapRepairError("Gateway-injected target App installation ID is invalid")
    installation = event.get("installation") or {}
    event_installation_id = installation.get("id")
    if event_installation_id is not None and event_installation_id != gateway_installation_id:
        raise TrustedBootstrapRepairError("Gateway-injected installation ID does not match workflow event installation")
    if os.environ.get("GITHUB_ACTOR") != GATEWAY_APP_LOGIN:
        raise TrustedBootstrapRepairError("only the central Gateway App may dispatch this workflow")
    if os.environ.get("GITHUB_REF") != f"refs/heads/{default_branch}":
        raise TrustedBootstrapRepairError("workflow must execute from the protected default branch")
    if os.environ.get("GITHUB_SHA") != base_sha:
        raise TrustedBootstrapRepairError("workflow commit is not the exact current default-branch SHA")

    verify_gateway_dispatch(
        source_issue_number=gateway_source_issue_number,
        request_id=gateway_request_id,
        requester_id=gateway_requester_id,
        requester_login=gateway_requester_login,
        task_body=request_body,
        target_repository=repository,
        workflow_path=workflow_path,
        workflow_ref=workflow_ref,
    )
    request = parse_trusted_bootstrap_repair(request_body)
    if request.source_issue_number <= 0:
        raise TrustedBootstrapRepairError("tracking Issue number is invalid")
    live_ref = gh_api(f"repos/{repository}/git/ref/heads/{default_branch}")
    live_sha = ((live_ref.get("object") or {}).get("sha"))
    if live_sha != base_sha:
        raise TrustedBootstrapRepairError("default branch moved before repair validation")

    tracking_issue_number = request.source_issue_number
    tracking_issue, branch = resolve_tracking_issue(repository, tracking_issue_number)
    pr = find_candidate_pr(
        repository,
        default_branch,
        base_sha,
        request.head_sha,
        request.actor_id,
        request.actor_login,
    )
    if not candidate_pr_references_tracking_issue(pr.get("body") or "", tracking_issue_number):
        raise TrustedBootstrapRepairError(
            "candidate PR body must contain exactly one standalone Refs line for the task tracking Issue"
        )
    candidate_pr_number = pr.get("number")
    if type(candidate_pr_number) is not int or candidate_pr_number <= 0:
        raise TrustedBootstrapRepairError("candidate PR number is invalid")

    current_bytes, current_blob_sha = decode_contents(repository, request.changes[0].path, base_sha)
    proposed_bytes, _proposed_blob_sha = decode_contents(repository, request.changes[0].path, request.head_sha)
    current_digest = hashlib.sha256(current_bytes).hexdigest()
    proposed_digest = hashlib.sha256(proposed_bytes).hexdigest()
    digest = validate_trusted_bootstrap_repair(
        request,
        authenticated_actor_id=gateway_requester_id,
        authenticated_actor_login=gateway_requester_login,
        authenticated_installation_id=gateway_installation_id,
        actual_repository=repository,
        actual_default_branch=default_branch,
        actual_base_sha=base_sha,
        actual_head_sha=str((pr.get("head") or {}).get("sha")),
        current_file_sha256={request.changes[0].path: current_digest},
        proposed_file_sha256={request.changes[0].path: proposed_digest},
    )

    latest_ref = gh_api(f"repos/{repository}/git/ref/heads/{default_branch}")
    if ((latest_ref.get("object") or {}).get("sha")) != base_sha:
        raise TrustedBootstrapRepairError("default branch moved during repair validation")
    ref_path = f"repos/{repository}/git/ref/heads/{branch}"
    try:
        existing = gh_api(ref_path)
    except RuntimeError:
        existing = None
    if existing is None:
        gh_api(
            f"repos/{repository}/git/refs",
            method="POST",
            fields={"ref": f"refs/heads/{branch}", "sha": base_sha},
        )
        gh_api(
            f"repos/{repository}/contents/{request.changes[0].path}",
            method="PUT",
            fields={
                "message": f"fix: prepare trusted repair for issue {tracking_issue_number}",
                "content": base64.b64encode(proposed_bytes).decode("ascii"),
                "sha": current_blob_sha,
                "branch": branch,
            },
        )
    else:
        existing_sha = ((existing.get("object") or {}).get("sha"))
        existing_bytes, _ = decode_contents(repository, request.changes[0].path, branch)
        if not isinstance(existing_sha, str) or hashlib.sha256(existing_bytes).hexdigest() != proposed_digest:
            raise TrustedBootstrapRepairError("deterministic repair branch already exists with different content")

    existing_prs = gh_api_list(
        f"repos/{repository}/pulls?state=open&head={repository}:{branch}&base={default_branch}"
    )
    if len(existing_prs) > 1:
        raise TrustedBootstrapRepairError("multiple open repair PRs exist for the deterministic branch")
    if existing_prs:
        pull_request = existing_prs[0]
    else:
        pull_request = gh_api(
            f"repos/{repository}/pulls",
            method="POST",
            fields={
                "title": f"fix: trusted repair for issue {tracking_issue_number}",
                "head": branch,
                "base": default_branch,
                "body": (
                    f"Trusted Bootstrap Repair v1 proposal verified by the pinned Gateway validator.\n\n"
                    f"Profile: {request.profile}\nRequest digest: {digest}\n"
                    f"Candidate PR: #{request.source_issue_number}\n\n"
                    f"Closes #{tracking_issue_number}"
                ),
            },
        )
    number = pull_request.get("number")
    if type(number) is not int or number <= 0:
        raise TrustedBootstrapRepairError("GitHub did not return the created repair PR number")
    readback = gh_api(f"repos/{repository}/pulls/{number}")
    if (
        (readback.get("head") or {}).get("ref") != branch
        or (readback.get("base") or {}).get("ref") != default_branch
        or (readback.get("base") or {}).get("sha") != base_sha
        or (readback.get("head") or {}).get("sha") != (pull_request.get("head") or {}).get("sha")
    ):
        raise TrustedBootstrapRepairError("repair PR read-back did not match the created PR")
    final_ref = gh_api(f"repos/{repository}/git/ref/heads/{default_branch}")
    if ((final_ref.get("object") or {}).get("sha")) != base_sha:
        raise TrustedBootstrapRepairError("default branch moved before repair completion read-back")
    verified_bytes, _ = decode_contents(repository, request.changes[0].path, branch)
    if hashlib.sha256(verified_bytes).hexdigest() != proposed_digest:
        raise TrustedBootstrapRepairError("repair branch content read-back digest mismatch")
    return {
        "request_id": request.request_id,
        "request_digest": digest,
        "candidate_pr": candidate_pr_number,
        "tracking_issue": tracking_issue_number,
        "repair_pr": number,
        "repair_branch": branch,
        "base_sha": base_sha,
        "head_sha": (readback.get("head") or {}).get("sha"),
        "path": request.changes[0].path,
        "proposed_sha256": proposed_digest,
        "readback_verified": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-body", required=True)
    parser.add_argument("--gateway-source-issue", required=True, type=int)
    parser.add_argument("--gateway-request-id", required=True)
    parser.add_argument("--gateway-requester-id", required=True, type=int)
    parser.add_argument("--gateway-requester-login", required=True)
    parser.add_argument("--gateway-installation-id", required=True, type=int)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--workflow-path", required=True)
    parser.add_argument("--workflow-ref", required=True)
    parser.add_argument("--event-path", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = prepare_repair(
            repository=args.repository,
            default_branch=args.default_branch,
            base_sha=os.environ["GITHUB_SHA"],
            request_body=args.task_body,
            gateway_source_issue_number=args.gateway_source_issue,
            gateway_request_id=args.gateway_request_id,
            gateway_requester_id=args.gateway_requester_id,
            gateway_requester_login=args.gateway_requester_login,
            gateway_installation_id=args.gateway_installation_id,
            workflow_path=args.workflow_path,
            workflow_ref=args.workflow_ref,
            event_path=args.event_path,
        )
        print(json.dumps(result, sort_keys=True))
        return 0
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        print(f"trusted bootstrap repair rejected: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
