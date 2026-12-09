#!/usr/bin/env python3
"""Deterministic preview and routing for adopting legacy repositories into Bootstrap."""
from __future__ import annotations

from hash_validation import HashValidationError, verified_sha256
from adoption_reconciliation import RECONCILIATION_VERSION, GATEWAY_ROUTING_START, GATEWAY_ROUTING_END, reconcile_file
import base64
from preview_audit import finalize_preview
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ADOPTION_EXCLUDED_PATHS = frozenset({
    ".github/workflows/initialize-template.yml",
    "scripts/github-repository-bootstrap/initialize-template-ci.sh",
    "scripts/github-repository-bootstrap/initialize_template.py",
    "scripts/github-repository-bootstrap/gateway_attestation.py",
    "scripts/check_trusted_actor_policy.py",
})
AGENTS_MARKER_START = "<!-- github-repository-bootstrap:skill-catalog:start -->"
AGENTS_MARKER_END = "<!-- github-repository-bootstrap:skill-catalog:end -->"
MAX_AGENTS_CHARS = 6500
SKILL_CATALOG_POINTER = "Bootstrap Agent Skills: `.agents/skills/README.md`."
GATEWAY_AGENTS_POINTER = "GitHub operation routing: `.github/agent-capabilities.md`."
class AdoptionInspectionError(ValueError):
    """Stable failure code for Bootstrap adoption inspection stages."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


AGENTS_GUIDANCE = """<!-- github-repository-bootstrap:skill-catalog:start -->
## Bootstrap Agent Skills

The public Bootstrap Agent Skills catalog is at `.agents/skills/README.md`. Load only Skills whose explicit triggers match the current task. This catalog is additive guidance: repository-local instructions, security requirements, privacy rules, and stronger governance always take precedence. Shared Bootstrap updates arrive through reviewed pull requests; never overwrite local customizations.

GitHub operation routing is documented in `.github/agent-capabilities.md`. Keep the complete Gateway routing contract there rather than duplicating it in this file.
<!-- github-repository-bootstrap:skill-catalog:end -->"""


def valid_relative_path(value: str) -> bool:
    """Accept one canonical repository file path, never a traversal or directory."""
    if not isinstance(value, str) or not value or value.endswith("/") or "\\" in value or "\x00" in value:
        return False
    path = PurePosixPath(value)
    return (
        bool(path.parts)
        and not path.is_absolute()
        and path.as_posix() == value
        and all(part not in ("", ".", "..") for part in path.parts)
    )


def sha256(data: bytes, path: str | None = None) -> str:
    try:
        return verified_sha256(data)
    except HashValidationError as exc:
        raise HashValidationError(str(exc), path=path) from exc


def route_existing_manifest(manifest: dict[str, Any] | None) -> str:
    """Select adopt, migrate, or sync without guessing unknown manifest formats."""
    if manifest is None:
        return "ADOPT"
    if not isinstance(manifest, dict):
        return "BLOCKED_INVALID_MANIFEST"
    version = manifest.get("schema_version")
    if type(version) is not int or version < 1:
        return "BLOCKED_INVALID_MANIFEST"
    if version == 2:
        return "SYNC"
    if version < 2:
        return "MIGRATE"
    return "BLOCKED_UNSUPPORTED_FUTURE_SCHEMA"


def select_adoption_manifest(source_manifest: dict[str, Any], profile: str = "standard-agent") -> dict[str, Any]:
    """Select the supported baseline while excluding template-initialization machinery."""
    import copy

    if profile != "standard-agent":
        raise ValueError(f"unsupported adoption profile: {profile}")
    selected = copy.deepcopy(source_manifest)
    paths = selected.get("desired_state", {}).get("managed_paths", {})
    for path in ADOPTION_EXCLUDED_PATHS:
        entry = paths.get(path)
        if isinstance(entry, dict) and entry.get("owner") == "bootstrap-managed":
            # Record an explicit opt-out so later template updates do not reinstall
            # template-creation-only workflows or owner-policy administration code.
            paths[path] = {"owner": "repository-owned"}
    return selected


def plan_agents_guidance(existing: bytes | None, gateway_routing_block: str | None = None) -> dict[str, Any]:
    """Plan a compact, lossless AGENTS pointer migration with a hard length ceiling."""
    if existing is None:
        updated = (AGENTS_GUIDANCE + "\n").encode("utf-8")
        actual_chars = len(updated.decode("utf-8"))
        if actual_chars > MAX_AGENTS_CHARS:
            return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_LENGTH_LIMIT_EXCEEDED",
                    "actual_chars": actual_chars, "limit": MAX_AGENTS_CHARS}
        return {"status": "READY", "action": "create", "content": updated, "actual_chars": actual_chars, "limit": MAX_AGENTS_CHARS}
    if not isinstance(existing, bytes):
        return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_NOT_READABLE"}
    try:
        text = existing.decode("utf-8")
    except UnicodeDecodeError:
        return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_NOT_UTF8"}

    action = "noop"
    has_start = AGENTS_MARKER_START in text
    has_end = AGENTS_MARKER_END in text
    if has_start or has_end:
        if not (has_start and has_end and AGENTS_GUIDANCE in text):
            return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_MARKER_CONFLICT"}

    if gateway_routing_block is not None:
        if not isinstance(gateway_routing_block, str) or not gateway_routing_block.strip():
            return {"status": "BLOCKED", "action": "conflict", "reason": "GATEWAY_ROUTING_BLOCK_INVALID"}
        managed = GATEWAY_ROUTING_START + "\n" + gateway_routing_block + "\n" + GATEWAY_ROUTING_END
        if managed in text:
            text = text.replace(managed, GATEWAY_AGENTS_POINTER)
            action = "replace"
        elif gateway_routing_block in text:
            text = text.replace(gateway_routing_block, GATEWAY_AGENTS_POINTER)
            action = "replace"
        elif GATEWAY_ROUTING_START in text or GATEWAY_ROUTING_END in text or "## Required operation routing" in text:
            return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_GATEWAY_ROUTING_BOUNDARY_UNSAFE"}
    elif GATEWAY_ROUTING_START in text or GATEWAY_ROUTING_END in text:
        return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_GATEWAY_ROUTING_MARKER_UNVERIFIED"}

    catalog_present = ".agents/skills/README.md" in text or ".agents/skills/" in text
    gateway_present = ".github/agent-capabilities.md" in text
    if has_start and has_end and AGENTS_GUIDANCE in text:
        catalog_present = True

    if not catalog_present and not gateway_present:
        if text:
            separator = "" if text.endswith("\n") else "\n"
            updated_text = text + separator + "\n" + AGENTS_GUIDANCE + "\n"
            action = "append" if action == "noop" else action
        else:
            updated_text = AGENTS_GUIDANCE + "\n"
            action = "create"
    elif catalog_present and not gateway_present:
        updated_text = text + ("" if text.endswith("\n") else "\n") + GATEWAY_AGENTS_POINTER + "\n"
        action = "append" if action == "noop" else action
    elif gateway_present and not catalog_present:
        updated_text = text + ("" if text.endswith("\n") else "\n") + SKILL_CATALOG_POINTER + "\n"
        action = "append" if action == "noop" else action
    else:
        updated_text = text

    actual_chars = len(updated_text)
    if actual_chars > MAX_AGENTS_CHARS:
        return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_LENGTH_LIMIT_EXCEEDED",
                "actual_chars": actual_chars, "limit": MAX_AGENTS_CHARS}
    if action == "noop" and updated_text == text:
        return {"status": "READY", "action": "noop", "content": existing,
                "actual_chars": actual_chars, "limit": MAX_AGENTS_CHARS}
    return {"status": "READY", "action": action, "content": updated_text.encode("utf-8"),
            "actual_chars": actual_chars, "limit": MAX_AGENTS_CHARS}


def path_ancestor_conflicts(paths: set[str], destination_tree: dict[str, dict]) -> list[dict[str, str]]:
    """Reject candidate paths whose existing parent is a file, symlink, or gitlink."""
    conflicts: list[dict[str, str]] = []
    for path in sorted(paths):
        parts = path.split("/")
        for index in range(1, len(parts)):
            ancestor = "/".join(parts[:index])
            entry = destination_tree.get(ancestor)
            if entry is not None and entry.get("type") != "tree":
                conflicts.append({
                    "path": path,
                    "reason": "DESTINATION_PARENT_NOT_DIRECTORY",
                    "ancestor": ancestor,
                })
                break
    return conflicts



def load_package_contract(source_root: Path) -> tuple[dict[str, Any], set[str]]:
    """Load the pinned package contract and resolve all distributable package paths."""
    from validate_package_integrity import load_contract, resolve_package

    contract = load_contract(source_root / "package-integrity.json")
    package_paths: set[str] = set()
    for package in contract["packages"]:
        paths, diagnostics = resolve_package(contract, package["id"])
        if diagnostics:
            raise ValueError(f"package dependency resolution failed for {package['id']}: {diagnostics}")
        package_paths.update(paths)
    return contract, package_paths


def validate_adoption_package(
    contract: dict[str, Any],
    source_root: Path,
    destination_files: dict[str, bytes],
    install_paths: set[str],
    invalid_destination_paths: set[str] | None = None,
) -> dict[str, Any]:
    """Validate the final package overlay assembled from planned installs and destination files."""
    from validate_package_integrity import validate_package

    return validate_package(
        contract,
        source_root,
        install_paths=install_paths,
        destination_files=destination_files,
        invalid_destination_paths=invalid_destination_paths or set(),
    )


def attach_package_integrity(plan: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """Bind package diagnostics to the adoption plan and fail closed before writes."""
    plan["package_integrity_validation"] = report
    if report.get("status") != "READY":
        for item in report.get("diagnostics", []):
            if item.get("code") == "OPTIONAL_DEPENDENCY_MISSING":
                continue
            plan.setdefault("conflicts", []).append({
                "path": item.get("source") or item.get("target") or item.get("package") or "package-integrity",
                "reason": item.get("code", "PACKAGE_INTEGRITY_FAILED"),
                "target": item.get("target"),
                "message": item.get("message"),
            })
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        summary = plan.setdefault("summary", {})
        summary["conflicts"] = len(plan.get("conflicts", []))
        summary["create"] = 0
        summary["adopt_identical"] = 0
    return plan


def plan_adoption(
    *,
    repository: str,
    source_commit: str,
    destination_base_sha: str,
    source_manifest: dict[str, Any],
    source_files: dict[str, bytes],
    source_modes: dict[str, str],
    destination_files: dict[str, bytes],
    destination_modes: dict[str, str],
    reconciliation_bases: dict[str, bytes] | None = None,
    reconciliation_rules: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a stable all-or-nothing plan for Bootstrap-managed source files."""
    if not REPOSITORY_RE.fullmatch(repository):
        raise ValueError("repository must use owner/name form")
    if not SHA_RE.fullmatch(source_commit):
        raise ValueError("source revision must be a full lowercase 40-character commit SHA")
    if not SHA_RE.fullmatch(destination_base_sha):
        raise ValueError("destination base must be a full lowercase 40-character commit SHA")
    if not isinstance(source_manifest, dict) or source_manifest.get("schema_version") != 2:
        raise ValueError("adoption requires a supported source manifest schema v2")
    desired = source_manifest.get("desired_state")
    managed = desired.get("managed_paths") if isinstance(desired, dict) else None
    if not isinstance(managed, dict):
        raise ValueError("source manifest has no desired_state.managed_paths object")

    create: list[dict[str, Any]] = []
    reconciliation_evidence: list[dict[str, Any]] = []
    reconciliation_bases = reconciliation_bases or {}
    reconciliation_rules = reconciliation_rules or {}
    adopt: list[dict[str, str]] = []
    conflicts: list[dict[str, str | None]] = []
    source_verification: list[dict[str, str | None]] = []
    destination_verification: list[dict[str, str | None]] = []
    preserved: list[str] = []

    for path, entry in sorted(managed.items()):
        if not isinstance(entry, dict) or entry.get("owner") != "bootstrap-managed":
            continue
        if not valid_relative_path(path):
            conflicts.append({"path": path, "reason": "UNSAFE_SOURCE_PATH", "source_sha256": None, "destination_sha256": None})
            continue
        source_path = entry.get("source_path", path)
        if not valid_relative_path(source_path):
            conflicts.append({"path": path, "reason": "UNSAFE_SOURCE_PATH", "source_sha256": None, "destination_sha256": None})
            continue
        content = source_files.get(source_path)
        mode = source_modes.get(source_path)
        expected_digest = entry.get("sha256")
        if not isinstance(content, bytes):
            source_verification.append({
                "path": path, "source_path": source_path, "status": "BLOCKED",
                "code": "SOURCE_FILE_MISSING", "mode": mode,
                "expected_sha256": expected_digest, "actual_sha256": None,
            })
            conflicts.append({
                "path": path, "reason": "SOURCE_FILE_MISSING",
                "source_sha256": None, "destination_sha256": None,
            })
            continue
        if mode not in ("100644", "100755"):
            source_verification.append({
                "path": path, "source_path": source_path, "status": "BLOCKED",
                "code": "SOURCE_MODE_UNSAFE", "mode": mode,
                "expected_sha256": expected_digest, "actual_sha256": sha256(content, path),
            })
            conflicts.append({
                "path": path, "reason": "SOURCE_MODE_UNSAFE",
                "source_sha256": sha256(content, path), "destination_sha256": None,
            })
            continue
        source_digest = sha256(content, path)
        if source_digest != expected_digest:
            source_verification.append({
                "path": path, "source_path": source_path, "status": "BLOCKED",
                "code": "SOURCE_DIGEST_MISMATCH", "mode": mode,
                "expected_sha256": expected_digest, "actual_sha256": source_digest,
            })
            conflicts.append({"path": path, "reason": "SOURCE_DIGEST_MISMATCH", "source_sha256": source_digest, "destination_sha256": None})
            continue
        source_verification.append({
            "path": path, "source_path": source_path, "status": "VERIFIED",
            "code": None, "mode": mode,
            "expected_sha256": expected_digest, "actual_sha256": source_digest,
        })

        existing = destination_files.get(path)
        existing_mode = destination_modes.get(path)
        if existing is None:
            destination_verification.append({
                "path": path, "status": "ABSENT", "code": None,
                "expected_sha256": source_digest, "actual_sha256": None, "mode": None,
            })
            create.append({"path": path, "source_path": source_path, "mode": mode, "sha256": source_digest})
        elif not isinstance(existing, bytes) or existing_mode not in ("100644", "100755"):
            destination_verification.append({
                "path": path, "status": "BLOCKED", "code": "DESTINATION_NOT_REGULAR_FILE",
                "expected_sha256": source_digest,
                "actual_sha256": sha256(existing, path) if isinstance(existing, bytes) else None,
                "mode": existing_mode,
            })
            conflicts.append({"path": path, "reason": "DESTINATION_NOT_REGULAR_FILE", "source_sha256": source_digest, "destination_sha256": None})
        elif sha256(existing, path) == source_digest:
            if existing_mode == mode:
                destination_verification.append({
                    "path": path, "status": "VERIFIED_IDENTICAL", "code": None,
                    "expected_sha256": source_digest, "actual_sha256": sha256(existing, path), "mode": existing_mode,
                })
                adopt.append({"path": path, "source_path": source_path, "mode": mode, "sha256": source_digest})
            else:
                operations_item = {"path": path, "source_path": source_path, "mode": mode, "sha256": source_digest, "action": "reconcile_mode"}
                create.append(operations_item)
                evidence = {
                    "path": path, "kind": "MODE_ONLY_DRIFT", "version": RECONCILIATION_VERSION,
                    "before_sha256": sha256(existing, path), "after_sha256": source_digest,
                    "before_mode": existing_mode, "after_mode": mode,
                    "owner": entry.get("owner"), "migration_id": "mode-only-drift-v1",
                    "reason": "content is byte-identical; only executable mode differs",
                }
                reconciliation_evidence.append(evidence)
                destination_verification.append({
                    "path": path, "status": "MODE_ONLY_DRIFT", "code": None,
                    "expected_sha256": source_digest, "actual_sha256": sha256(existing, path),
                    "mode": existing_mode, "planned_mode": mode,
                })
        elif path in reconciliation_bases and path in reconciliation_rules:
            reconciled = reconcile_file(
                path=path, source=content, source_mode=mode, destination=existing,
                destination_mode=existing_mode, base=reconciliation_bases[path],
                rule=reconciliation_rules[path],
            )
            if reconciled.get("status") == "READY" and reconciled.get("kind") == "THREE_WAY_MERGE":
                merged = reconciled["content"]
                reconciliation_evidence.append({
                    key: value for key, value in reconciled.items() if key != "content"
                } | {"owner": entry.get("owner"), "reason": reconciled.get("reason", "verified versioned migration preserved all non-conflicting destination changes")})
                if merged == existing and mode == existing_mode:
                    preserved.append(path)
                    destination_verification.append({
                        "path": path, "status": "PRESERVED_CUSTOMIZATION", "code": None,
                        "expected_sha256": source_digest, "actual_sha256": sha256(existing, path),
                        "mode": existing_mode, "planned_sha256": sha256(merged, path), "planned_mode": mode,
                    })
                else:
                    create.append({
                        "path": path, "source_path": source_path, "mode": mode,
                        "sha256": sha256(merged, path), "action": "reconcile_three_way",
                        "content_base64": base64.b64encode(merged).decode("ascii"),
                    })
                    destination_verification.append({
                        "path": path, "status": "THREE_WAY_MERGED", "code": None,
                        "expected_sha256": source_digest, "actual_sha256": sha256(existing, path),
                        "mode": existing_mode, "planned_sha256": sha256(merged, path), "planned_mode": mode,
                    })
            else:
                destination_verification.append({
                    "path": path, "status": "BLOCKED", "code": reconciled.get("kind", "THREE_WAY_CONFLICT"),
                    "expected_sha256": source_digest, "actual_sha256": sha256(existing, path), "mode": existing_mode,
                })
                conflicts.append({
                    "path": path, "reason": reconciled.get("kind", "THREE_WAY_CONFLICT"),
                    "source_sha256": source_digest, "destination_sha256": sha256(existing, path),
                })
        else:
            destination_verification.append({
                "path": path, "status": "BLOCKED", "code": "DESTINATION_PATH_COLLISION",
                "expected_sha256": source_digest, "actual_sha256": sha256(existing), "mode": existing_mode,
            })
            conflicts.append({
                "path": path,
                "reason": "DESTINATION_PATH_COLLISION",
                "source_sha256": source_digest,
                "destination_sha256": sha256(existing, path),
            })

    managed_paths = {
        path for path, entry in managed.items()
        if isinstance(entry, dict) and entry.get("owner") == "bootstrap-managed"
    }
    for path in sorted(destination_files):
        if path not in managed_paths:
            preserved.append(path)
            content = destination_files[path]
            destination_verification.append({
                "path": path,
                "status": "PRESERVED",
                "code": None,
                "expected_sha256": None,
                "actual_sha256": sha256(content, path) if isinstance(content, bytes) else None,
                "mode": destination_modes.get(path),
            })

    if conflicts:
        status = "BLOCKED"
        operations: list[dict[str, str]] = []
    else:
        status = "READY"
        operations = create

    plan = {
        "status": status,
        "repository": repository,
        "source_repository": source_manifest.get("repository"),
        "source_commit": source_commit,
        "destination_base_sha": destination_base_sha,
        "manifest_schema_version": 2,
        "operations": operations,
        "source_verification": source_verification,
        "destination_verification": destination_verification,
        "adopt_identical": adopt,
        "reconciliation_evidence": sorted(reconciliation_evidence, key=lambda item: item["path"]),
        "gateway_child_validation": {"status": "NOT_RUN"},
        "agents_integration": {"status": "NOT_RUN"},
        "preserved_destination_paths": preserved,
        "conflicts": conflicts,
        "summary": {
            "create": len(create) if not conflicts else 0,
            "adopt_identical": len(adopt) if not conflicts else 0,
            "reconciled": len(reconciliation_evidence) if not conflicts else 0,
            "preserved": len(preserved),
            "conflicts": len(conflicts),
        },
    }
    return finalize_preview(plan)


def inspect_adoption(
    repository: str,
    source_repository: str,
    source_commit: str,
    source_root: Path,
    profile: str = "standard-agent",
) -> dict[str, Any]:
    """Observe bounded destination paths and return a read-only adoption plan."""
    helper_dir = str(source_root.resolve() / "scripts/github-repository-bootstrap")
    if helper_dir not in sys.path:
        sys.path.insert(0, helper_dir)

    from template_update import (
        decode_blob,
        decode_local_source_blob,
        local_source_tree_map,
        repository_snapshot,
        resolve_commit,
        tree_map,
        validate_contract,
        verify_source_checkout,
    )

    if not REPOSITORY_RE.fullmatch(repository) or not REPOSITORY_RE.fullmatch(source_repository):
        raise ValueError("repositories must use owner/name form")
    source_snapshot = repository_snapshot(source_repository)
    source_default_branch = (source_snapshot.get("defaultBranchRef") or {}).get("name")
    if not isinstance(source_default_branch, str) or not source_default_branch:
        from template_update import SourceCheckoutError
        raise SourceCheckoutError("SOURCE_DEFAULT_BRANCH_REF_MISSING", "Bootstrap repository has no readable default branch")
    verify_source_checkout(source_root, source_repository, source_commit, source_default_branch)
    resolve_commit(source_repository, source_commit)

    _source_tree_sha, source_tree = local_source_tree_map(source_root, source_commit)
    source_cache: dict[str, bytes] = {}

    def source_json(path: str) -> dict[str, Any]:
        entry = source_tree.get(path)
        if entry is None:
            raise AdoptionInspectionError("SOURCE_CONTRACT_MISSING", "required Bootstrap source contract file is missing")
        try:
            return json.loads(decode_local_source_blob(source_root, entry, source_cache))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise AdoptionInspectionError("SOURCE_CONTRACT_INVALID", "required Bootstrap source contract file is invalid JSON") from exc

    source_manifest = source_json("bootstrap-manifest.json")
    source_schema = source_json("bootstrap-manifest.schema.json")
    matrix = source_json("component-compatibility.json")
    matrix_schema = source_json("component-compatibility.schema.json")
    try:
        validate_contract(source_manifest, source_schema, matrix, matrix_schema, source_repository)
        selected_manifest = select_adoption_manifest(source_manifest, profile)
    except (ValueError, KeyError, TypeError) as exc:
        raise AdoptionInspectionError("SOURCE_CONTRACT_INVALID", "Bootstrap source contract validation failed") from exc
    try:
        package_contract, package_paths = load_package_contract(source_root)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise AdoptionInspectionError("PACKAGE_INTEGRITY_FAILED", "Bootstrap source package contract validation failed") from exc

    try:
        target = repository_snapshot(repository)
    except Exception as exc:
        raise AdoptionInspectionError("DESTINATION_UNAVAILABLE", "destination repository metadata could not be read") from exc
    if target.get("isArchived") or target.get("isDisabled"):
        raise ValueError("destination repository is archived or disabled")
    default_ref = target.get("defaultBranchRef")
    if not isinstance(default_ref, dict) or not isinstance(default_ref.get("name"), str):
        raise ValueError("destination repository has no readable default branch")
    target_default = default_ref["name"]
    target_base_sha = ((default_ref.get("target") or {}).get("oid"))
    if not isinstance(target_base_sha, str) or not SHA_RE.fullmatch(target_base_sha):
        raise ValueError("destination default branch did not resolve to an immutable commit SHA")

    source_paths = {
        path for path, item in selected_manifest["desired_state"]["managed_paths"].items()
        if item.get("owner") == "bootstrap-managed"
    }
    source_files: dict[str, bytes] = {}
    source_modes: dict[str, str] = {}
    reconciliation_bases: dict[str, bytes] = {}
    reconciliation_rules: dict[str, dict[str, Any]] = {}
    for path in sorted(source_paths):
        item = selected_manifest["desired_state"]["managed_paths"][path]
        source_path = item.get("source_path", path)
        entry = source_tree.get(source_path)
        if entry is None:
            continue
        source_files[source_path] = decode_local_source_blob(source_root, entry, source_cache)
        source_modes[source_path] = entry.get("mode", "")
        reconciliation = item.get("reconciliation")
        if reconciliation is not None:
            if not isinstance(reconciliation, dict):
                raise ValueError(f"invalid reconciliation metadata for {path}")
            base_source_path = reconciliation.get("base_source_path")
            if not valid_relative_path(base_source_path):
                raise ValueError(f"unsafe reconciliation base path for {path}")
            base_entry = source_tree.get(base_source_path)
            if base_entry is None or base_entry.get("mode") not in ("100644", "100755"):
                raise ValueError(f"reconciliation base is missing or unsafe for {path}")
            base_content = decode_local_source_blob(source_root, base_entry, source_cache)
            if sha256(base_content, path) != reconciliation.get("base_sha256"):
                raise ValueError(f"reconciliation base digest mismatch for {path}")
            reconciliation_bases[path] = base_content
            reconciliation_rules[path] = {
                "version": reconciliation.get("version"),
                "migration_id": reconciliation.get("migration_id"),
                "base_sha256": reconciliation.get("base_sha256"),
            }

    target_paths = set(source_paths) | package_paths | {"bootstrap-manifest.json", "AGENTS.md"}
    _target_tree_sha, target_tree = tree_map(repository, target_base_sha, target_paths)
    target_cache: dict[str, bytes] = {}
    target_manifest_entry = target_tree.get("bootstrap-manifest.json")
    if target_manifest_entry is not None:
        if target_manifest_entry.get("type") != "blob" or target_manifest_entry.get("mode") not in ("100644", "100755"):
            return {
                "status": "BLOCKED_INVALID_MANIFEST",
                "error_code": "DESTINATION_MANIFEST_INVALID",
                "repository": repository,
                "default_branch": target_default,
                "destination_base_sha": target_base_sha,
                "message": "bootstrap-manifest.json exists but is not a regular text file.",
            }
        try:
            existing_manifest = json.loads(decode_blob(repository, target_manifest_entry, target_cache))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return {
                "status": "BLOCKED_INVALID_MANIFEST",
                "repository": repository,
                "default_branch": target_default,
                "destination_base_sha": target_base_sha,
                "message": "bootstrap-manifest.json exists but cannot be parsed as a valid JSON manifest.",
            }
        route = route_existing_manifest(existing_manifest)
        if route == "SYNC":
            try:
                validate_contract(existing_manifest, source_schema, matrix, matrix_schema, repository)
            except ValueError as exc:
                return {
                    "status": "BLOCKED_INVALID_MANIFEST",
                    "error_code": "DESTINATION_MANIFEST_INVALID",
                    "repository": repository,
                    "default_branch": target_default,
                    "destination_base_sha": target_base_sha,
                    "message": f"Existing schema-v2 manifest failed validation: {exc}",
                }
            return {
                "status": "ALREADY_ADOPTED",
                "next_action": "Use the existing pinned template-update workflow; do not run adoption.",
                "repository": repository,
                "default_branch": target_default,
                "destination_base_sha": target_base_sha,
                "manifest_schema_version": existing_manifest.get("schema_version"),
            }
        if route == "MIGRATE":
            return {
                "status": "MIGRATION_REQUIRED",
                "next_action": "Run the registered manifest migration before template-update.",
                "repository": repository,
                "default_branch": target_default,
                "destination_base_sha": target_base_sha,
                "manifest_schema_version": existing_manifest.get("schema_version"),
            }
        return {
            "status": route,
            "repository": repository,
            "default_branch": target_default,
            "destination_base_sha": target_base_sha,
            "message": "Existing manifest is invalid or uses an unsupported future schema; adoption is refused.",
        }

    destination_files: dict[str, bytes] = {}
    destination_modes: dict[str, str] = {}
    for path in sorted(source_paths):
        entry = target_tree.get(path)
        if entry is None:
            continue
        mode = entry.get("mode", "")
        destination_modes[path] = mode
        if entry.get("type") != "blob" or mode not in ("100644", "100755"):
            destination_files[path] = b""
            continue
        try:
            destination_files[path] = decode_blob(repository, entry, target_cache)
        except ValueError:
            destination_files[path] = b""
            destination_modes[path] = "UNREADABLE"

    agents_entry = target_tree.get("AGENTS.md")
    if agents_entry is None:
        agents_plan = plan_agents_guidance(None)
    elif agents_entry.get("type") != "blob" or agents_entry.get("mode") not in ("100644", "100755"):
        agents_plan = {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_NOT_REGULAR_FILE"}
    else:
        try:
            agents_existing = decode_blob(repository, agents_entry, target_cache)
            agents_plan = plan_agents_guidance(agents_existing)
            agents_plan["before_sha256"] = sha256(agents_existing, "AGENTS.md")
        except ValueError:
            agents_plan = {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_NOT_READABLE"}

    package_destination_files: dict[str, bytes] = {}
    invalid_package_destination_paths: set[str] = set()
    for path in sorted(package_paths):
        entry = target_tree.get(path)
        if entry is None:
            continue
        if entry.get("type") != "blob" or entry.get("mode") not in ("100644", "100755"):
            invalid_package_destination_paths.add(path)
            continue
        try:
            package_destination_files[path] = decode_blob(repository, entry, target_cache)
        except ValueError:
            invalid_package_destination_paths.add(path)

    plan = plan_adoption(
        repository=repository,
        source_commit=source_commit,
        destination_base_sha=target_base_sha,
        source_manifest=selected_manifest,
        source_files=source_files,
        source_modes=source_modes,
        destination_files=destination_files,
        destination_modes=destination_modes,
        reconciliation_bases=reconciliation_bases,
        reconciliation_rules=reconciliation_rules,
    )
    package_report = validate_adoption_package(
        package_contract,
        source_root,
        package_destination_files,
        {item["path"] for item in plan.get("operations", [])},
        invalid_package_destination_paths,
    )
    attach_package_integrity(plan, package_report)
    plan["conflicts"].extend(path_ancestor_conflicts(source_paths, target_tree))
    if agents_plan["status"] != "READY":
        plan["conflicts"].append({"path": "AGENTS.md", "reason": agents_plan["reason"]})
    if plan["conflicts"]:
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        plan["summary"]["conflicts"] = len(plan["conflicts"])
        plan["summary"]["create"] = 0
        plan["summary"]["adopt_identical"] = 0
    plan["agents_integration"] = {
        "action": agents_plan["action"],
        "path": "AGENTS.md",
        "before_sha256": agents_plan.get("before_sha256"),
        "expected_sha256": sha256(agents_plan["content"], "AGENTS.md"),
    } if agents_plan["status"] == "READY" else {"action": "conflict", "path": "AGENTS.md"}
    error_codes = []
    if plan.get("conflicts"):
        error_codes.append("DESTINATION_PATH_COLLISION")
    if package_report.get("status") != "READY":
        error_codes.append("PACKAGE_INTEGRITY_FAILED")
    if error_codes:
        plan["error_codes"] = sorted(set(error_codes))
    plan.update({
        "adoption_profile": profile,
        "excluded_template_initialization_paths": sorted(ADOPTION_EXCLUDED_PATHS),
        "default_branch": target_default,
        "next_action": (
            "Review this read-only plan. Apply creates one destination pull request; no default-branch write is performed."
            if plan["status"] == "READY"
            else "Resolve the listed conflicts or unsupported conditions, then rerun preview."
        ),
        "inspected_managed_paths": len(source_paths),
        "inventory_scope": "bounded Bootstrap-managed candidate paths, package dependency closure, AGENTS.md and manifest; unrelated application files are not enumerated",
    })
    return finalize_preview(plan)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-repository", required=True, help="Destination repository in owner/name form")
    parser.add_argument("--source-repository", default="mojtaba-arvin/github-repository-bootstrap")
    parser.add_argument("--source-sha", required=True, help="Full immutable Bootstrap source commit SHA")
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--profile", choices=["standard-agent"], default="standard-agent")
    parser.add_argument("--apply", action="store_true", help="Create a reviewed destination adoption pull request")
    parser.add_argument("--expected-plan-id", help="Exact plan_id returned by a prior READY Preview; required with --apply")
    parser.add_argument("--migrate", action="store_true", help="Preview or apply the registered remote manifest-v1 to v2 migration")
    args = parser.parse_args()
    try:
        if not REPOSITORY_RE.fullmatch(args.target_repository):
            raise ValueError("target repository must use owner/name form")
        auth = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, check=False)
        if auth.returncode:
            raise ValueError("GitHub CLI is not authenticated")
        if args.migrate:
            from adoption_migrate import create_manifest_migration_pr, inspect_manifest_migration
            if args.apply:
                result = create_manifest_migration_pr(
                    args.target_repository, args.source_repository, args.source_sha, args.source_root
                )
            else:
                result = inspect_manifest_migration(
                    args.target_repository, args.source_repository, args.source_sha, args.source_root
                )
        elif args.apply:
            from adoption_apply import create_adoption_pr
            if not args.expected_plan_id:
                result = {"status": "BLOCKED_PREVIEW_ID_REQUIRED", "message": "Run Preview first and pass its plan_id with --expected-plan-id; no destination writes were performed."}
            else:
                result = create_adoption_pr(
                    args.target_repository, args.source_repository, args.source_sha, args.source_root, args.profile,
                    expected_plan_id=args.expected_plan_id,
                )
        else:
            result = inspect_adoption(
                args.target_repository, args.source_repository, args.source_sha, args.source_root, args.profile
            )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 3 if result.get("status") not in (
            "READY", "ALREADY_ADOPTED", "MIGRATION_REQUIRED", "NOT_REQUIRED",
            "ALREADY_CURRENT", "PULL_REQUEST_CREATED", "EXISTING_PR",
        ) else 0
    except HashValidationError as exc:
        print(json.dumps({"status": "VALIDATION_ERROR", "error": str(exc), "validation_error": {"path": exc.path, "message": str(exc)}, "file_decisions": ([{"path": exc.path, "status": "VALIDATION_ERROR"}] if exc.path else []), "no_writes": True, "operations": [], "conflicts": []}, sort_keys=True))
        return 4
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"BOOTSTRAP_ADOPTION_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
