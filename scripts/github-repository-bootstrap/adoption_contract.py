#!/usr/bin/env python3
"""Transport-neutral request and plan-digest helpers for Bootstrap adoption."""
from __future__ import annotations

from hash_validation import verified_sha256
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
    "destination_verification",
    "adopt_identical",
    "reconciliation_evidence",
    "gateway_child_validation",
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
    gateway_source: dict[str, str],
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
    _require(
        gateway_source,
        isinstance(gateway_source, dict)
        and isinstance(gateway_source.get("repository"), str)
        and REPOSITORY_RE.fullmatch(gateway_source["repository"])
        and isinstance(gateway_source.get("commit"), str)
        and SHA_RE.fullmatch(gateway_source["commit"])
        and isinstance(gateway_source.get("version"), str)
        and bool(gateway_source["version"]),
        "Gateway source identity requires repository, immutable commit SHA, and version",
    )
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
        "gateway_source": {
            "repository": gateway_source["repository"],
            "commit": gateway_source["commit"],
            "version": gateway_source["version"],
        },
        "profile": profile,
        "requested_outcome": requested_outcome,
        "plan": {field: plan[field] for field in PLAN_FIELDS},
    }
    canonical_json_bytes(document)
    return document


def classify_branch_inventory(
    *,
    branches: list[str],
    open_pr_heads: list[str],
    active_workflow_heads: list[str],
    documented_checkpoints: list[str],
    inventory_complete: bool,
) -> dict[str, Any]:
    """Classify refs from activity evidence without imposing numeric admission limits."""
    _require(branches, isinstance(branches, list) and all(isinstance(item, str) and item for item in branches), "branches must be non-empty names")
    _require(inventory_complete, type(inventory_complete) is bool, "inventory_complete must be boolean")

    names = sorted(set(name for name in branches if name != "main"))
    active_reasons: dict[str, list[str]] = {}
    for reason, refs in (
        ("open_pull_request", open_pr_heads),
        ("active_workflow", active_workflow_heads),
        ("documented_checkpoint", documented_checkpoints),
    ):
        _require(refs, isinstance(refs, list) and all(isinstance(item, str) for item in refs), f"{reason} refs must be a list of branch names")
        for name in refs:
            if name in names:
                active_reasons.setdefault(name, []).append(reason)

    active = [
        {"branch": name, "reasons": sorted(set(active_reasons[name]))}
        for name in names if name in active_reasons
    ]
    if inventory_complete:
        historical = [name for name in names if name not in active_reasons]
        unresolved: list[str] = []
        inventory_status = "COMPLETE"
    else:
        historical = []
        unresolved = [name for name in names if name not in active_reasons]
        inventory_status = "INCOMPLETE"

    return {
        "raw_branch_count": len(names),
        "active": active,
        "active_count": len(active),
        "historical": historical,
        "unresolved": unresolved,
        "inventory_status": inventory_status,
    }


def combine_composite_plan(
    bootstrap_plan: dict[str, Any],
    gateway_plan: dict[str, Any],
) -> dict[str, Any]:
    """Combine normalized Bootstrap and Gateway child plans with strict path ownership."""
    required = set(PLAN_FIELDS) - {"reconciliation_evidence", "gateway_child_validation"}
    for label, candidate in (("Bootstrap", bootstrap_plan), ("Gateway", gateway_plan)):
        _require(candidate, isinstance(candidate, dict) and required.issubset(candidate), f"{label} child plan is missing canonical fields")

    def path_set(candidate: dict[str, Any]) -> set[str]:
        values: set[str] = set()
        for field in ("operations", "adopt_identical"):
            for item in candidate[field]:
                _require(item, isinstance(item, dict) and isinstance(item.get("path"), str), f"{field} entries must include paths")
                values.add(item["path"])
        for path in candidate["preserved_destination_paths"]:
            _require(path, isinstance(path, str) and bool(path), "preserved paths must be non-empty strings")
        return values

    bootstrap_paths = path_set(bootstrap_plan)
    gateway_paths = path_set(gateway_plan)
    overlaps = sorted(bootstrap_paths & gateway_paths)
    gateway_child_validation = gateway_plan.get("gateway_child_validation", {
        "status": gateway_plan.get("status"),
        "source_commit": gateway_plan.get("source_commit"),
    })
    reconciliation_evidence = sorted(
        bootstrap_plan.get("reconciliation_evidence", []) + gateway_plan.get("reconciliation_evidence", []),
        key=lambda item: (item.get("path", ""), item.get("kind", "")),
    )
    conflicts = list(bootstrap_plan["conflicts"]) + list(gateway_plan["conflicts"])
    if bootstrap_plan.get("status") != "READY" and not bootstrap_plan["conflicts"]:
        conflicts.append({"path": "", "reason": "BOOTSTRAP_CHILD_PLAN_BLOCKED"})
    if gateway_plan.get("status") != "READY" and not gateway_plan["conflicts"]:
        conflicts.append({"path": "", "reason": "GATEWAY_CHILD_PLAN_BLOCKED"})
    conflicts.extend({
        "path": path,
        "reason": "BOOTSTRAP_GATEWAY_OWNERSHIP_OVERLAP",
        "source_sha256": None,
        "destination_sha256": None,
    } for path in overlaps)

    operations = [
        item for item in bootstrap_plan["operations"] + gateway_plan["operations"]
        if item.get("path") not in overlaps
    ]
    adopt_identical = [
        item for item in bootstrap_plan["adopt_identical"] + gateway_plan["adopt_identical"]
        if item.get("path") not in overlaps
    ]
    preserved = sorted(
        (set(bootstrap_plan["preserved_destination_paths"]) | set(gateway_plan["preserved_destination_paths"]))
        - set(overlaps)
    )
    source_checks = sorted(
        bootstrap_plan["source_verification"] + gateway_plan["source_verification"],
        key=lambda item: (item.get("path", ""), item.get("source_path", "")),
    )
    destination_checks = sorted(
        bootstrap_plan["destination_verification"] + gateway_plan["destination_verification"],
        key=lambda item: item.get("path", ""),
    )
    conflicts = sorted(conflicts, key=lambda item: (item.get("path", ""), item.get("reason", "")))
    operations.sort(key=lambda item: item["path"])
    adopt_identical.sort(key=lambda item: item["path"])
    blocked = (
        bootstrap_plan.get("status") != "READY"
        or gateway_plan.get("status") != "READY"
        or bool(conflicts)
    )
    return {
        "status": "BLOCKED" if blocked else "READY",
        "operations": operations if not blocked else [],
        "source_verification": source_checks,
        "destination_verification": destination_checks,
        "adopt_identical": adopt_identical,
        "reconciliation_evidence": reconciliation_evidence,
        "gateway_child_validation": gateway_child_validation,
        "preserved_destination_paths": preserved,
        "conflicts": conflicts,
        "summary": {
            "create": len(operations) if not blocked else 0,
            "adopt_identical": len(adopt_identical) if not blocked else 0,
            "preserved": len(preserved),
            "conflicts": len(conflicts),
        },
        "ownership": {
            "bootstrap_paths": sorted(bootstrap_paths),
            "gateway_paths": sorted(gateway_paths),
            "overlaps": overlaps,
        },
    }


def plan_digest(document: dict[str, Any]) -> str:
    """Return SHA-256 for a canonical execution-plan document."""
    _require(document, isinstance(document, dict) and document.get("contract_version") == CONTRACT_VERSION, "unsupported adoption contract version")
    return verified_sha256(canonical_json_bytes(document))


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
