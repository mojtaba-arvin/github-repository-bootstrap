#!/usr/bin/env python3
"""Transport-neutral request and plan-digest helpers for Bootstrap adoption."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

CONTRACT_VERSION = 1
SOURCE_REPOSITORY = "mojtaba-arvin/github-repository-bootstrap"
PROFILE = "standard-agent"
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")

# Volatile transport fields and display metadata are intentionally excluded.
PLAN_FIELDS = (
    "status",
    "operations",
    "source_verification",
    "adopt_identical",
    "preserved_destination_paths",
    "conflicts",
    "summary",
)


def _require(value: Any, condition: bool, message: str) -> Any:
    if not condition:
        raise ValueError(message)
    return value


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize a JSON value deterministically and reject non-JSON numbers."""
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("value is not canonical JSON data") from exc


def canonical_plan_document(
    *,
    target_repository: str,
    default_branch: str,
    destination_base_sha: str,
    source_repository: str,
    source_commit: str,
    profile: str,
    plan: dict[str, Any],
    requested_outcome: str = "pr_only",
) -> dict[str, Any]:
    """Build the exact immutable plan identity shared by every execution adapter."""
    _require(target_repository, isinstance(target_repository, str) and REPOSITORY_RE.fullmatch(target_repository), "target repository must be owner/name")
    _require(default_branch, isinstance(default_branch, str) and bool(default_branch) and len(default_branch) <= 255, "default branch is invalid")
    _require(destination_base_sha, isinstance(destination_base_sha, str) and SHA_RE.fullmatch(destination_base_sha), "destination base SHA must be a full lowercase 40-character SHA")
    _require(source_repository, source_repository == SOURCE_REPOSITORY, "source repository is not the canonical Bootstrap repository")
    _require(source_commit, isinstance(source_commit, str) and SHA_RE.fullmatch(source_commit), "source commit must be a full lowercase 40-character SHA")
    _require(profile, profile == PROFILE, "unsupported adoption profile")
    _require(requested_outcome, requested_outcome in ("pr_only", "merge_if_authorized"), "unsupported requested outcome")
    _require(plan, isinstance(plan, dict) and all(field in plan for field in PLAN_FIELDS), "plan is missing canonical fields")

    operations = plan["operations"]
    _require(operations, isinstance(operations, list), "plan operations must be a list")
    operation_paths = [item.get("path") for item in operations if isinstance(item, dict)]
    _require(operation_paths, len(operation_paths) == len(operations), "plan operations must contain objects")
    _require(operation_paths, operation_paths == sorted(operation_paths), "plan operations must be sorted by path")

    document = {
        "contract_version": CONTRACT_VERSION,
        "target": {
            "repository": target_repository,
            "default_branch": default_branch,
            "destination_base_sha": destination_base_sha,
        },
        "source": {
            "repository": source_repository,
            "commit": source_commit,
        },
        "profile": profile,
        "requested_outcome": requested_outcome,
        "plan": {field: plan[field] for field in PLAN_FIELDS},
    }
    canonical_json_bytes(document)
    return document


def plan_digest(document: dict[str, Any]) -> str:
    """Return SHA-256 for a canonical execution-plan document."""
    _require(document, isinstance(document, dict) and document.get("contract_version") == CONTRACT_VERSION, "unsupported adoption contract version")
    return hashlib.sha256(canonical_json_bytes(document)).hexdigest()


def build_preview_request(
    target_repository: str,
    source_commit: str,
    requested_outcome: str = "pr_only",
) -> dict[str, Any]:
    """Build a strict read-only Preview request."""
    _require(target_repository, isinstance(target_repository, str) and REPOSITORY_RE.fullmatch(target_repository), "target repository must be owner/name")
    _require(source_commit, isinstance(source_commit, str) and SHA_RE.fullmatch(source_commit), "source commit must be a full lowercase 40-character SHA")
    _require(requested_outcome, requested_outcome in ("pr_only", "merge_if_authorized"), "unsupported requested outcome")
    return {
        "contract_version": CONTRACT_VERSION,
        "operation": "preview",
        "requested_outcome": requested_outcome,
        "target": {"repository": target_repository},
        "source": {"repository": SOURCE_REPOSITORY, "commit": source_commit},
        "profile": PROFILE,
    }


def build_apply_request(
    *,
    target_repository: str,
    destination_base_sha: str,
    source_commit: str,
    digest: str,
    idempotency_key: str,
    requested_outcome: str = "pr_only",
) -> dict[str, Any]:
    """Build an Apply request bound to one exact Preview and one idempotency key."""
    _require(target_repository, isinstance(target_repository, str) and REPOSITORY_RE.fullmatch(target_repository), "target repository must be owner/name")
    _require(destination_base_sha, isinstance(destination_base_sha, str) and SHA_RE.fullmatch(destination_base_sha), "destination base SHA must be a full lowercase 40-character SHA")
    _require(source_commit, isinstance(source_commit, str) and SHA_RE.fullmatch(source_commit), "source commit must be a full lowercase 40-character SHA")
    _require(digest, isinstance(digest, str) and DIGEST_RE.fullmatch(digest), "plan digest must be a full lowercase SHA-256 digest")
    _require(idempotency_key, isinstance(idempotency_key, str) and IDEMPOTENCY_RE.fullmatch(idempotency_key), "idempotency key must be 8-128 safe characters")
    _require(requested_outcome, requested_outcome in ("pr_only", "merge_if_authorized"), "unsupported requested outcome")
    return {
        "contract_version": CONTRACT_VERSION,
        "operation": "apply",
        "requested_outcome": requested_outcome,
        "target": {
            "repository": target_repository,
            "destination_base_sha": destination_base_sha,
        },
        "source": {"repository": SOURCE_REPOSITORY, "commit": source_commit},
        "profile": PROFILE,
        "plan_digest": digest,
        "idempotency_key": idempotency_key,
    }
