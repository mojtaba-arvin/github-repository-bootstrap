#!/usr/bin/env python3
"""Preview and propose a safe remote manifest-v1 to manifest-v2 migration."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from template_update import branch_content_matches_plan, destination_head_is_current, validate_contract
from repository_access import (
    SHA_RE, api, graphql, create_pull_request_rest, repository_snapshot,
    graphql_commit, graphql_ref, graphql_tree_entries, graphql_blob_text,
    graphql_open_issues, graphql_open_pulls, graphql_pull, graphql_issue,
    decode_blob, tree_map, resolve_commit,
)
from source_checkout import decode_local_source_blob, local_source_tree_map, verify_source_checkout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare_manifest_migration(
    repository: str,
    source_repository: str,
    source_commit: str,
    source_root: Path,
) -> dict[str, Any]:
    """Build a deterministic v1-to-v2 migration plan without mutating the destination."""
    helper_dir = str(source_root.resolve() / "scripts/github-repository-bootstrap")
    import sys
    if helper_dir not in sys.path:
        sys.path.insert(0, helper_dir)
    from manifest_state import migrate_v1_to_v2, validate_schema

    verify_source_checkout(source_root, source_repository, source_commit)
    resolve_commit(source_repository, source_commit)
    _source_tree_sha, source_tree = local_source_tree_map(source_root, source_commit)
    source_cache: dict[str, bytes] = {}

    def source_json(path: str) -> dict[str, Any]:
        entry = source_tree.get(path)
        if entry is None:
            raise ValueError(f"required migration contract file is missing: {path}")
        try:
            return json.loads(decode_local_source_blob(source_root, entry, source_cache))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"migration contract file is invalid JSON: {path}") from exc

    schema = source_json("bootstrap-manifest.schema.json")
    legacy_schema = source_json("bootstrap-manifest-v1.schema.json")
    matrix = source_json("component-compatibility.json")
    matrix_schema = source_json("component-compatibility.schema.json")

    target = repository_snapshot(repository)
    if target.get("isArchived") or target.get("isDisabled"):
        raise ValueError("destination repository is archived or disabled")
    default_ref = target.get("defaultBranchRef")
    if not isinstance(default_ref, dict) or not isinstance(default_ref.get("name"), str):
        raise ValueError("destination repository has no readable default branch")
    default_branch = default_ref["name"]
    base_sha = ((default_ref.get("target") or {}).get("oid"))
    if not isinstance(base_sha, str) or not SHA_RE.fullmatch(base_sha):
        raise ValueError("destination default branch did not resolve to an immutable commit SHA")

    _tree_sha, destination_tree = tree_map(
        repository, base_sha, {"bootstrap-manifest.json", ".github/agent-policy.json"}
    )
    manifest_entry = destination_tree.get("bootstrap-manifest.json")
    if manifest_entry is None:
        return {
            "status": "NOT_REQUIRED",
            "repository": repository,
            "default_branch": default_branch,
            "destination_base_sha": base_sha,
            "next_action": "No Bootstrap manifest exists; use the existing-repository adoption flow.",
        }
    if manifest_entry.get("type") != "blob" or manifest_entry.get("mode") not in ("100644", "100755"):
        return {
            "status": "BLOCKED_INVALID_MANIFEST",
            "repository": repository,
            "destination_base_sha": base_sha,
            "message": "bootstrap-manifest.json is not a regular file.",
        }

    cache: dict[str, bytes] = {}
    try:
        legacy_manifest = json.loads(decode_blob(repository, manifest_entry, cache))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return {
            "status": "BLOCKED_INVALID_MANIFEST",
            "repository": repository,
            "destination_base_sha": base_sha,
            "message": "Destination manifest cannot be parsed as JSON.",
        }

    version = legacy_manifest.get("schema_version") if isinstance(legacy_manifest, dict) else None
    if version == 2:
        try:
            validate_contract(legacy_manifest, schema, matrix, matrix_schema, repository)
        except ValueError as exc:
            return {
                "status": "BLOCKED_INVALID_MANIFEST",
                "repository": repository,
                "destination_base_sha": base_sha,
                "message": f"Existing schema-v2 manifest failed validation: {exc}",
            }
        return {
            "status": "ALREADY_CURRENT",
            "repository": repository,
            "default_branch": default_branch,
            "destination_base_sha": base_sha,
            "next_action": "Use the existing pinned template-update workflow; no migration is needed.",
        }
    if version != 1:
        return {
            "status": "BLOCKED_UNSUPPORTED_SCHEMA",
            "repository": repository,
            "default_branch": default_branch,
            "destination_base_sha": base_sha,
            "schema_version": version,
            "message": "Only the registered v1-to-v2 migration is supported; unknown and future versions fail closed.",
        }

    legacy_errors = validate_schema(legacy_manifest, legacy_schema)
    if legacy_errors:
        return {
            "status": "BLOCKED_INVALID_MANIFEST",
            "repository": repository,
            "default_branch": default_branch,
            "destination_base_sha": base_sha,
            "message": "Legacy manifest failed v1 schema validation: " + "; ".join(legacy_errors),
        }
    if str(legacy_manifest.get("repository", "")).casefold() != repository.casefold():
        return {
            "status": "BLOCKED_REPOSITORY_IDENTITY",
            "repository": repository,
            "destination_base_sha": base_sha,
            "message": "Legacy manifest repository identity does not match the destination.",
        }

    migrated = migrate_v1_to_v2(legacy_manifest, matrix)
    migrated["default_branch"] = default_branch

    policy_entry = destination_tree.get(".github/agent-policy.json")
    actor_ids = migrated.get("identity", {}).get("trusted_actor_ids", [])
    policy_declared = (
        legacy_manifest.get("managed_paths", {}).get(".github/agent-policy.json", {}).get("owner")
        == "bootstrap-managed"
    )
    if policy_declared and policy_entry is None:
        return {
            "status": "BLOCKED_POLICY_MISMATCH",
            "repository": repository,
            "destination_base_sha": base_sha,
            "message": "The legacy manifest declares a managed agent policy, but .github/agent-policy.json is missing.",
        }
    if policy_entry is not None:
        if policy_entry.get("type") != "blob" or policy_entry.get("mode") not in ("100644", "100755"):
            return {
                "status": "BLOCKED_POLICY_MISMATCH",
                "repository": repository,
                "destination_base_sha": base_sha,
                "message": "The existing agent policy is not a regular file; migration will not modify it.",
            }
        try:
            policy = json.loads(decode_blob(repository, policy_entry, cache))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return {
                "status": "BLOCKED_POLICY_MISMATCH",
                "repository": repository,
                "destination_base_sha": base_sha,
                "message": "The existing agent policy cannot be parsed; migration will not modify it.",
            }
        if policy.get("trusted_actor_ids") != actor_ids:
            return {
                "status": "BLOCKED_POLICY_MISMATCH",
                "repository": repository,
                "destination_base_sha": base_sha,
                "message": "The legacy manifest and agent policy trusted-actor allowlists differ; reconcile them in a separate reviewed change.",
            }
    elif actor_ids:
        return {
            "status": "BLOCKED_POLICY_MISMATCH",
            "repository": repository,
            "destination_base_sha": base_sha,
            "message": "The legacy manifest has trusted actors but .github/agent-policy.json is missing.",
        }

    validate_contract(migrated, schema, matrix, matrix_schema, repository)
    manifest_bytes = (json.dumps(migrated, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return {
        "status": "READY",
        "repository": repository,
        "default_branch": default_branch,
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": base_sha,
        "from_version": 1,
        "to_version": 2,
        "changed_paths": ["bootstrap-manifest.json"],
        "expected_sha256": sha256(manifest_bytes),
        "manifest_mode": manifest_entry["mode"],
        "manifest_bytes": manifest_bytes,
        "next_action": "Review the migration plan. Apply creates one pull request that changes only bootstrap-manifest.json.",
    }


def inspect_manifest_migration(repository: str, source_repository: str, source_commit: str, source_root: Path) -> dict[str, Any]:
    result = prepare_manifest_migration(repository, source_repository, source_commit, source_root)
    return {key: value for key, value in result.items() if key != "manifest_bytes"}


def _open_migration_issue(repository: str, marker: str, source_commit: str, base_sha: str) -> int:
    existing = graphql_open_issues(repository, marker)
    if existing:
        return int(existing[0]["number"])
    snapshot = repository_snapshot(repository)
    body = (
        "Track the explicit Bootstrap manifest schema migration.\n\n"
        f"- Migration: manifest-v1-to-v2\n- Source commit: `{source_commit}`\n"
        f"- Destination base SHA: `{base_sha}`\n"
        f"- Correlation marker: `{marker}`\n\n"
        "Only bootstrap-manifest.json is changed. No repository settings or application files are modified."
    )
    result = graphql(
        "mutation($input:CreateIssueInput!){createIssue(input:$input){issue{number url}}}",
        {"input": {
            "repositoryId": snapshot["id"],
            "title": f"[Bootstrap migration] Manifest v1 to v2 ({source_commit[:12]})",
            "body": body,
        }},
    )
    number = ((result.get("createIssue") or {}).get("issue") or {}).get("number")
    if type(number) is not int:
        raise ValueError("GitHub GraphQL did not return the migration tracking Issue number")
    return number


def create_manifest_migration_pr(
    repository: str,
    source_repository: str,
    source_commit: str,
    source_root: Path,
) -> dict[str, Any]:
    """Create and verify a single-file, issue-linked manifest migration PR."""
    plan = prepare_manifest_migration(repository, source_repository, source_commit, source_root)
    if plan.get("status") != "READY":
        return {key: value for key, value in plan.items() if key != "manifest_bytes"}

    content = plan["manifest_bytes"]
    path = "bootstrap-manifest.json"
    mode = plan["manifest_mode"]
    base_sha = plan["destination_base_sha"]
    default_branch = plan["default_branch"]
    expected_files = {path: content}

    latest_ref = graphql_ref(repository, f"refs/heads/{default_branch}")
    latest_sha = ((latest_ref or {}).get("target") or {}).get("oid")
    if not destination_head_is_current(base_sha, latest_sha):
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "expected_base_sha": base_sha,
            "actual_base_sha": latest_sha,
            "message": "Destination default branch moved during migration planning; no branch or PR was created.",
        }

    marker = f"bootstrap-manifest-migration:v1-to-v2:source:{source_commit}:destination:{base_sha}"
    issue_number = _open_migration_issue(repository, marker, source_commit, base_sha)
    branch_name = f"chore/issue-{issue_number}-manifest-v1-to-v2-{source_commit[:12]}"
    existing_ref = graphql_ref(repository, f"refs/heads/{branch_name}")
    head_sha = None

    if existing_ref is not None:
        head_sha = (existing_ref.get("target") or {}).get("oid")
        if not isinstance(head_sha, str) or not SHA_RE.fullmatch(head_sha):
            raise ValueError("existing migration branch has no valid commit SHA")
        existing_commit = graphql_commit(repository, head_sha)
        parents = (existing_commit.get("parents") or {}).get("nodes", [])
        parent_sha = parents[0].get("oid") if parents else None
        if parent_sha != base_sha:
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "message": "Existing migration branch has a different destination parent; it was not changed.",
            }
        _tree_sha, existing_tree = tree_map(repository, head_sha, {path})
        entry = existing_tree.get(path)
        actual = decode_blob(repository, entry, {}) if entry else None
        if actual is None or sha256(actual) != sha256(content) or entry.get("mode") != mode:
            raise ValueError("existing migration branch differs from the deterministic migration plan")
        pulls = graphql_open_pulls(repository, branch_name, default_branch)
        for pull in pulls:
            if pull.get("headRefName") == branch_name:
                if pull.get("headRefOid") != head_sha or marker not in pull.get("body", ""):
                    raise ValueError("existing migration PR does not match the verified branch and marker")
                verified = graphql_pull(repository, int(pull["number"]))
                return {
                    "status": "EXISTING_PR",
                    "repository": repository,
                    "issue_number": issue_number,
                    "pull_request_number": verified["number"],
                    "pull_request_url": verified.get("url"),
                    "head_sha": head_sha,
                    "verified_paths": [path],
                }
    else:
        base_commit = graphql_commit(repository, base_sha)
        base_tree_sha = (base_commit.get("tree") or {}).get("oid")
        if not isinstance(base_tree_sha, str) or not SHA_RE.fullmatch(base_tree_sha):
            raise ValueError("destination commit has no valid tree SHA")
        blob = api("POST", f"repos/{repository}/git/blobs", {
            "content": base64.b64encode(content).decode("ascii"),
            "encoding": "base64",
        })
        blob_sha = blob.get("sha")
        if not isinstance(blob_sha, str) or not SHA_RE.fullmatch(blob_sha):
            raise ValueError("GitHub did not return a valid migration blob SHA")
        tree = api("POST", f"repos/{repository}/git/trees", {
            "base_tree": base_tree_sha,
            "tree": [{"path": path, "mode": mode, "type": "blob", "sha": blob_sha}],
        })
        tree_sha = tree.get("sha")
        if not isinstance(tree_sha, str) or not SHA_RE.fullmatch(tree_sha):
            raise ValueError("GitHub did not return a valid migration tree SHA")
        commit = api("POST", f"repos/{repository}/git/commits", {
            "message": "chore(manifest): migrate schema v1 to v2",
            "tree": tree_sha,
            "parents": [base_sha],
        })
        head_sha = commit.get("sha")
        if not isinstance(head_sha, str) or not SHA_RE.fullmatch(head_sha):
            raise ValueError("GitHub did not return a valid migration commit SHA")
        latest_ref = graphql_ref(repository, f"refs/heads/{default_branch}")
        latest_sha = ((latest_ref or {}).get("target") or {}).get("oid")
        if latest_sha != base_sha:
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "expected_base_sha": base_sha,
                "actual_base_sha": latest_sha,
                "message": "Destination default branch moved before migration branch creation; no destination ref or PR was created.",
            }
        api("POST", f"repos/{repository}/git/refs", {
            "ref": f"refs/heads/{branch_name}",
            "sha": head_sha,
        })

    latest_ref = graphql_ref(repository, f"refs/heads/{default_branch}")
    latest_sha = ((latest_ref or {}).get("target") or {}).get("oid")
    if latest_sha != base_sha:
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "expected_base_sha": base_sha,
            "actual_base_sha": latest_sha,
            "message": "Destination default branch moved before migration PR creation; branch was left intact.",
        }

    body = (
        "## Summary\nMigrate the destination Bootstrap manifest from schema v1 to v2.\n\n"
        f"- Source contract commit: `{source_commit}`\n"
        f"- Destination base SHA: `{base_sha}`\n"
        "- Only bootstrap-manifest.json is changed.\n"
        "- The registered v1-to-v2 migration is applied and schema/component compatibility is validated.\n"
        "- Stale source-template verification evidence is cleared; destination trusted-actor allowlists are preserved and checked against the existing policy file.\n"
        "- No repository settings, secrets, rulesets, workflows, or application files are changed.\n\n"
        f"Correlation marker: `{marker}`\n\nCloses #{issue_number}"
    )
    result = graphql(
        "mutation($input:CreatePullRequestInput!){createPullRequest(input:$input){pullRequest{number url headRefOid baseRefName}}}",
        {"input": {
            "repositoryId": repository_snapshot(repository)["id"],
            "title": "chore(manifest): migrate schema v1 to v2",
            "headRefName": branch_name,
            "baseRefName": default_branch,
            "body": body,
        }},
    )
    pull = (result.get("createPullRequest") or {}).get("pullRequest") or {}
    number = pull.get("number")
    if type(number) is not int:
        raise ValueError("migration branch was created but GitHub did not return a PR number")
    verified = graphql_pull(repository, number)
    if verified.get("headRefOid") != head_sha or verified.get("baseRefName") != default_branch:
        raise ValueError("migration PR head or base changed before verification")
    _tree_sha, verified_tree = tree_map(repository, head_sha, {path})
    entry = verified_tree.get(path)
    if entry is None or entry.get("type") != "blob" or entry.get("mode") != mode:
        raise ValueError("migration PR read-back is missing the expected manifest mode")
    readback = decode_blob(repository, entry, {})
    if sha256(readback) != sha256(content):
        raise ValueError("migration PR read-back digest mismatch")

    return {
        "status": "PULL_REQUEST_CREATED",
        "repository": repository,
        "issue_number": issue_number,
        "pull_request_number": number,
        "pull_request_url": verified.get("url"),
        "source_commit": source_commit,
        "destination_base_sha": base_sha,
        "head_sha": head_sha,
        "verified_paths": [path],
    }
