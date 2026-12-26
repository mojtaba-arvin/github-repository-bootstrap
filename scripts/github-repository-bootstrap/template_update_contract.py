"""Credential-agnostic, typed Preview/Apply API for schema-v2 template updates.

The caller owns credentials and injects a GitHubApiClient. Preview is read-only;
Apply re-runs the same planner against the exact destination base and requires
the immutable Preview digest before the existing PR-only write path can run.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Mapping, TypedDict

from github_api_client import GitHubApiClient, use_github_api_client
from template_update import SOURCE_REPOSITORY, create_update_pr

CONTRACT_SCHEMA_VERSION = 1
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PreviewEnvelope(TypedDict, total=False):
    schema_version: int
    status: str
    target_repository: str
    source_repository: str
    source_commit: str
    destination_base_sha: str
    plan_digest: str
    idempotency_key: str
    changed_paths: list[str]
    error_code: str
    error_codes: list[str]
    conflicts: list[dict[str, Any]]
    plan: dict[str, Any]
    existing_pr_context: dict[str, Any]
    no_writes: bool
    writes_performed: bool


class ApplyResult(TypedDict, total=False):
    schema_version: int
    status: str
    target_repository: str
    source_repository: str
    source_commit: str
    destination_base_sha: str
    plan_digest: str
    idempotency_key: str
    pull_request_url: str
    pull_request_number: int
    head_sha: str
    verified_paths: list[str]
    no_writes: bool
    writes_performed: bool
    result: dict[str, Any]


def _canonical_bytes(value: Mapping[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def idempotency_key_for_preview(preview: Mapping[str, Any]) -> str:
    """Return a payload-bound key; changing source, target, base, or digest changes it."""
    required = ("target_repository", "source_repository", "source_commit", "destination_base_sha", "plan_digest")
    if any(not isinstance(preview.get(key), str) or not preview[key] for key in required):
        raise ValueError("Preview is missing the fields required to derive an idempotency key")
    payload = {key: preview[key] for key in required}
    if "existing_pr_context" in preview:
        context = preview["existing_pr_context"]
        if not isinstance(context, dict) or set(context) != {"pull_request_number", "tracking_issue_number", "head_branch", "head_sha"}:
            raise ValueError("existing PR Preview context is incomplete")
        payload["existing_pr_context"] = dict(context)
    return "template-update-v1:" + hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def _validate_repositories(target_repository: str, source_repository: str, source_commit: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", target_repository or ""):
        raise ValueError("target_repository must use owner/name form")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source_repository or ""):
        raise ValueError("source_repository must use owner/name form")
    if not _SHA40.fullmatch(source_commit or ""):
        raise ValueError("source_commit must be a full lowercase 40-character immutable SHA")


def preview_template_update(
    *,
    target_repository: str,
    source_commit: str,
    source_root: Path,
    github_api_client: GitHubApiClient,
    source_repository: str = SOURCE_REPOSITORY,
    gateway_child_result: dict[str, Any] | None = None,
    existing_pr_context: dict[str, Any] | None = None,
) -> PreviewEnvelope:
    """Run the canonical composite planner without creating Issues, refs, commits, or PRs."""
    _validate_repositories(target_repository, source_repository, source_commit)
    if not isinstance(gateway_child_result, dict):
        raise ValueError("a verified Gateway BOOTSTRAP_CHILD result is required for composite Preview")
    with use_github_api_client(github_api_client):
        plan = create_update_pr(
            target_repository,
            source_repository,
            source_commit,
            Path(source_root),
            preview_only=True,
            gateway_child_result=gateway_child_result,
            existing_pr_context=existing_pr_context,
        )

    if plan.get("no_writes") is not True or plan.get("writes_performed") is not False:
        raise RuntimeError("Preview engine violated the read-only contract")
    envelope: PreviewEnvelope = {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "status": str(plan.get("status", "ERROR")),
        "target_repository": target_repository,
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": str(plan.get("destination_base_sha", "")),
        "changed_paths": sorted(set(plan.get("changed_paths", []))),
        "plan": plan,
        "no_writes": True,
        "writes_performed": False,
    }
    # Promote bounded machine-readable block diagnostics for Gateway consumers.
    # Paths and raw conflict payloads stay inside the nested plan; only reason codes
    # cross the adapter boundary, where they are aggregated without target identities.
    raw_error_code = plan.get("error_code")
    if isinstance(raw_error_code, str) and re.fullmatch(r"[A-Z0-9_]{2,80}", raw_error_code):
        envelope["error_code"] = raw_error_code
    raw_error_codes = plan.get("error_codes")
    if isinstance(raw_error_codes, list):
        safe_error_codes = [
            item for item in raw_error_codes
            if isinstance(item, str) and re.fullmatch(r"[A-Z0-9_]{2,80}", item)
        ][:50]
        if safe_error_codes:
            envelope["error_codes"] = safe_error_codes
            envelope.setdefault("error_code", safe_error_codes[0])
    raw_conflicts = plan.get("conflicts")
    if isinstance(raw_conflicts, list):
        envelope["conflicts"] = [
            {"reason": item["reason"]}
            for item in raw_conflicts[:200]
            if isinstance(item, dict)
            and isinstance(item.get("reason"), str)
            and re.fullmatch(r"[A-Z0-9_]{2,80}", item["reason"])
        ]
    if (
        plan.get("status") == "BLOCKED"
        and not envelope.get("error_code")
        and not envelope.get("conflicts")
    ):
        envelope["error_code"] = "BLOCKED_UNCLASSIFIED_PLAN"
    if existing_pr_context is not None:
        envelope["existing_pr_context"] = dict(existing_pr_context)
    digest = plan.get("plan_id")
    if plan.get("status") == "READY":
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise RuntimeError("READY Preview did not return a canonical SHA-256 plan_id")
        if not _SHA40.fullmatch(envelope["destination_base_sha"]):
            raise RuntimeError("READY Preview did not bind an immutable destination base SHA")
        envelope["plan_digest"] = digest
        envelope["idempotency_key"] = idempotency_key_for_preview(envelope)
    return envelope


def apply_template_update(
    preview: Mapping[str, Any],
    *,
    idempotency_key: str,
    source_root: Path,
    github_api_client: GitHubApiClient,
    gateway_child_result: dict[str, Any] | None = None,
    commit_identity: dict[str, str] | None = None,
) -> ApplyResult:
    """Recompute a READY Preview and create/reuse one verified PR; never write the default branch."""
    if preview.get("schema_version") != CONTRACT_SCHEMA_VERSION:
        raise ValueError("unsupported Template Update Preview schema version")
    if preview.get("status") != "READY" or preview.get("no_writes") is not True or preview.get("writes_performed") is not False:
        raise ValueError("Apply requires a READY, read-only Preview")
    target_repository = preview.get("target_repository")
    source_repository = preview.get("source_repository")
    source_commit = preview.get("source_commit")
    destination_base_sha = preview.get("destination_base_sha")
    plan_digest = preview.get("plan_digest")
    plan = preview.get("plan")
    if not isinstance(plan, dict) or plan.get("plan_id") != plan_digest or plan.get("status") != "READY":
        raise ValueError("Preview plan and top-level digest/status do not match")
    existing_pr_context = preview.get("existing_pr_context")
    if existing_pr_context is not None:
        binding = plan.get("existing_pr")
        if not isinstance(binding, dict) or any(
            binding.get(key) != existing_pr_context.get(key)
            for key in ("pull_request_number", "tracking_issue_number", "head_branch", "head_sha")
        ):
            raise ValueError("existing PR Preview context does not match the canonical plan binding")
    _validate_repositories(target_repository, source_repository, source_commit)
    if not _SHA40.fullmatch(destination_base_sha or "") or not _SHA256.fullmatch(plan_digest or ""):
        raise ValueError("Preview must bind exact destination base and SHA-256 plan digest")
    if not isinstance(gateway_child_result, dict):
        raise ValueError("the same verified Gateway BOOTSTRAP_CHILD result is required for composite Apply")
    if commit_identity is not None:
        name = commit_identity.get("name") if isinstance(commit_identity, dict) else None
        email = commit_identity.get("email") if isinstance(commit_identity, dict) else None
        if not isinstance(name, str) or not name.strip() or not isinstance(email, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("trusted commit identity must include a name and verified email")
    expected_key = idempotency_key_for_preview(preview)
    if idempotency_key != expected_key:
        raise ValueError("idempotency key does not match the immutable Preview payload")

    with use_github_api_client(github_api_client):
        result = create_update_pr(
            target_repository,
            source_repository,
            source_commit,
            Path(source_root),
            expected_plan_digest=plan_digest,
            expected_destination_base_sha=destination_base_sha,
            gateway_child_result=gateway_child_result,
            commit_identity=commit_identity,
            existing_pr_context=existing_pr_context,
            idempotency_key=expected_key,
        )

    status = str(result.get("status", "ERROR"))
    response: ApplyResult = {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "status": status,
        "target_repository": target_repository,
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": destination_base_sha,
        "plan_digest": plan_digest,
        "idempotency_key": expected_key,
        "no_writes": status not in ("PULL_REQUEST_CREATED", "EXISTING_PR", "EXISTING_PR_UPDATED"),
        "writes_performed": status in ("PULL_REQUEST_CREATED", "EXISTING_PR_UPDATED"),
        "result": result,
    }
    for key in ("pull_request_url", "pull_request_number", "head_sha", "verified_paths"):
        if key in result:
            response[key] = result[key]
    if status in ("PULL_REQUEST_CREATED", "EXISTING_PR", "EXISTING_PR_UPDATED", "EXISTING_PR_ALREADY_UPDATED"):
        if not isinstance(result.get("head_sha"), str) or not _SHA40.fullmatch(result["head_sha"]):
            raise RuntimeError("successful Apply did not return a verified immutable PR head SHA")
        if not isinstance(result.get("verified_paths"), list):
            raise RuntimeError("successful Apply did not return the exact read-back path set")
        if not isinstance(result.get("pull_request_url"), str) or not result["pull_request_url"].startswith("https://github.com/"):
            raise RuntimeError("successful Apply did not return a canonical GitHub PR URL")
    return response
