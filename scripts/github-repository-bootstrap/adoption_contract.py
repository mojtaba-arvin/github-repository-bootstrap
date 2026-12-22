#!/usr/bin/env python3
"""Transport-neutral request and plan-digest helpers for Bootstrap adoption."""
from __future__ import annotations

from hash_validation import verified_sha256
from adoption_reconciliation import (
    GATEWAY_CAPABILITY_BASES,
    GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID,
    GATEWAY_CAPABILITIES_BASE_COMMIT,
    GATEWAY_CAPABILITIES_BASE_SHA256,
    KNOWN_MIGRATIONS,
    GATEWAY_ROUTING_START,
    GATEWAY_ROUTING_END,
    KNOWN_LEGACY_GATEWAY_REFS,
    reconcile_file,
)
import base64
import copy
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
    "agents_integration",
    "ownership",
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
    gateway_source: dict[str, Any],
    profile: str,
    plan: dict[str, Any],
    requested_outcome: str = "pr_only",
    existing_pr: dict[str, Any] | None = None,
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
    child_validation = plan.get("gateway_child_validation")
    _require(child_validation, isinstance(child_validation, dict) and child_validation.get("status") == "READY" and child_validation.get("mode") == "BOOTSTRAP_CHILD", "a verified Gateway BOOTSTRAP_CHILD result is required before digesting the plan")
    agents_integration = plan.get("agents_integration")
    _require(agents_integration, isinstance(agents_integration, dict) and agents_integration.get("status") == "READY", "verified AGENTS.md integration evidence is required before digesting the plan")
    _require(plan.get("ownership"), isinstance(plan.get("ownership"), dict), "composite ownership evidence is required before digesting the plan")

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
    if "manifest_update" in plan:
        document["manifest_update"] = copy.deepcopy(plan["manifest_update"])
    if existing_pr is not None:
        required_existing_pr = {
            "pull_request_number", "tracking_issue_number", "head_branch", "head_sha",
            "base_branch", "destination_base_sha", "merge_base_sha", "base_is_ancestor",
            "merge_policy", "pr_delta",
        }
        _require(existing_pr, isinstance(existing_pr, dict) and set(existing_pr) == required_existing_pr, "existing PR binding is incomplete")
        _require(existing_pr.get("pull_request_number"), type(existing_pr.get("pull_request_number")) is int and existing_pr["pull_request_number"] > 0, "existing PR number is invalid")
        _require(existing_pr.get("tracking_issue_number"), type(existing_pr.get("tracking_issue_number")) is int and existing_pr["tracking_issue_number"] > 0, "tracking Issue number is invalid")
        _require(existing_pr.get("head_branch"), isinstance(existing_pr.get("head_branch"), str) and bool(existing_pr["head_branch"]), "existing PR head branch is invalid")
        for field in ("head_sha", "destination_base_sha", "merge_base_sha"):
            _require(existing_pr.get(field), isinstance(existing_pr.get(field), str) and SHA_RE.fullmatch(existing_pr[field]), f"existing PR {field} is invalid")
        _require(existing_pr.get("base_branch"), isinstance(existing_pr.get("base_branch"), str) and bool(existing_pr["base_branch"]), "existing PR base branch is invalid")
        _require(existing_pr.get("base_is_ancestor"), type(existing_pr.get("base_is_ancestor")) is bool, "existing PR base ancestry flag is invalid")
        merge_policy = existing_pr.get("merge_policy")
        required_merge_policy = {"allowed_merge_methods", "required_linear_history", "applicable_ruleset_ids"}
        _require(merge_policy, isinstance(merge_policy, dict) and set(merge_policy) == required_merge_policy, "existing PR merge policy is invalid")
        allowed_methods = merge_policy.get("allowed_merge_methods")
        _require(allowed_methods, isinstance(allowed_methods, list) and all(isinstance(method, str) and method in {"merge", "squash", "rebase"} for method in allowed_methods) and len(allowed_methods) == len(set(allowed_methods)), "existing PR allowed merge methods are invalid")
        _require(merge_policy.get("required_linear_history"), type(merge_policy.get("required_linear_history")) is bool, "existing PR linear-history policy is invalid")
        ruleset_ids = merge_policy.get("applicable_ruleset_ids")
        _require(ruleset_ids, isinstance(ruleset_ids, list) and all(type(value) is int and value > 0 for value in ruleset_ids) and len(ruleset_ids) == len(set(ruleset_ids)), "existing PR applicable ruleset IDs are invalid")
        _require(existing_pr.get("pr_delta"), isinstance(existing_pr.get("pr_delta"), list), "existing PR merge evidence is invalid")
        document["existing_pr"] = copy.deepcopy(existing_pr)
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
    *,
    destination_base_sha: str,
) -> dict[str, Any]:
    """Combine normalized Bootstrap and Gateway child plans with strict path ownership."""
    _require(destination_base_sha, isinstance(destination_base_sha, str) and SHA_RE.fullmatch(destination_base_sha), "destination base SHA must be a full lowercase 40-character SHA")
    required = set(PLAN_FIELDS) - {"reconciliation_evidence", "gateway_child_validation", "agents_integration", "ownership"}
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
            values.add(path)
        return values

    bootstrap_paths = path_set(bootstrap_plan)
    gateway_paths = path_set(gateway_plan)
    gateway_child_validation = gateway_plan.get("gateway_child_validation")
    _require(gateway_child_validation, isinstance(gateway_child_validation, dict) and gateway_child_validation.get("mode") == "BOOTSTRAP_CHILD", "Gateway child plan must carry a BOOTSTRAP_CHILD result")
    for child_file in gateway_child_validation.get("files", []):
        if isinstance(child_file, dict) and isinstance(child_file.get("path"), str):
            gateway_paths.add(child_file["path"])
    overlaps = sorted(bootstrap_paths & gateway_paths)
    bootstrap_preserved_owners = bootstrap_plan.get("preserved_destination_owners", {})
    gateway_file_owners = {
        item["path"]: item.get("owner", "externally-managed")
        for item in gateway_child_validation.get("files", [])
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }
    preserved_overlaps = sorted(
        path for path in overlaps
        if isinstance(bootstrap_preserved_owners, dict)
        and bootstrap_preserved_owners.get(path) in ("owner-managed", "repository-owned")
        and gateway_file_owners.get(path) == bootstrap_preserved_owners.get(path)
    )
    conflicting_overlaps = sorted(set(overlaps) - set(preserved_overlaps))
    reconciliation_evidence = sorted(
        bootstrap_plan.get("reconciliation_evidence", []) + gateway_plan.get("reconciliation_evidence", []),
        key=lambda item: (item.get("path", ""), item.get("kind", "")),
    )
    conflicts = list(bootstrap_plan["conflicts"]) + list(gateway_plan["conflicts"])
    if bootstrap_plan.get("status") != "READY" and not bootstrap_plan["conflicts"]:
        conflicts.append({"path": "", "reason": "BOOTSTRAP_CHILD_PLAN_BLOCKED"})
    if gateway_plan.get("status") != "READY" and not gateway_plan["conflicts"]:
        conflicts.append({"path": "", "reason": "GATEWAY_CHILD_PLAN_BLOCKED"})
    if gateway_child_validation.get("status") != "READY":
        conflicts.append({"path": "", "reason": "GATEWAY_CHILD_RESULT_NOT_VERIFIED"})
    conflicts.extend({
        "path": path,
        "reason": "BOOTSTRAP_GATEWAY_OWNERSHIP_OVERLAP",
        "source_sha256": None,
        "destination_sha256": None,
    } for path in conflicting_overlaps)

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
        - set(conflicting_overlaps)
        | set(preserved_overlaps)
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
        "destination_base_sha": destination_base_sha,
        "operations": operations if not blocked else [],
        "source_verification": source_checks,
        "destination_verification": destination_checks,
        "adopt_identical": adopt_identical,
        "reconciliation_evidence": reconciliation_evidence,
        "gateway_child_validation": gateway_child_validation,
        "agents_integration": bootstrap_plan.get("agents_integration", {"status": "MISSING"}),
        "ownership": {
            "bootstrap_paths": sorted(bootstrap_paths),
            "gateway_paths": sorted(gateway_paths),
            "bootstrap_owners": dict(bootstrap_preserved_owners) | {
                item["path"]: item.get("owner", "bootstrap-managed")
                for item in bootstrap_plan.get("operations", []) + bootstrap_plan.get("adopt_identical", [])
                if isinstance(item, dict) and isinstance(item.get("path"), str)
            } | {
                item["path"]: item.get("owner", "bootstrap-managed")
                for item in bootstrap_plan.get("reconciliation_evidence", [])
                if isinstance(item, dict) and isinstance(item.get("path"), str)
            },
            "gateway_owners": {
                item["path"]: item.get("owner", "externally-managed")
                for item in gateway_child_validation.get("files", [])
                if isinstance(item, dict) and isinstance(item.get("path"), str)
            },
            "overlaps": overlaps,
            "preserved_overlaps": preserved_overlaps,
            "conflicting_overlaps": conflicting_overlaps,
        },
        "preserved_destination_paths": preserved,
        "conflicts": conflicts,
        "summary": {
            "create": len(operations) if not blocked else 0,
            "adopt_identical": len(adopt_identical) if not blocked else 0,
            "preserved": len(preserved),
            "conflicts": len(conflicts),
        },
    }


def _manifest_proves_gateway_capability_reconciliation_base(
    *,
    target_manifest: dict[str, Any],
    existing_capability: bytes,
    child_bundle_files: dict[str, Any],
    previous_metadata: dict[str, Any],
) -> bool:
    """Verify a customized installed file against its exact manifest-recorded immutable base."""
    path = ".github/agent-capabilities.md"
    desired_state = target_manifest.get("desired_state")
    managed_paths = desired_state.get("managed_paths") if isinstance(desired_state, dict) else None
    record = managed_paths.get(path) if isinstance(managed_paths, dict) else None
    reconciliation = record.get("reconciliation") if isinstance(record, dict) else None
    if not isinstance(record, dict) or not isinstance(reconciliation, dict):
        return False
    current_digest = verified_sha256(existing_capability)
    migration_id = reconciliation.get("migration_id")
    exact_v2_alias = (
        migration_id == "gateway-capabilities-v2"
        and previous_metadata.get("source_path") == "migration-bases/gateway-capabilities-v2.md"
        and previous_metadata.get("sha256") == GATEWAY_CAPABILITIES_BASE_SHA256
    )
    migration_matches = (
        migration_id == previous_metadata.get("migration_id")
        or (migration_id in KNOWN_MIGRATIONS and exact_v2_alias)
    )
    return (
        record.get("owner") == "externally-managed"
        and record.get("sha256") == current_digest
        and child_bundle_files.get(path) == current_digest
        and reconciliation.get("version") == 1
        and migration_matches
        and reconciliation.get("base_source_path") == previous_metadata.get("source_path")
        and reconciliation.get("base_sha256") == previous_metadata.get("sha256")
    )


def select_gateway_capability_base(
    *,
    gateway_source: dict[str, Any],
    destination_files: dict[str, bytes],
    capability_bases: dict[str, bytes],
    routing_document_bases: dict[str, bytes] | None = None,
    target_manifest: dict[str, Any] | None = None,
) -> tuple[bytes | None, str | None]:
    """Select the exact historical child-document base from attested destination provenance."""
    routing_document_bases = routing_document_bases or {}
    existing_capability = destination_files.get(".github/agent-capabilities.md")
    existing_lock = destination_files.get(".github/agent-gateway-skill.json")
    if existing_lock is None:
        if existing_capability is not None:
            policy_bytes = destination_files.get(".github/agent-policy.json")
            try:
                legacy_policy = json.loads(policy_bytes.decode("utf-8")) if policy_bytes is not None else None
            except (UnicodeDecodeError, json.JSONDecodeError):
                legacy_policy = None
            legacy_ref = legacy_policy.get("gateway_ref") if isinstance(legacy_policy, dict) else None
            legacy_metadata = GATEWAY_CAPABILITY_BASES.get(legacy_ref) if isinstance(legacy_ref, str) else None
            legacy_base = capability_bases.get(legacy_ref) if isinstance(legacy_ref, str) else None
            if (
                legacy_metadata is not None
                and isinstance(legacy_base, bytes)
                and existing_capability == legacy_base
                and verified_sha256(legacy_base) == legacy_metadata["sha256"]
            ):
                return legacy_base, legacy_ref

            # For a recognized lockless legacy install, a custom capability
            # document with no managed routing boundary can be migrated safely
            # by appending the manifest-pinned v2 section. Never infer a base
            # when a locator, partial marker, or customized routing heading exists.
            if (
                legacy_ref in KNOWN_LEGACY_GATEWAY_REFS
                and destination_files.get(".github/agent-gateway.json") is None
            ):
                try:
                    legacy_text = existing_capability.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: custom capability document is not UTF-8") from exc
                has_routing_boundary = (
                    "## Required operation routing" in legacy_text
                    or GATEWAY_ROUTING_START in legacy_text
                    or GATEWAY_ROUTING_END in legacy_text
                )
                migration_metadata = GATEWAY_CAPABILITY_BASES.get(GATEWAY_CAPABILITIES_BASE_COMMIT)
                migration_base = capability_bases.get(GATEWAY_CAPABILITIES_BASE_COMMIT)
                if (
                    not has_routing_boundary
                    and isinstance(migration_base, bytes)
                    and migration_metadata is not None
                    and verified_sha256(migration_base) == migration_metadata["sha256"]
                ):
                    return migration_base, GATEWAY_CAPABILITIES_BASE_COMMIT
            raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: lockless legacy capability content and policy pin do not match a registered immutable base")
        candidate = gateway_source.get("commit")
        if candidate in capability_bases:
            return capability_bases[candidate], candidate
        return None, candidate if isinstance(candidate, str) else None

    try:
        lock = json.loads(existing_lock.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination Skill lock is invalid") from exc
    lock_source = lock.get("source") if isinstance(lock, dict) else None
    base_commit = lock_source.get("ref") if isinstance(lock_source, dict) else None
    if not isinstance(base_commit, str) or not SHA_RE.fullmatch(base_commit):
        raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination Skill lock has no immutable source ref")

    locator_bytes = destination_files.get(".github/agent-gateway.json")
    if locator_bytes is None:
        raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination Skill lock has no matching Gateway locator")
    try:
        locator = json.loads(locator_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination Gateway locator is invalid") from exc
    legacy_locator = (
        isinstance(locator, dict)
        and set(locator) == {"schema_version", "gateway_repository", "gateway_ref"}
        and locator.get("schema_version") == 1
        and locator.get("gateway_repository") == gateway_source.get("repository")
        and locator.get("gateway_ref") == base_commit
    )
    if (
        not isinstance(locator, dict)
        or locator.get("schema_version") != 1
        or locator.get("gateway_repository") != gateway_source.get("repository")
        or locator.get("gateway_ref") != base_commit
        or (
            not legacy_locator
            and (
                locator.get("gateway_repository_id") != gateway_source.get("repository_id")
                or locator.get("gateway_app_id") != gateway_source.get("app_id")
                or locator.get("gateway_visibility") != gateway_source.get("visibility")
            )
        )
        or not isinstance(lock, dict)
        or lock.get("schema_version") != 1
        or lock.get("document_type") != "gateway_agent_skill_lock"
        or lock.get("skill") != "github-agent-gateway"
        or not isinstance(lock_source, dict)
        or (not legacy_locator and locator.get("gateway_skill_version") != lock.get("version"))
        or lock_source.get("repository_config") != ".github/agent-gateway.json"
        or lock_source.get("repository_field") != "gateway_repository"
        or lock_source.get("ref_field") != "gateway_ref"
        or lock_source.get("version_file") != "VERSION"
        or lock_source.get("path") != "skills/github-agent-gateway/SKILL.md"
        or (
            legacy_locator
            and lock.get("version") != GATEWAY_CAPABILITY_BASES.get(base_commit, {}).get("version")
        )
    ):
        raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination locator and Skill lock disagree")

    if isinstance(target_manifest, dict):
        verification = target_manifest.get("verification")
        evidence = verification.get("evidence") if isinstance(verification, dict) else None
        qualification = evidence.get("gateway_instance_qualification") if isinstance(evidence, dict) else None
        attestation = qualification.get("attestation") if isinstance(qualification, dict) else None
        attested_gateway = attestation.get("gateway") if isinstance(attestation, dict) else None
        attested_source = attestation.get("source") if isinstance(attestation, dict) else None
        attested_routing = attested_source.get("routing_document") if isinstance(attested_source, dict) else None
        attested_target = attestation.get("target") if isinstance(attestation, dict) else None
        readback = evidence.get("gateway_installation_readback") if isinstance(evidence, dict) else None
        readback_checks = readback.get("checks") if isinstance(readback, dict) else None
        attested_ref = attested_gateway.get("ref") if isinstance(attested_gateway, dict) else None
        attested_sha = attested_routing.get("sha256") if isinstance(attested_routing, dict) else None
        route_metadata = GATEWAY_CAPABILITY_BASES.get(attested_ref) if isinstance(attested_ref, str) else None
        current_metadata = GATEWAY_CAPABILITY_BASES.get(base_commit)
        route_base = routing_document_bases.get(attested_ref) if isinstance(attested_ref, str) else None
        target_gateway = target_manifest.get("gateway")
        target_identity = target_manifest.get("identity")
        target_repository_id = target_identity.get("repository_id") if isinstance(target_identity, dict) else None
    # The child bundle can retain a previous capability document while the
    # destination locator and lock have advanced independently. Select the
    # previous document base only when the child-bundle source, qualification,
    # previous-ref digest, and current locator/lock are each independently exact.
    if isinstance(existing_capability, bytes) and isinstance(target_manifest, dict):
        target_gateway = target_manifest.get("gateway")
        child_bundle = target_gateway.get("child_bundle") if isinstance(target_gateway, dict) else None
        manifest_gateway_ref = target_gateway.get("commit") if isinstance(target_gateway, dict) else None
        manifest_gateway_version = target_gateway.get("skill_version") if isinstance(target_gateway, dict) else None
        manifest_metadata = GATEWAY_CAPABILITY_BASES.get(manifest_gateway_ref) if isinstance(manifest_gateway_ref, str) else None
        verification = target_manifest.get("verification")
        evidence = verification.get("evidence") if isinstance(verification, dict) else None
        qualification = evidence.get("gateway_instance_qualification") if isinstance(evidence, dict) else None
        previous_ref = qualification.get("previous_gateway_ref") if isinstance(qualification, dict) else None
        previous_version = qualification.get("previous_gateway_skill_version") if isinstance(qualification, dict) else None
        previous_metadata = GATEWAY_CAPABILITY_BASES.get(previous_ref) if isinstance(previous_ref, str) else None
        previous_base = capability_bases.get(previous_ref) if isinstance(previous_ref, str) else None
        child_files = child_bundle.get("files") if isinstance(child_bundle, dict) else None
        current_metadata = GATEWAY_CAPABILITY_BASES.get(base_commit)
        if (
            isinstance(child_bundle, dict)
            and child_bundle.get("status") == "INSTALLED_QUALIFIED"
            and isinstance(manifest_metadata, dict)
            and manifest_metadata.get("version") == manifest_gateway_version
            and child_bundle.get("source_commit") == manifest_gateway_ref
            and child_bundle.get("skill_version") == manifest_gateway_version
            and isinstance(qualification, dict)
            and qualification.get("status") == "GATEWAY_INSTANCE_QUALIFIED"
            and qualification.get("gateway_ref") == manifest_gateway_ref
            and qualification.get("gateway_skill_version") == manifest_gateway_version
            and qualification.get("attestation_sha256") == child_bundle.get("qualification_attestation_sha256")
            and isinstance(previous_metadata, dict)
            and previous_ref != manifest_gateway_ref
            and previous_metadata.get("version") == previous_version
            and isinstance(previous_base, bytes)
            and isinstance(child_files, dict)
            and verified_sha256(previous_base) == previous_metadata.get("sha256")
            and (
                child_files.get(".github/agent-capabilities.md") == previous_metadata.get("sha256")
                or _manifest_proves_gateway_capability_reconciliation_base(
                    target_manifest=target_manifest,
                    existing_capability=existing_capability,
                    child_bundle_files=child_files,
                    previous_metadata=previous_metadata,
                )
            )
            and isinstance(current_metadata, dict)
            and lock.get("version") == current_metadata.get("version")
            and locator.get("gateway_skill_version") == current_metadata.get("version")
        ):
            return previous_base, previous_ref

        if (
            isinstance(child_bundle, dict)
            and child_bundle.get("status") == "INSTALLED_QUALIFIED"
            and isinstance(qualification, dict)
            and qualification.get("status") == "GATEWAY_INSTANCE_QUALIFIED"
            and qualification.get("previous_gateway_ref") is not None
        ):
            raise ValueError("GATEWAY_CAPABILITY_BASE_AMBIGUOUS: explicit previous Gateway provenance did not match the immutable child bundle")

        if (
            isinstance(existing_capability, bytes)
            and isinstance(route_base, bytes)
            and isinstance(route_metadata, dict)
            and attested_ref == base_commit
            and isinstance(current_metadata, dict)
            and lock.get("version") == current_metadata.get("version")
            and locator.get("gateway_skill_version") == current_metadata.get("version")
            and route_metadata.get("routing_document_sha256") == attested_sha
            and verified_sha256(route_base) == attested_sha
            and verified_sha256(existing_capability) == attested_sha
            and isinstance(attested_gateway, dict)
            and isinstance(target_gateway, dict)
            and target_gateway.get("commit") == attested_ref
            and attested_gateway.get("repository") == gateway_source.get("repository")
            and attested_gateway.get("repository_id") == gateway_source.get("repository_id")
            and attested_gateway.get("visibility") == gateway_source.get("visibility")
            and isinstance(attested_target, dict)
            and attested_target.get("repository") == target_manifest.get("repository")
            and (target_repository_id is None or attested_target.get("repository_id") == target_repository_id)
            and isinstance(readback_checks, dict)
            and readback_checks.get("capabilities_sha256_matches_manifest") == attested_sha
        ):
            return route_base, attested_ref

    metadata = GATEWAY_CAPABILITY_BASES.get(base_commit)
    if metadata is None and base_commit == gateway_source.get("commit") and lock.get("version") == gateway_source.get("version") and locator.get("gateway_skill_version") == gateway_source.get("version"):
        return None, base_commit

    if metadata is not None and lock.get("version") == metadata["version"] and locator.get("gateway_skill_version") == metadata["version"]:
        return capability_bases[base_commit], base_commit

    # A stale but internally consistent locator/lock may lag behind a separately
    # migrated capability document. Resolve only by exact bytes against the
    # immutable bases pinned in this Bootstrap source; never by version/name or
    # partial-text similarity. Multiple historical refs may intentionally share
    # one byte-identical snapshot. They are equivalent only when their registered
    # migration IDs also agree; choose a deterministic representative for that
    # content identity rather than pretending to identify the original ref.
    if isinstance(existing_capability, bytes):
        destination_digest = verified_sha256(existing_capability)
        matches = [
            (candidate_commit, candidate_base, candidate_metadata.get("migration_id"))
            for candidate_commit, candidate_metadata in GATEWAY_CAPABILITY_BASES.items()
            if isinstance(candidate_base := capability_bases.get(candidate_commit), bytes)
            and candidate_metadata.get("sha256") == destination_digest
            and candidate_base == existing_capability
            and verified_sha256(candidate_base) == candidate_metadata.get("sha256")
        ]
        if matches:
            migration_ids = {item[2] for item in matches}
            base_contents = {item[1] for item in matches}
            if len(migration_ids) == 1 and len(base_contents) == 1 and None not in migration_ids:
                representative = min(item[0] for item in matches)
                return existing_capability, representative
            raise ValueError("GATEWAY_CAPABILITY_BASE_AMBIGUOUS: exact destination bytes map to incompatible registered migration bases")

    if metadata is None:
        raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination Gateway ref has no verified immutable migration base")
    raise ValueError("GATEWAY_CAPABILITY_BASE_UNKNOWN: destination lock version does not match its immutable source")


def _is_exact_lockless_legacy_locator(
    *,
    existing_doc: dict[str, Any] | None,
    destination_files: dict[str, bytes],
    capability_base_commit: str | None,
    gateway_source: dict[str, Any],
) -> bool:
    """Accept only the exact two-field locator when its legacy policy pin is verified."""
    metadata = GATEWAY_CAPABILITY_BASES.get(capability_base_commit) if capability_base_commit else None
    if metadata is None or not isinstance(existing_doc, dict):
        return False
    if set(existing_doc) == {"schema_version", "gateway_repository", "gateway_ref"}:
        if (
            existing_doc.get("schema_version") != 1
            or existing_doc.get("gateway_repository") != gateway_source.get("repository")
            or existing_doc.get("gateway_ref") != capability_base_commit
        ):
            return False
        lock_bytes = destination_files.get(".github/agent-gateway-skill.json")
        try:
            lock = json.loads(lock_bytes.decode("utf-8")) if lock_bytes is not None else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        source = lock.get("source") if isinstance(lock, dict) else None
        return (
            isinstance(lock, dict)
            and lock.get("schema_version") == 1
            and lock.get("document_type") == "gateway_agent_skill_lock"
            and lock.get("skill") == "github-agent-gateway"
            and lock.get("version") == metadata["version"]
            and isinstance(source, dict)
            and source.get("repository_config") == ".github/agent-gateway.json"
            and source.get("repository_field") == "gateway_repository"
            and source.get("ref_field") == "gateway_ref"
            and source.get("ref") == capability_base_commit
            and source.get("path") == "skills/github-agent-gateway/SKILL.md"
            and source.get("version_file") == "VERSION"
        )
    if (
        set(existing_doc) != {"schema_version", "gateway_repository"}
        or existing_doc.get("schema_version") != 1
        or existing_doc.get("gateway_repository") != gateway_source.get("repository")
    ):
        return False
    policy_bytes = destination_files.get(".github/agent-policy.json")
    try:
        policy = json.loads(policy_bytes.decode("utf-8")) if policy_bytes is not None else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    return isinstance(policy, dict) and policy.get("gateway_ref") == capability_base_commit


def _is_exact_current_gateway_pin(
    *,
    path: str,
    existing_doc: dict[str, Any] | None,
    destination_files: dict[str, bytes],
    gateway_source: dict[str, Any],
) -> bool:
    """Recognize only the exact current Gateway locator/lock identity pair."""
    if not isinstance(existing_doc, dict):
        return False
    if path == ".github/agent-gateway.json":
        expected = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": gateway_source["commit"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": gateway_source["version"],
        }
        if existing_doc != expected:
            return False
        lock_bytes = destination_files.get(".github/agent-gateway-skill.json")
        try:
            lock = json.loads(lock_bytes.decode("utf-8")) if isinstance(lock_bytes, bytes) else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        expected_lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
                "ref": gateway_source["commit"],
            },
            "version": gateway_source["version"],
        }
        return lock == expected_lock
    if path == ".github/agent-gateway-skill.json":
        locator_bytes = destination_files.get(".github/agent-gateway.json")
        try:
            locator = json.loads(locator_bytes.decode("utf-8")) if isinstance(locator_bytes, bytes) else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        return _is_exact_current_gateway_pin(
            path=".github/agent-gateway.json", existing_doc=locator,
            destination_files=destination_files, gateway_source=gateway_source,
        ) and existing_doc == {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
                "ref": gateway_source["commit"],
            },
            "version": gateway_source["version"],
        }
    return False


def build_gateway_child_plan(
    *,
    child_result: dict[str, Any],
    target_repository: str,
    default_branch: str,
    destination_base_sha: str,
    gateway_source: dict[str, str],
    destination_files: dict[str, bytes],
    destination_modes: dict[str, str],
    destination_owners: dict[str, str] | None = None,
    capability_base: bytes | None = None,
    capability_base_commit: str | None = None,
) -> dict[str, Any]:
    """Validate Gateway's read-only BOOTSTRAP_CHILD response and normalize it for composition."""
    destination_owners = destination_owners or {}
    _require(target_repository, isinstance(target_repository, str) and REPOSITORY_RE.fullmatch(target_repository), "target repository must be owner/name")
    _require(destination_base_sha, isinstance(destination_base_sha, str) and SHA_RE.fullmatch(destination_base_sha), "destination base SHA must be immutable")
    _require(gateway_source, isinstance(gateway_source, dict)
        and gateway_source.get("repository") == "mojtaba-arvin/github-agent-gateway"
        and isinstance(gateway_source.get("commit"), str) and SHA_RE.fullmatch(gateway_source["commit"])
        and type(gateway_source.get("repository_id")) is int and gateway_source["repository_id"] > 0
        and gateway_source.get("visibility") in ("public", "private")
        and type(gateway_source.get("app_id")) is int and gateway_source["app_id"] > 0
        and isinstance(gateway_source.get("version"), str) and bool(gateway_source["version"]),
        "pinned Gateway source identity is invalid")
    _require(child_result, isinstance(child_result, dict)
        and child_result.get("schema_version") == 1
        and child_result.get("mode") == "BOOTSTRAP_CHILD"
        and child_result.get("status") == "READY",
        "Gateway child result is missing or not READY")
    qualification_evidence = child_result.get("qualification")
    _require(qualification_evidence, isinstance(qualification_evidence, dict)
        and qualification_evidence.get("qualified") is True
        and qualification_evidence.get("status") == "GATEWAY_INSTANCE_QUALIFIED",
        "Gateway child is missing a successful GH-022 instance qualification")
    qualified_gateway = qualification_evidence.get("gateway")
    qualified_target = qualification_evidence.get("target")
    installation = qualification_evidence.get("installation")
    required_permissions = qualification_evidence.get("required_permissions")
    granted_permissions = installation.get("permissions") if isinstance(installation, dict) else None
    _require(qualification_evidence, isinstance(qualified_gateway, dict)
        and qualified_gateway.get("repository_id") == gateway_source["repository_id"]
        and qualified_gateway.get("repository") == gateway_source["repository"]
        and qualified_gateway.get("visibility") == gateway_source["visibility"]
        and qualified_gateway.get("ref") == gateway_source["commit"]
        and qualified_gateway.get("skill_version") == gateway_source["version"]
        and isinstance(qualified_target, dict)
        and qualified_target.get("repository") == target_repository
        and qualified_target.get("visibility") in ("public", "private", "internal")
        and (gateway_source["visibility"] != "public" or qualified_target.get("visibility") == "public")
        and type(qualified_target.get("repository_id")) is int and qualified_target["repository_id"] > 0
        and isinstance(installation, dict) and installation.get("verified") is True
        and installation.get("app_id") == gateway_source["app_id"]
        and type(installation.get("installation_id")) is int and installation["installation_id"] > 0
        and isinstance(granted_permissions, dict)
        and granted_permissions.get("contents") in ("read", "write", "admin")
        and required_permissions == {"contents": "read"},
        "Gateway instance qualification does not prove the pinned Gateway, exact target, installation, and minimum read-only permission")
    execution = child_result.get("execution")
    _require(execution, isinstance(execution, dict)
        and execution == {
            "creates_issue": False, "creates_branch": False, "creates_commit": False,
            "creates_pull_request": False, "starts_workflow": False, "merges": False,
        }, "Gateway child execution must be strictly read-only")
    qualification = child_result.get("source_qualification")
    _require(qualification, isinstance(qualification, dict)
        and qualification.get("status") == "VERIFIED"
        and qualification.get("repository") == gateway_source["repository"]
        and qualification.get("commit") == gateway_source["commit"]
        and qualification.get("repository_id") == gateway_source["repository_id"]
        and qualification.get("visibility") == gateway_source["visibility"]
        and qualification.get("app_id") == gateway_source["app_id"]
        and qualification.get("version") == gateway_source["version"],
        "Gateway child source qualification is not verified for the pinned source")
    scope = child_result.get("target_scope")
    _require(scope, isinstance(scope, dict)
        and scope.get("status") == "VERIFIED"
        and scope.get("repository") == target_repository
        and scope.get("destination_base_sha") == destination_base_sha
        and scope.get("repository_id") == qualified_target["repository_id"]
        and scope.get("visibility") == qualified_target["visibility"]
        and scope.get("installation_id") == installation["installation_id"],
        "Gateway child target scope does not match the parent Preview")
    target = child_result.get("target")
    _require(target, isinstance(target, dict)
        and target.get("repository") == target_repository
        and target.get("default_branch") == default_branch
        and target.get("destination_base_sha") == destination_base_sha
        and target.get("repository_id") == qualified_target["repository_id"]
        and target.get("visibility") == qualified_target["visibility"],
        "Gateway child target identity differs from the parent Preview")
    source = child_result.get("source")
    _require(source, isinstance(source, dict)
        and source.get("repository") == gateway_source["repository"]
        and source.get("commit") == gateway_source["commit"]
        and source.get("repository_id") == gateway_source["repository_id"]
        and source.get("visibility") == gateway_source["visibility"]
        and source.get("app_id") == gateway_source["app_id"]
        and source.get("version") == gateway_source["version"],
        "Gateway child source does not match the pinned parent config and lock")
    expected = {
        ".github/agent-gateway.json": ("templates/target-agent-gateway.json",),
        ".github/agent-gateway-skill.json": ("templates/target-agent-skill.json",),
        # Only the consumer template is valid; the Gateway repository-root self-document
        # must never be copied into an adopter.
        ".github/agent-capabilities.md": ("templates/agent-capabilities.md",),
    }
    raw_files = child_result.get("files")
    _require(raw_files, isinstance(raw_files, list) and len(raw_files) == len(expected), "Gateway child must return exactly the three Gateway-owned artifacts")
    decoded: dict[str, tuple[bytes, str, str]] = {}
    for item in raw_files:
        _require(item, isinstance(item, dict), "Gateway child file entry must be an object")
        path = item.get("path")
        _require(path, path in expected and path not in decoded, "Gateway child returned an unexpected or duplicate destination")
        source_path = item.get("source_path")
        _require(item.get("source_path"), source_path in expected[path], "Gateway child source path differs from the pinned installation manifest")
        _require(item.get("owner"), item.get("owner") == "externally-managed", "Gateway child file ownership must be externally-managed")
        mode = item.get("mode")
        _require(mode, mode in ("100644", "100755"), "Gateway child file mode is unsafe")
        encoded = item.get("content_base64")
        _require(encoded, isinstance(encoded, str) and bool(encoded), "Gateway child file content is missing")
        try:
            content = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError("Gateway child file content is not valid base64") from exc
        actual = verified_sha256(content)
        _require(item.get("sha256"), item.get("sha256") == actual, "Gateway child file SHA-256 does not match its content")
        decoded[path] = (content, mode, source_path)
    _require(decoded, set(decoded) == set(expected), "Gateway child artifact set is incomplete")

    locator = json.loads(decoded[".github/agent-gateway.json"][0].decode("utf-8"))
    lock = json.loads(decoded[".github/agent-gateway-skill.json"][0].decode("utf-8"))
    _require(locator, isinstance(locator, dict) and locator.get("schema_version") == 1
        and locator.get("gateway_repository") == gateway_source["repository"]
        and locator.get("gateway_ref") == gateway_source["commit"]
        and locator.get("gateway_repository_id") == gateway_source["repository_id"]
        and "gateway_app_id" in locator
        and locator.get("gateway_app_id") == gateway_source["app_id"]
        and locator.get("gateway_visibility") == gateway_source["visibility"]
        and locator.get("gateway_skill_version") == gateway_source["version"],
        "Gateway locator does not match the pinned source identity")
    lock_source = lock.get("source") if isinstance(lock, dict) else None
    _require(lock, isinstance(lock, dict) and isinstance(lock_source, dict)
        and lock.get("schema_version") == 1
        and lock.get("document_type") == "gateway_agent_skill_lock"
        and lock.get("skill") == "github-agent-gateway"
        and lock_source.get("repository_config") == ".github/agent-gateway.json"
        and lock_source.get("repository_field") == "gateway_repository"
        and lock_source.get("ref_field") == "gateway_ref"
        and lock_source.get("version_file") == "VERSION"
        and lock_source.get("ref") == gateway_source["commit"]
        and lock.get("version") == gateway_source["version"]
        and lock_source.get("path") == "skills/github-agent-gateway/SKILL.md",
        "Gateway Skill lock does not match the pinned source identity")
    base_metadata = GATEWAY_CAPABILITY_BASES.get(capability_base_commit) if capability_base_commit else None
    if capability_base is not None:
        _require(capability_base, isinstance(capability_base, bytes)
            and base_metadata is not None
            and verified_sha256(capability_base) in {base_metadata["sha256"], base_metadata.get("routing_document_sha256")},
            "Gateway capability migration base is not a registered immutable revision")
    else:
        _require(capability_base_commit, capability_base_commit is None or capability_base_commit == gateway_source["commit"],
            "Gateway capability migration base ref is invalid")
    existing_lock_bytes = destination_files.get(".github/agent-gateway-skill.json")
    pin_base_commit = capability_base_commit
    if existing_lock_bytes is not None:
        try:
            pin_lock = json.loads(existing_lock_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            pin_base_commit = None
        else:
            pin_source = pin_lock.get("source") if isinstance(pin_lock, dict) else None
            locked_ref = pin_source.get("ref") if isinstance(pin_source, dict) else None
            locked_metadata = GATEWAY_CAPABILITY_BASES.get(locked_ref) if isinstance(locked_ref, str) else None
            pin_base_commit = (
                locked_ref
                if isinstance(locked_metadata, dict) and pin_lock.get("version") == locked_metadata.get("version")
                else None
            )
    pin_base_ref = pin_base_commit if existing_lock_bytes is not None else capability_base_commit
    capability_bytes = decoded[".github/agent-capabilities.md"][0]
    source_metadata = GATEWAY_CAPABILITY_BASES.get(gateway_source["commit"])
    _require(source_metadata, isinstance(source_metadata, dict) and isinstance(source_metadata.get("sha256"), str),
        "Gateway child capability source commit has no registered immutable snapshot")
    _require(capability_bytes, verified_sha256(capability_bytes) == source_metadata["sha256"],
        "Gateway child capability document does not match the pinned immutable source snapshot")
    capability_text = capability_bytes.decode("utf-8")
    heading = "## Required operation routing — do not stop at Connector capability gaps"
    heading_index = capability_text.find(heading)
    _require(heading_index, heading_index >= 0, "pinned Gateway routing section is missing")
    routing_block_sha = verified_sha256(capability_text[heading_index:].rstrip().encode("utf-8"))

    operations: list[dict[str, Any]] = []
    source_verification: list[dict[str, Any]] = []
    destination_verification: list[dict[str, Any]] = []
    adopt_identical: list[dict[str, Any]] = []
    reconciliation_evidence: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    validation_files: list[dict[str, Any]] = []
    for path in sorted(expected):
        content, mode, source_path = decoded[path]
        source_sha = verified_sha256(content)
        source_verification.append({"path": path, "source_path": source_path, "status": "VERIFIED",
            "code": None, "mode": mode, "owner": "externally-managed",
            "expected_sha256": source_sha, "actual_sha256": source_sha})
        existing = destination_files.get(path)
        existing_mode = destination_modes.get(path)
        destination_owner = destination_owners.get(path, "externally-managed")
        migration_id = base_metadata["migration_id"] if path == ".github/agent-capabilities.md" and base_metadata else None
        after_content = content
        action = "create"
        if destination_owner in ("owner-managed", "repository-owned"):
            if not isinstance(existing, bytes) or existing_mode not in ("100644", "100755"):
                conflicts.append({"path": path, "reason": "PRESERVED_DESTINATION_NOT_REGULAR_FILE",
                    "source_sha256": source_sha, "destination_sha256": verified_sha256(existing) if isinstance(existing, bytes) else None})
                destination_verification.append({"path": path, "status": "BLOCKED",
                    "code": "PRESERVED_DESTINATION_NOT_REGULAR_FILE", "expected_sha256": source_sha,
                    "actual_sha256": verified_sha256(existing) if isinstance(existing, bytes) else None, "mode": existing_mode,
                    "owner": destination_owner})
                continue
            after_content = existing
            actual_sha = verified_sha256(existing)
            destination_verification.append({"path": path, "status": "PRESERVED_OWNER_MANAGED" if destination_owner == "owner-managed" else "PRESERVED_REPOSITORY_OWNED",
                "code": "DESTINATION_OWNER_PRESERVED", "expected_sha256": source_sha, "actual_sha256": actual_sha,
                "planned_sha256": actual_sha, "mode": existing_mode, "planned_mode": existing_mode, "owner": destination_owner})
            validation_files.append({"path": path, "source_path": source_path, "owner": destination_owner,
                "source_sha256": source_sha, "source_mode": mode, "before_sha256": actual_sha,
                "before_mode": existing_mode, "after_sha256": actual_sha, "after_mode": existing_mode,
                "migration_id": None, "rationale": "destination ownership is authoritative; preserve exact bytes and mode"})
            continue
        if destination_owner != "externally-managed":
            conflicts.append({"path": path, "reason": "UNSUPPORTED_DESTINATION_OWNER",
                "source_sha256": source_sha, "destination_sha256": verified_sha256(existing) if isinstance(existing, bytes) else None})
            continue
        if existing is None:
            destination_verification.append({"path": path, "status": "ABSENT", "code": None,
                "expected_sha256": source_sha, "actual_sha256": None, "mode": None, "planned_mode": mode})
        elif not isinstance(existing, bytes) or existing_mode not in ("100644", "100755"):
            conflicts.append({"path": path, "reason": "DESTINATION_NOT_REGULAR_FILE",
                "source_sha256": source_sha, "destination_sha256": None})
            destination_verification.append({"path": path, "status": "BLOCKED",
                "code": "DESTINATION_NOT_REGULAR_FILE", "expected_sha256": source_sha,
                "actual_sha256": None, "mode": existing_mode})
        elif verified_sha256(existing) == source_sha:
            if existing_mode == mode:
                adopt_identical.append({"path": path, "source_path": source_path, "mode": mode, "sha256": source_sha, "owner": "externally-managed"})
                destination_verification.append({"path": path, "status": "VERIFIED_IDENTICAL",
                    "code": None, "expected_sha256": source_sha, "actual_sha256": source_sha, "mode": existing_mode})
            else:
                operations.append({"path": path, "source_path": source_path, "mode": mode,
                    "sha256": source_sha, "action": "reconcile_mode",
                    "content_base64": base64.b64encode(content).decode("ascii"), "owner": "externally-managed"})
                reconciliation_evidence.append({"path": path, "version": 1, "migration_id": "mode-only-drift-v1",
                    "owner": "externally-managed", "before_sha256": source_sha, "after_sha256": source_sha,
                    "before_mode": existing_mode, "after_mode": mode,
                    "reason": "identical Gateway-owned bytes with a verified regular-file mode drift"})
                destination_verification.append({"path": path, "status": "MODE_ONLY_DRIFT",
                    "code": None, "expected_sha256": source_sha, "actual_sha256": source_sha,
                    "mode": existing_mode, "planned_sha256": source_sha, "planned_mode": mode})
        elif path == ".github/agent-capabilities.md":
            if capability_base is None:
                if capability_base_commit == gateway_source["commit"]:
                    after_content = existing
                    reconciliation_evidence.append({
                        "path": path, "version": 1, "migration_id": "gateway-capabilities-current-source-v1",
                        "owner": "externally-managed", "before_sha256": verified_sha256(existing),
                        "after_sha256": verified_sha256(existing), "base_sha256": source_sha,
                        "base_source_commit": gateway_source["commit"],
                        "reason": "destination is already pinned to this exact Gateway source; preserve local capability changes",
                    })
                    destination_verification.append({"path": path, "status": "PRESERVED_CUSTOMIZATION",
                        "code": None, "expected_sha256": source_sha, "actual_sha256": verified_sha256(existing),
                        "planned_sha256": verified_sha256(existing), "mode": existing_mode, "planned_mode": existing_mode})
                else:
                    conflicts.append({"path": path, "reason": "GATEWAY_CAPABILITY_BASE_UNKNOWN",
                        "source_sha256": source_sha, "destination_sha256": verified_sha256(existing)})
                    destination_verification.append({"path": path, "status": "BLOCKED",
                        "code": "GATEWAY_CAPABILITY_BASE_UNKNOWN", "expected_sha256": source_sha,
                        "actual_sha256": verified_sha256(existing), "mode": existing_mode})
            else:
                base_sha = verified_sha256(capability_base)
                merged = reconcile_file(path=path, source=content, source_mode=mode,
                    destination=existing, destination_mode=existing_mode, base=capability_base,
                    rule={"version": 1, "migration_id": migration_id, "base_sha256": base_sha},
                    source_sha256=source_metadata["sha256"])
                if merged.get("status") != "READY" or "content" not in merged:
                    conflicts.append({"path": path, "reason": merged.get("reason", merged.get("kind", "THREE_WAY_CONFLICT")),
                        "source_sha256": source_sha, "destination_sha256": verified_sha256(existing)})
                    destination_verification.append({"path": path, "status": "BLOCKED",
                        "code": merged.get("reason", merged.get("kind")), "expected_sha256": source_sha,
                        "actual_sha256": verified_sha256(existing), "mode": existing_mode})
                else:
                    after_content = merged["content"]
                    reconciliation_evidence.append({key: value for key, value in merged.items() if key != "content"}
                        | {"owner": "externally-managed", "base_source_commit": capability_base_commit,
                           "reason": "append only the pinned Gateway routing section; preserve all existing capability content"})
                    if after_content != existing:
                        operations.append({"path": path, "source_path": source_path, "mode": mode,
                            "sha256": verified_sha256(after_content), "action": "replace",
                            "content_base64": base64.b64encode(after_content).decode("ascii"), "owner": "externally-managed"})
                    destination_verification.append({"path": path, "status": "THREE_WAY_MERGED" if after_content != existing else "PRESERVED_CUSTOMIZATION",
                        "code": None, "expected_sha256": source_sha, "actual_sha256": verified_sha256(existing),
                        "planned_sha256": verified_sha256(after_content), "mode": existing_mode, "planned_mode": mode})
        elif path in (".github/agent-gateway.json", ".github/agent-gateway-skill.json"):
            try:
                existing_doc = json.loads(existing.decode("utf-8"))
                candidate_doc = json.loads(content.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                existing_doc = None
                candidate_doc = None
            current_pin_noop = _is_exact_current_gateway_pin(
                path=path, existing_doc=existing_doc,
                destination_files=destination_files, gateway_source=gateway_source,
            )
            if current_pin_noop:
                after_content = existing
                adopt_identical.append({
                    "path": path, "source_path": source_path, "mode": existing_mode,
                    "sha256": verified_sha256(existing), "owner": "externally-managed",
                })
                reconciliation_evidence.append({
                    "path": path, "version": 1, "migration_id": "gateway-current-pin-preserved-v1",
                    "owner": "externally-managed", "before_sha256": verified_sha256(existing),
                    "after_sha256": verified_sha256(existing), "base_source_commit": gateway_source["commit"],
                    "reason": "exact pinned Gateway repository, immutable ref, repository/App identity, visibility, Skill version, and companion lock already match; preserve destination bytes and mode",
                })
                destination_verification.append({
                    "path": path, "status": "CURRENT_PIN_PRESERVED", "code": None,
                    "expected_sha256": source_sha, "actual_sha256": verified_sha256(existing),
                    "planned_sha256": verified_sha256(existing), "mode": existing_mode,
                    "planned_mode": existing_mode,
                })
            else:
                old_metadata = GATEWAY_CAPABILITY_BASES.get(pin_base_ref) if pin_base_ref else None
                safe_pin_update = False
                if old_metadata and isinstance(existing_doc, dict) and isinstance(candidate_doc, dict):
                    if path == ".github/agent-gateway.json":
                        normalized = dict(existing_doc)
                        normalized["gateway_ref"] = candidate_doc.get("gateway_ref")
                        normalized["gateway_skill_version"] = candidate_doc.get("gateway_skill_version")
                        safe_pin_update = (
                            existing_doc.get("gateway_ref") == pin_base_ref
                            and existing_doc.get("gateway_skill_version") == old_metadata["version"]
                            and normalized == candidate_doc
                        )
                        legacy_locator_migration = _is_exact_lockless_legacy_locator(
                            existing_doc=existing_doc,
                            destination_files=destination_files,
                            capability_base_commit=pin_base_ref,
                            gateway_source=gateway_source,
                        )
                        safe_pin_update = safe_pin_update or legacy_locator_migration
                    else:
                        normalized = copy.deepcopy(existing_doc)
                        old_source = normalized.get("source")
                        new_source = candidate_doc.get("source")
                        old_ref = old_source.get("ref") if isinstance(old_source, dict) else None
                        old_version = existing_doc.get("version")
                        if isinstance(old_source, dict) and isinstance(new_source, dict):
                            legacy_pin_fields = (
                                "skill_blob_sha",
                                "capability_catalog_path",
                                "capability_catalog_blob_sha",
                            )
                            legacy_pin_fields_present = any(key in old_source for key in legacy_pin_fields)
                            legacy_pin_fields_valid = True
                            if legacy_pin_fields_present:
                                expected_legacy_pin_fields = {
                                    key: old_metadata.get(key) for key in legacy_pin_fields
                                }
                                legacy_pin_fields_valid = (
                                    all(isinstance(value, str) and value for value in expected_legacy_pin_fields.values())
                                    and all(old_source.get(key) == value for key, value in expected_legacy_pin_fields.items())
                                    and all(key not in new_source for key in legacy_pin_fields)
                                )
                                if legacy_pin_fields_valid:
                                    for key in legacy_pin_fields:
                                        old_source.pop(key, None)
                            old_source["ref"] = new_source.get("ref")
                            normalized["version"] = candidate_doc.get("version")
                            safe_pin_update = (
                                old_ref == pin_base_ref
                                and old_version == old_metadata["version"]
                                and legacy_pin_fields_valid
                                and normalized == candidate_doc
                            )
                            if safe_pin_update and legacy_pin_fields_present:
                                migration_id = GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID
                if safe_pin_update:
                    operations.append({"path": path, "source_path": source_path, "mode": mode,
                        "sha256": source_sha, "action": "replace",
                        "content_base64": base64.b64encode(content).decode("ascii"), "owner": "externally-managed"})
                    reconciliation_evidence.append({
                        "path": path, "version": 1,
                        "migration_id": migration_id or "gateway-generated-pin-update-v1",
                        "owner": "externally-managed", "before_sha256": verified_sha256(existing),
                        "after_sha256": source_sha, "base_source_commit": pin_base_ref,
                        "reason": (
                            "exact minimal legacy locator replaced only after matching policy pin and capability base verification"
                            if path == ".github/agent-gateway.json" and _is_exact_lockless_legacy_locator(
                                existing_doc=existing_doc,
                                destination_files=destination_files,
                                capability_base_commit=pin_base_ref,
                                gateway_source=gateway_source,
                            )
                            else "legacy generated skill/catalog blob pins exactly match the registered RC5 source base and are removed; only the immutable Gateway ref and matching Skill version changed, preserving all other fields"
                            if path == ".github/agent-gateway-skill.json" and migration_id == GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID
                            else "only the immutable Gateway ref and matching Skill version changed; all operator identity fields are preserved"
                        ),
                    })
                    destination_verification.append({"path": path, "status": "GENERATED_FIELDS_UPDATED",
                        "code": None, "expected_sha256": source_sha, "actual_sha256": verified_sha256(existing),
                        "planned_sha256": source_sha, "mode": existing_mode, "planned_mode": mode})
                else:
                    conflicts.append({"path": path, "reason": "GATEWAY_OWNED_DESTINATION_CUSTOMIZED",
                        "source_sha256": source_sha, "destination_sha256": verified_sha256(existing)})
                    destination_verification.append({"path": path, "status": "BLOCKED",
                        "code": "GATEWAY_OWNED_DESTINATION_CUSTOMIZED", "expected_sha256": source_sha,
                        "actual_sha256": verified_sha256(existing), "mode": existing_mode})
        else:
            conflicts.append({"path": path, "reason": "GATEWAY_OWNED_DESTINATION_CUSTOMIZED",
                "source_sha256": source_sha, "destination_sha256": verified_sha256(existing)})
            destination_verification.append({"path": path, "status": "BLOCKED",
                "code": "GATEWAY_OWNED_DESTINATION_CUSTOMIZED", "expected_sha256": source_sha,
                "actual_sha256": verified_sha256(existing), "mode": existing_mode})
        if existing is None:
            operations.append({"path": path, "source_path": source_path, "mode": mode,
                "sha256": verified_sha256(after_content), "action": action,
                "content_base64": base64.b64encode(after_content).decode("ascii"), "owner": "externally-managed"})
        validation_files.append({"path": path, "source_path": source_path, "owner": "externally-managed",
            "source_sha256": source_sha, "source_mode": mode,
            "before_sha256": verified_sha256(existing) if isinstance(existing, bytes) else None,
            "before_mode": existing_mode, "after_sha256": verified_sha256(after_content),
            "after_mode": mode, "migration_id": migration_id,
            "rationale": "Gateway child ownership is isolated from Bootstrap-managed policy and workflow paths"})
    operations.sort(key=lambda item: item["path"])
    blocked = bool(conflicts)
    validation = {
        "status": "BLOCKED" if blocked else "READY",
        "mode": "BOOTSTRAP_CHILD",
        "target": {"repository": target_repository, "default_branch": default_branch,
            "destination_base_sha": destination_base_sha},
        "source": dict(gateway_source),
        "files": validation_files,
        "routing_block_sha256": routing_block_sha,
        "capability_base_commit": capability_base_commit,
        "pin_base_commit": pin_base_ref,
        "capability_base_sha256": base_metadata["sha256"] if base_metadata else None,
        "capability_migration_id": base_metadata["migration_id"] if base_metadata else None,
        "qualification": qualification_evidence,
        "execution": execution,
    }
    return {
        "status": "BLOCKED" if blocked else "READY",
        "operations": operations if not blocked else [],
        "source_verification": source_verification,
        "destination_verification": destination_verification,
        "adopt_identical": adopt_identical,
        "reconciliation_evidence": reconciliation_evidence,
        "gateway_child_validation": validation,
        "preserved_destination_paths": sorted(
            item["path"] for item in destination_verification
            if item.get("status") in ("CURRENT_PIN_PRESERVED", "PRESERVED_OWNER_MANAGED", "PRESERVED_REPOSITORY_OWNED")
        ),
        "conflicts": conflicts,
        "summary": {"create": len(operations) if not blocked else 0,
            "adopt_identical": len(adopt_identical) if not blocked else 0,
            "preserved": 0, "conflicts": len(conflicts)},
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
