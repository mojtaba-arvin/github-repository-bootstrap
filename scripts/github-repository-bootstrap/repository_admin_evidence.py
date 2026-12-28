"""Record verified post-merge repository-administration evidence and build fleet reports.

This module is pure: it never performs network requests or repository mutations.
Gateway owns exact-target reads and PR transport; this module validates and
normalizes the evidence that Gateway returns.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AUDIT_STATUSES = {"MATCH", "NEEDS_UPDATE", "NOT_CONFIGURED", "FORBIDDEN", "UNKNOWN"}
OBSERVED_STATUSES = {"OBSERVED", "PARTIAL", "FORBIDDEN", "UNKNOWN", "NOT_CONFIGURED"}
RULESET_STATES = {"UNVERIFIED", "PRESERVED", "DRIFT", "FORBIDDEN", "UNKNOWN"}
BRANCH_PROTECTION_STATES = {"CONFIGURED", "NOT_CONFIGURED", "FORBIDDEN", "UNKNOWN"}


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _require_sha(value: Any, field: str, length: int) -> str:
    text = _require_text(value, field)
    if re.fullmatch(rf"[0-9a-f]{{{length}}}", text) is None:
        raise ValueError(f"{field} must be a {length}-character lowercase hexadecimal SHA")
    return text


def desired_delete_branch_on_merge(manifest: dict[str, Any]) -> bool:
    """Read the explicit branch-retention policy; legacy manifests keep the true default."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    administration = manifest.get("repository_administration")
    if not isinstance(administration, dict):
        return True
    desired = administration.get("desired")
    if desired is None:
        return True
    if not isinstance(desired, dict):
        raise ValueError("repository administration desired state must be an object")
    value = desired.get("delete_branch_on_merge", True)
    if type(value) is not bool:
        raise ValueError("repository administration delete_branch_on_merge must be a boolean")
    return value


def record_repository_admin_evidence(
    manifest: dict[str, Any],
    audit: dict[str, Any],
    gh024_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return evidence; APPLIED_VERIFIED requires terminal GH-024 and exact desired-policy read-back."""
    if not isinstance(manifest, dict) or not isinstance(audit, dict):
        raise ValueError("manifest and audit must be objects")
    repository = _require_text(manifest.get("repository"), "manifest.repository")
    if audit.get("repository") != repository:
        raise ValueError("audit repository does not match manifest repository")
    if audit.get("status") not in AUDIT_STATUSES:
        raise ValueError("audit.status is not a recognized terminal audit status")
    if audit.get("audit_status") not in OBSERVED_STATUSES:
        raise ValueError("audit.audit_status is not a recognized observation status")

    merged_pr_number = audit.get("merged_pr_number")
    merge_sha = _require_sha(audit.get("merge_sha"), "audit.merge_sha", 40)
    request_id = _require_text(audit.get("request_id"), "audit.request_id")
    idempotency_key = _require_sha(audit.get("idempotency_key"), "audit.idempotency_key", 64)
    observed_at = _require_text(audit.get("observed_at"), "audit.observed_at")
    manifest_blob_sha = _require_sha(audit.get("manifest_blob_sha"), "audit.manifest_blob_sha", 40)
    gateway_sha = _require_sha(audit.get("gateway_sha"), "audit.gateway_sha", 40)
    rulesets_sha256 = _require_sha(audit.get("rulesets_sha256"), "audit.rulesets_sha256", 64)
    target_repository_id = audit.get("target_repository_id")
    if not isinstance(target_repository_id, int) or isinstance(target_repository_id, bool) or target_repository_id <= 0:
        raise ValueError("audit.target_repository_id must be a positive integer")
    settings = audit.get("settings")
    if not isinstance(merged_pr_number, int) or merged_pr_number <= 0:
        raise ValueError("audit.merged_pr_number must be positive")
    if not isinstance(settings, dict):
        raise ValueError("audit.settings must be an object")
    required_settings = {
        "allow_auto_merge", "delete_branch_on_merge", "allow_merge_commit",
        "allow_rebase_merge", "allow_squash_merge",
    }
    if set(settings) != required_settings or any(
        value is not None and type(value) is not bool for value in settings.values()
    ):
        raise ValueError("audit.settings must contain the five exact nullable boolean settings")

    result = copy.deepcopy(manifest)
    administration = result.get("repository_administration")
    if not isinstance(administration, dict):
        if audit["status"] != "NOT_CONFIGURED" or audit["audit_status"] != "NOT_CONFIGURED":
            raise ValueError("manifest.repository_administration is not configured")
        administration = {
            "contract_version": 1,
            "desired": None,
            "observed": {
                "status": "NOT_OBSERVED",
                "observed_at": None,
                "settings": {
                    "allow_auto_merge": None, "delete_branch_on_merge": None,
                    "allow_merge_commit": None, "allow_rebase_merge": None,
                    "allow_squash_merge": None,
                },
                "rulesets": "UNVERIFIED",
            },
            "reconciliation": {
                "status": "NOT_REQUESTED",
                "gateway_operation": "NOT_APPLICABLE",
                "request_id": None,
                "readback": "NOT_ATTEMPTED",
            },
        }
        result["repository_administration"] = administration
    desired = administration.get("desired")
    legacy_unconfigured = desired is None
    if legacy_unconfigured:
        if audit["status"] != "NOT_CONFIGURED" or audit["audit_status"] != "NOT_CONFIGURED":
            raise ValueError("a legacy manifest without desired state must have a NOT_CONFIGURED audit")
    elif (not isinstance(desired, dict) or desired.get("allow_auto_merge") is not True or type(desired.get("delete_branch_on_merge")) is not bool):
        raise ValueError("repository administration desired state is not the supported baseline")
    observed = administration.setdefault("observed", {})
    reconciliation = administration.setdefault("reconciliation", {})
    existing_evidence = observed.get("evidence") if isinstance(observed, dict) else None
    same_audit = False
    if isinstance(existing_evidence, dict):
        if existing_evidence.get("audit_idempotency_key") == idempotency_key:
            if existing_evidence.get("source_merge_sha") != merge_sha:
                raise ValueError("idempotency key was reused for a different merge SHA")
            same_audit = True
        elif existing_evidence.get("source_merge_sha") == merge_sha:
            raise ValueError("a different audit request already records this merged PR")

    rulesets_state = audit.get("rulesets")
    if rulesets_state not in RULESET_STATES:
        raise ValueError("audit.rulesets is not a recognized state")
    branch_protection_state = audit.get("branch_protection_state")
    if branch_protection_state not in BRANCH_PROTECTION_STATES:
        raise ValueError("audit.branch_protection_state is not a recognized state")

    admin = result["repository_administration"]
    admin["observed"] = {
        "status": audit["audit_status"],
        "observed_at": observed_at,
        "settings": copy.deepcopy(settings),
        "rulesets": rulesets_state,
        "evidence": {
            "source_merged_pr_number": merged_pr_number,
            "source_merge_sha": merge_sha,
            "audit_request_id": request_id,
            "audit_idempotency_key": idempotency_key,
            "manifest_blob_sha": manifest_blob_sha,
            "target_repository_id": target_repository_id,
            "gateway_sha": gateway_sha,
            "rulesets_sha256": rulesets_sha256,
            "branch_protection_state": branch_protection_state,
        },
    }

    allow_auto_merge = settings.get("allow_auto_merge")
    if legacy_unconfigured:
        admin["reconciliation"] = {
            "status": "NOT_REQUESTED",
            "gateway_operation": "NOT_APPLICABLE",
            "request_id": None,
            "readback": "UNAVAILABLE",
            "terminal_evidence": {
                "request_id": None, "issue_number": None, "terminal_status": "NOT_REQUESTED",
                "run_url": None, "result_url": None, "result_sha256": None,
                "readback_value": None, "readback_at": None,
                "authorization_issue_number": None,
            },
        }
        return result

    if gh024_result is None:
        if audit["audit_status"] != "OBSERVED" or audit["status"] in {"FORBIDDEN", "UNKNOWN", "NOT_CONFIGURED"}:
            status, operation, gh_request, readback = (
                "UNKNOWN", "NOT_APPLICABLE", None, "UNAVAILABLE"
            )
        elif (
            allow_auto_merge is True
            and settings.get("delete_branch_on_merge") is desired["delete_branch_on_merge"]
            and audit["status"] == "MATCH"
            and rulesets_state == "PRESERVED"
            and branch_protection_state in {"CONFIGURED", "NOT_CONFIGURED"}
        ):
            status, operation, gh_request, readback = (
                "NOT_REQUESTED", "NOT_APPLICABLE", None, "MATCH"
            )
        elif allow_auto_merge is False:
            status, operation, gh_request, readback = (
                "AWAITING_ADMIN_AUTHORIZATION", "GH-024", None, "MISMATCH"
            )
        elif allow_auto_merge is True:
            status, operation, gh_request, readback = (
                "NEEDS_UPDATE", "NOT_APPLICABLE", None, "MISMATCH"
            )
        else:
            status, operation, gh_request, readback = (
                "UNKNOWN", "NOT_APPLICABLE", None, "UNAVAILABLE"
            )
        terminal = {
            "request_id": None, "issue_number": None, "terminal_status": "NOT_REQUESTED",
            "run_url": None, "result_url": None, "result_sha256": None,
            "readback_value": allow_auto_merge, "readback_at": observed_at,
            "authorization_issue_number": None,
        }
    else:
        terminal_status = gh024_result.get("terminal_status")
        gh_request = _require_text(gh024_result.get("request_id"), "gh024_result.request_id")
        readback_value = gh024_result.get("readback_value")
        gh024_data = gh024_result.get("data")
        verified = (
            audit["audit_status"] == "OBSERVED"
            and audit["status"] in {"MATCH", "NEEDS_UPDATE"}
            and all(type(value) is bool for value in settings.values())
            and settings.get("delete_branch_on_merge") is desired["delete_branch_on_merge"]
            and rulesets_state == "PRESERVED"
            and branch_protection_state in {"CONFIGURED", "NOT_CONFIGURED"}
            and terminal_status == "ok"
            and isinstance(gh024_data, dict)
            and gh024_data.get("verified") is True
            and gh024_data.get("allow_auto_merge") is True
            and type(readback_value) is bool
            and readback_value is True
            and isinstance(gh024_result.get("authorization_issue_number"), int)
            and gh024_result["authorization_issue_number"] > 0
            and isinstance(gh024_result.get("issue_number"), int)
            and gh024_result["issue_number"] > 0
            and bool(gh024_result.get("run_url"))
            and bool(gh024_result.get("result_url"))
            and isinstance(gh024_result.get("result_sha256"), str)
            and re.fullmatch(r"[0-9a-f]{64}", gh024_result["result_sha256"]) is not None
            and bool(gh024_result.get("readback_at"))
        )
        status = "APPLIED_VERIFIED" if verified else "UNKNOWN"
        operation = "GH-024"
        readback = "MATCH" if readback_value is True else "MISMATCH" if readback_value is False else "UNAVAILABLE"
        terminal = {
            "request_id": gh_request,
            "issue_number": gh024_result.get("issue_number"),
            "terminal_status": terminal_status if terminal_status in {"ok", "failed", "forbidden", "unknown"} else "unknown",
            "run_url": gh024_result.get("run_url"),
            "result_url": gh024_result.get("result_url"),
            "result_sha256": gh024_result.get("result_sha256"),
            "readback_value": readback_value if type(readback_value) is bool else None,
            "readback_at": gh024_result.get("readback_at"),
            "authorization_issue_number": gh024_result.get("authorization_issue_number"),
        }


    admin["reconciliation"] = {
        "status": status,
        "gateway_operation": operation,
        "request_id": gh_request,
        "readback": readback,
        "terminal_evidence": terminal,
    }
    return result


def build_fleet_report(
    configured_repositories: list[str],
    manifests: list[dict[str, Any]],
    *,
    generated_at: str,
    source_commit: str,
) -> dict[str, Any]:
    """Build a deterministic report for every configured adopter, including missing evidence."""
    if not isinstance(configured_repositories, list) or not configured_repositories:
        raise ValueError("configured_repositories must be a non-empty list")
    if len(set(configured_repositories)) != len(configured_repositories):
        raise ValueError("configured_repositories contains duplicates")
    for index, repository in enumerate(configured_repositories):
        _require_text(repository, f"configured_repositories[{index}]")
    _require_text(generated_at, "generated_at")
    _require_text(source_commit, "source_commit")
    by_repo: dict[str, dict[str, Any]] = {}
    for manifest in manifests:
        if not isinstance(manifest, dict):
            raise ValueError("each manifest must be an object")
        repository = _require_text(manifest.get("repository"), "manifest.repository")
        if repository in by_repo:
            raise ValueError(f"duplicate manifest for {repository}")
        by_repo[repository] = manifest

    unexpected = set(by_repo) - set(configured_repositories)
    if unexpected:
        raise ValueError(f"manifests contain unconfigured repositories: {sorted(unexpected)}")

    targets = []
    for repository in configured_repositories:
        manifest = by_repo.get(repository)
        if manifest is None:
            targets.append({"repository": repository, "status": "NOT_RECORDED"})
            continue
        administration = manifest.get("repository_administration")
        if not isinstance(administration, dict):
            targets.append({
                "repository": repository,
                "status": "NOT_CONFIGURED",
                "desired": None,
                "settings": None,
                "rulesets": "UNVERIFIED",
                "observed_at": None,
                "source_merged_pr_number": None,
                "source_merge_sha": None,
                "audit_request_id": None,
                "audit_idempotency_key": None,
                "target_repository_id": None,
                "manifest_blob_sha": None,
                "gateway_sha": None,
                "rulesets_sha256": None,
                "branch_protection_state": "UNKNOWN",
                "reconciliation_status": "NOT_REQUESTED",
                "gh024_request_id": None,
                "gh024_issue_number": None,
                "gh024_terminal_status": "NOT_REQUESTED",
                "gh024_run_url": None,
                "gh024_result_url": None,
                "gh024_result_sha256": None,
                "gh024_readback_value": None,
                "gh024_readback_at": None,
                "authorization_issue_number": None,
            })
            continue
        observed = administration.get("observed") or {}
        reconciliation = administration.get("reconciliation") or {}
        evidence = observed.get("evidence") or {}
        terminal = reconciliation.get("terminal_evidence") or {}
        targets.append({
            "repository": repository,
            "status": "NOT_RECORDED" if observed.get("status", "NOT_OBSERVED") == "NOT_OBSERVED" else observed.get("status", "NOT_RECORDED"),
            "desired": copy.deepcopy(administration.get("desired")),
            "settings": copy.deepcopy(observed.get("settings")),
            "rulesets": observed.get("rulesets", "UNVERIFIED"),
            "observed_at": observed.get("observed_at"),
            "source_merged_pr_number": evidence.get("source_merged_pr_number"),
            "source_merge_sha": evidence.get("source_merge_sha"),
            "audit_request_id": evidence.get("audit_request_id"),
            "audit_idempotency_key": evidence.get("audit_idempotency_key"),
            "target_repository_id": evidence.get("target_repository_id"),
            "manifest_blob_sha": evidence.get("manifest_blob_sha"),
            "gateway_sha": evidence.get("gateway_sha"),
            "rulesets_sha256": evidence.get("rulesets_sha256"),
            "branch_protection_state": evidence.get("branch_protection_state", "UNKNOWN"),
            "reconciliation_status": reconciliation.get("status", "NOT_REQUESTED"),
            "gh024_request_id": terminal.get("request_id"),
            "gh024_issue_number": terminal.get("issue_number"),
            "gh024_terminal_status": terminal.get("terminal_status"),
            "gh024_run_url": terminal.get("run_url"),
            "gh024_result_url": terminal.get("result_url"),
            "gh024_result_sha256": terminal.get("result_sha256"),
            "gh024_readback_value": terminal.get("readback_value"),
            "gh024_readback_at": terminal.get("readback_at"),
            "authorization_issue_number": terminal.get("authorization_issue_number"),
        })
    return {
        "schema_version": 1,
        "generated_at": generated_at,
        "source_commit": source_commit,
        "targets": targets,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a validated repository-administration fleet report.")
    parser.add_argument("--config", type=Path, required=True, help="Configured adopter registry JSON.")
    parser.add_argument("--manifests", type=Path, required=True, help="JSON array of current target manifests.")
    parser.add_argument("--source-commit", required=True, help="Immutable Bootstrap source commit SHA.")
    parser.add_argument("--generated-at", default=None, help="UTC timestamp; defaults to the current UTC time.")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON report path.")
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    manifests = json.loads(args.manifests.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.get("schema_version") != 1:
        raise ValueError("adopter registry schema_version must be 1")
    repositories = config.get("repositories")
    if not isinstance(repositories, list):
        raise ValueError("adopter registry repositories must be an array")
    if not isinstance(manifests, list):
        raise ValueError("manifests input must be a JSON array")
    generated_at = args.generated_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    report = build_fleet_report(
        repositories,
        manifests,
        generated_at=generated_at,
        source_commit=args.source_commit,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + chr(10), encoding="utf-8")
    print(f"wrote {len(report['targets'])} adopter records to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
