#!/usr/bin/env python3
"""Build and publish a read-only index of in-progress GitHub work."""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

API = "https://api.github.com"
STATE_BRANCH = "bootstrap-agent-state"
STATE_PATH = ".github/agent-state/pending-actions.json"
MAX_PAGES = 5
MAX_SNAPSHOT_BYTES = 900_000
ISSUE_BRANCH = re.compile(r"(?:^|/)issue-([1-9][0-9]*)-")
SCHEMA_VERSION = 1

REPO_QUERY = """
query($owner:String!, $name:String!) {
  repository(owner:$owner, name:$name) {
    nameWithOwner
    defaultBranchRef { name target { oid } }
  }
}
"""
PR_QUERY = """
query($owner:String!, $name:String!, $cursor:String) {
  repository(owner:$owner, name:$name) {
    pullRequests(states:OPEN, first:100, after:$cursor, orderBy:{field:UPDATED_AT,direction:DESC}) {
      nodes {
        number title url updatedAt isDraft headRefName headRefOid baseRefName baseRefOid
        mergeStateStatus reviewDecision
        autoMergeRequest { enabledAt mergeMethod }
        statusCheckRollup { state }
        closingIssuesReferences(first:20) { nodes { number title url state updatedAt } }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""
ISSUE_QUERY = """
query($owner:String!, $name:String!, $cursor:String) {
  repository(owner:$owner, name:$name) {
    issues(states:OPEN, first:100, after:$cursor, orderBy:{field:UPDATED_AT,direction:DESC}) {
      nodes {
        number title url updatedAt
        assignees(first:20) { nodes { login } }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""
REF_QUERY = """
query($owner:String!, $name:String!, $cursor:String) {
  repository(owner:$owner, name:$name) {
    refs(refPrefix:"refs/heads/", first:100, after:$cursor) {
      nodes { name target { ... on Commit { oid } } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


class SnapshotError(RuntimeError):
    """Raised when a source read or publication cannot be verified."""


class GitHubHTTPError(SnapshotError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def request_json(method: str, url: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    body = None if payload is None else json.dumps(payload, separators=(",", ":")).encode()
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "github-repository-bootstrap-pending-actions",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise GitHubHTTPError(exc.code, f"GitHub API returned HTTP {exc.code}: {detail[:1000]}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SnapshotError(f"GitHub API request failed: {method} {url}: {exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SnapshotError(f"GitHub API returned invalid JSON: {method} {url}") from exc


def graphql(token: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
    result = request_json("POST", f"{API}/graphql", token, {"query": query, "variables": variables})
    if not isinstance(result, dict):
        raise SnapshotError("GraphQL returned a non-object response")
    if result.get("errors"):
        raise SnapshotError("GraphQL returned errors: " + json.dumps(result["errors"], sort_keys=True))
    data = result.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("repository"), dict):
        raise SnapshotError("GraphQL response omitted repository data")
    return data["repository"]


def collect_connection(token: str, query: str, owner: str, name: str, key: str) -> tuple[list[dict[str, Any]], bool]:
    nodes: list[dict[str, Any]] = []
    cursor: str | None = None
    complete = True
    for _page in range(MAX_PAGES):
        repo = graphql(token, query, {"owner": owner, "name": name, "cursor": cursor})
        connection = repo.get(key)
        if not isinstance(connection, dict) or not isinstance(connection.get("nodes"), list):
            raise SnapshotError(f"GraphQL response omitted {key} connection")
        nodes.extend(node for node in connection["nodes"] if isinstance(node, dict))
        info = connection.get("pageInfo")
        if not isinstance(info, dict) or type(info.get("hasNextPage")) is not bool:
            raise SnapshotError(f"{key} pagination metadata is malformed")
        if info["hasNextPage"] is False:
            break
        cursor = info.get("endCursor")
        if not isinstance(cursor, str) or not cursor:
            raise SnapshotError(f"{key} pagination omitted endCursor")
    else:
        complete = False
    return nodes, complete


def build_snapshot(
    repository: str,
    repo_data: dict[str, Any],
    pull_requests: list[dict[str, Any]],
    issues: list[dict[str, Any]],
    refs: list[dict[str, Any]],
    coverage: dict[str, bool],
    *,
    generated_at: str,
    run_id: str | None,
    run_attempt: str | None,
    event_name: str | None,
    event_action: str | None,
) -> dict[str, Any]:
    default_ref = repo_data.get("defaultBranchRef") or {}
    default_branch = default_ref.get("name")
    default_sha = ((default_ref.get("target") or {}).get("oid"))
    if not isinstance(default_branch, str) or not isinstance(default_sha, str):
        raise SnapshotError("Default branch name or HEAD SHA is unavailable")

    branch_by_issue: dict[int, list[dict[str, str]]] = {}
    for ref in refs:
        branch = ref.get("name")
        match = ISSUE_BRANCH.search(branch) if isinstance(branch, str) else None
        if not match:
            continue
        oid = ((ref.get("target") or {}).get("oid"))
        if isinstance(oid, str):
            branch_by_issue.setdefault(int(match.group(1)), []).append({"name": branch, "sha": oid})

    linked_issue_numbers: set[int] = set()
    normalized_prs = []
    for pr in pull_requests:
        closing = pr.get("closingIssuesReferences") or {}
        closing_nodes = closing.get("nodes") or []
        linked = []
        for issue in closing_nodes:
            if isinstance(issue, dict) and isinstance(issue.get("number"), int):
                linked_issue_numbers.add(issue["number"])
                linked.append({"number": issue["number"]})
        rollup = pr.get("statusCheckRollup") or {}
        normalized_prs.append({
            "number": pr.get("number"),
            "title": pr.get("title"),
            "url": pr.get("url"),
            "updated_at": pr.get("updatedAt"),
            "draft": pr.get("isDraft") is True,
            "head": {"branch": pr.get("headRefName"), "sha": pr.get("headRefOid")},
            "base": {"branch": pr.get("baseRefName"), "sha": pr.get("baseRefOid")},
            "merge_state": pr.get("mergeStateStatus"),
            "review_decision": pr.get("reviewDecision"),
            "checks_state": rollup.get("state"),
            "auto_merge": None if not isinstance(pr.get("autoMergeRequest"), dict) else {
                "enabled_at": pr["autoMergeRequest"].get("enabledAt"),
                "merge_method": pr["autoMergeRequest"].get("mergeMethod"),
            },
            "linked_issues": linked,
        })

    active_issues = []
    for issue in issues:
        number = issue.get("number")
        if not isinstance(number, int):
            continue
        assignees = [item.get("login") for item in ((issue.get("assignees") or {}).get("nodes") or []) if isinstance(item, dict)]
        branches = sorted(branch_by_issue.get(number, []), key=lambda item: item["name"])
        if assignees or number in linked_issue_numbers or branches:
            active_issues.append({
                "number": number,
                "title": issue.get("title"),
                "url": issue.get("url"),
                "updated_at": issue.get("updatedAt"),
                "assignees": sorted(item for item in assignees if isinstance(item, str)),
                "branches": branches,
                "linked_pull_requests": sorted(
                    pr["number"] for pr in normalized_prs
                    if any(link["number"] == number for link in pr["linked_issues"])
                ),
            })

    normalized_prs.sort(key=lambda item: (item.get("updated_at") or "", item.get("number") or 0), reverse=True)
    active_issues.sort(key=lambda item: (item.get("updated_at") or "", item["number"]), reverse=True)
    return {
        "schema_version": SCHEMA_VERSION,
        "repository": repository,
        "generated_at": generated_at,
        "source": {
            "default_branch": default_branch,
            "default_branch_sha": default_sha,
            "workflow_run_id": run_id,
            "workflow_run_attempt": run_attempt,
            "event_name": event_name,
            "event_action": event_action,
        },
        "consistency": {
            "model": "eventual",
            "coverage": {
                key: {"complete": value} for key, value in sorted(coverage.items())
            },
            "limitations": [
                "This snapshot only reflects GitHub state visible when its refresh run queried the API.",
                "An event whose Actions run has not started yet cannot be detected from this file.",
                "Missing entries are not proof that no matching Issue, PR, or branch exists.",
                "Partial collection coverage must not block independent work.",
            ],
        },
        "open_pull_requests": normalized_prs,
        "active_issues": active_issues,
    }


def collect_current_state(repository: str, token: str, env: dict[str, str]) -> dict[str, Any]:
    owner, name = repository.split("/", 1)
    repo_data = graphql(token, REPO_QUERY, {"owner": owner, "name": name})
    prs, prs_complete = collect_connection(token, PR_QUERY, owner, name, "pullRequests")
    issues, issues_complete = collect_connection(token, ISSUE_QUERY, owner, name, "issues")
    refs, refs_complete = collect_connection(token, REF_QUERY, owner, name, "refs")
    return build_snapshot(
        repository, repo_data, prs, issues, refs,
        {"pull_requests": prs_complete, "issues": issues_complete, "branches": refs_complete},
        generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        run_id=env.get("GITHUB_RUN_ID"),
        run_attempt=env.get("GITHUB_RUN_ATTEMPT"),
        event_name=env.get("GITHUB_EVENT_NAME"),
        event_action=env.get("GITHUB_EVENT_ACTION"),
    )


def publish_snapshot(repository: str, token: str, snapshot: dict[str, Any]) -> str:
    encoded = json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if len(encoded.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise SnapshotError(f"Snapshot exceeds the safe Contents API read-back limit of {MAX_SNAPSHOT_BYTES} bytes")
    blob = request_json("POST", f"{API}/repos/{repository}/git/blobs", token, {
        "content": base64.b64encode(encoded.encode("utf-8")).decode("ascii"),
        "encoding": "base64",
    })
    blob_sha = blob.get("sha")
    if not isinstance(blob_sha, str):
        raise SnapshotError("GitHub did not return the snapshot blob SHA")

    create_branch = False
    try:
        ref = request_json("GET", f"{API}/repos/{repository}/git/ref/heads/{STATE_BRANCH}", token)
        parent_sha = ref["object"]["sha"]
    except GitHubHTTPError as exc:
        if exc.status != 404:
            raise
        parent_sha = snapshot["source"]["default_branch_sha"]
        create_branch = True

    commit = request_json("GET", f"{API}/repos/{repository}/git/commits/{parent_sha}", token)
    base_tree = (commit.get("tree") or {}).get("sha")
    if not isinstance(base_tree, str):
        raise SnapshotError("State branch parent commit omitted its tree SHA")
    tree = request_json("POST", f"{API}/repos/{repository}/git/trees", token, {
        "base_tree": base_tree,
        "tree": [{"path": STATE_PATH, "mode": "100644", "type": "blob", "sha": blob_sha}],
    })
    tree_sha = tree.get("sha")
    if not isinstance(tree_sha, str):
        raise SnapshotError("GitHub did not return the state tree SHA")
    commit_result = request_json("POST", f"{API}/repos/{repository}/git/commits", token, {
        "message": "chore(state): refresh pending actions snapshot",
        "tree": tree_sha,
        "parents": [parent_sha],
    })
    commit_sha = commit_result.get("sha")
    if not isinstance(commit_sha, str):
        raise SnapshotError("GitHub did not return the state commit SHA")

    if create_branch:
        updated = request_json("POST", f"{API}/repos/{repository}/git/refs", token, {
            "ref": f"refs/heads/{STATE_BRANCH}",
            "sha": commit_sha,
        })
    else:
        updated = request_json("PATCH", f"{API}/repos/{repository}/git/refs/heads/{STATE_BRANCH}", token, {
            "sha": commit_sha,
            "force": False,
        })
    if not (updated.get("object") or {}).get("sha") == commit_sha:
        raise SnapshotError("State branch ref read-back did not match the published commit")
    content = request_json("GET", f"{API}/repos/{repository}/contents/{STATE_PATH}?ref={STATE_BRANCH}", token)
    actual = base64.b64decode(content.get("content", "").replace("\n", "")).decode("utf-8")
    if actual != encoded:
        raise SnapshotError("Published snapshot content failed exact read-back verification")
    return commit_sha


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY"), required=False)
    args = parser.parse_args()
    repository = args.repository
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not isinstance(repository, str) or repository.count("/") != 1:
        parser.error("--repository or GITHUB_REPOSITORY must be OWNER/REPOSITORY")
    if not token:
        parser.error("GITHUB_TOKEN is required")
    try:
        snapshot = collect_current_state(repository, token, dict(os.environ))
        commit_sha = publish_snapshot(repository, token, snapshot)
        print(json.dumps({
            "status": "PUBLISHED_VERIFIED",
            "repository": repository,
            "state_branch": STATE_BRANCH,
            "state_path": STATE_PATH,
            "commit_sha": commit_sha,
            "open_pull_requests": len(snapshot["open_pull_requests"]),
            "active_issues": len(snapshot["active_issues"]),
            "coverage": snapshot["consistency"]["coverage"],
        }, sort_keys=True))
        return 0
    except (SnapshotError, KeyError, ValueError, TypeError) as exc:
        print(f"pending-actions refresh failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
