#!/usr/bin/env python3
"""Deterministic preview and routing for adopting legacy repositories into Bootstrap."""
from __future__ import annotations

from hash_validation import HashValidationError, sha256
from adoption_reconciliation import RECONCILIATION_VERSION, GATEWAY_ROUTING_START, GATEWAY_ROUTING_END, reconcile_file
from repository_access import valid_relative_path
import base64
from preview_audit import finalize_preview
import json
import re
import sys
from contextlib import nullcontext
from github_api_client import CliGitHubApiClient, current_github_api_client, use_github_api_client
from pathlib import Path, PurePosixPath
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
GATEWAY_CHILD_CONTEXT_PATHS = (".github/agent-policy.json",)
GATEWAY_CHILD_PATHS = (
    ".github/agent-gateway.json",
    ".github/agent-gateway-skill.json",
    ".github/agent-capabilities.md",
)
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
MAX_AGENTS_ADDITION_CHARS = 512
SKILL_CATALOG_POINTER = "Bootstrap Agent Skills: `.agents/skills/README.md`."
GATEWAY_AGENTS_POINTER = "GitHub operation routing: `.github/agent-capabilities.md`."
LEGACY_GATEWAY_POINTER_LINE = "Issue titles: CONTRIBUTING.md. GitHub ops: `.github/agent-capabilities.md` and `.github/agent-capability-status.md`; Gateway tasks: read-only `inspect`/`test`/`build`."
COMPACT_GATEWAY_POINTER_LINE = "Issue titles: CONTRIBUTING.md. GitHub ops: `.github/agent-capabilities.md` (read Gateway lock/config) and `.github/agent-capability-status.md`; tasks: read-only inspect/test/build only."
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


def plan_agents_guidance(existing: bytes | None, gateway_routing_block: str | None = None, legacy_gateway_capabilities: bytes | None = None) -> dict[str, Any]:
    """Plan a compact, lossless AGENTS pointer migration with a bounded length policy."""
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

    original_text = text
    action = "noop"
    has_start = AGENTS_MARKER_START in text
    has_end = AGENTS_MARKER_END in text
    if has_start or has_end:
        if not (has_start and has_end and AGENTS_GUIDANCE in text):
            return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_MARKER_CONFLICT"}

    if gateway_routing_block is not None and legacy_gateway_capabilities is not None:
        try:
            legacy_text = legacy_gateway_capabilities.decode("utf-8")
        except (AttributeError, UnicodeDecodeError):
            return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_LEGACY_GATEWAY_BASE_INVALID"}
        heading = "## Required operation routing — do not stop at Connector capability gaps"
        legacy_index = legacy_text.find(heading)
        if legacy_index >= 0:
            if legacy_text.count(heading) != 1:
                return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_LEGACY_GATEWAY_BASE_INVALID"}
            legacy_block = legacy_text[legacy_index:].rstrip()
            trimmed = text.rstrip()
            if trimmed.endswith(legacy_block):
                trailing = text[len(trimmed):]
                prefix = trimmed[:-len(legacy_block)]
                text = prefix + GATEWAY_AGENTS_POINTER + trailing
                action = "replace"
        # A custom capability document with no canonical routing section has
        # no legacy block to remove from AGENTS.md. Preserve it and continue
        # with the exact pointer-only migration below; child reconciliation
        # separately rejects partial or customized managed routing sections.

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

    if gateway_routing_block is not None and LEGACY_GATEWAY_POINTER_LINE in text:
        text = text.replace(LEGACY_GATEWAY_POINTER_LINE, COMPACT_GATEWAY_POINTER_LINE)
        action = "replace"

    catalog_present = ".agents/skills/README.md" in text or ".agents/skills/" in text
    gateway_present = ".github/agent-capabilities.md" in text
    if has_start and has_end and AGENTS_GUIDANCE in text:
        catalog_present = True

    if not catalog_present and not gateway_present:
        if text:
            separator = "" if text.endswith("\n") else "\n"
            if len(original_text) > MAX_AGENTS_CHARS:
                # Preserve an already-oversized repository-owned file byte-for-byte;
                # add only the compact pointers allowed by the 512-character exception.
                compact_pointers = f"{SKILL_CATALOG_POINTER}\n{GATEWAY_AGENTS_POINTER}\n"
                updated_text = text + separator + "\n" + compact_pointers
            else:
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
    existing_chars = len(original_text)
    added_chars = actual_chars - existing_chars
    if actual_chars > MAX_AGENTS_CHARS and (
        existing_chars <= MAX_AGENTS_CHARS or added_chars > MAX_AGENTS_ADDITION_CHARS
    ):
        return {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_LENGTH_LIMIT_EXCEEDED",
                "actual_chars": actual_chars, "existing_chars": existing_chars,
                "added_chars": added_chars, "limit": MAX_AGENTS_CHARS,
                "max_addition_chars": MAX_AGENTS_ADDITION_CHARS}
    length_evidence = {
        "actual_chars": actual_chars,
        "existing_chars": existing_chars,
        "added_chars": added_chars,
        "limit": MAX_AGENTS_CHARS,
        "max_addition_chars": MAX_AGENTS_ADDITION_CHARS,
        "limit_exceeded_by_existing_content": existing_chars > MAX_AGENTS_CHARS,
    }
    if action == "noop" and updated_text == text:
        return {"status": "READY", "action": "noop", "content": existing, **length_evidence}
    return {"status": "READY", "action": action, "content": updated_text.encode("utf-8"),
            **length_evidence}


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



def load_gateway_source_contract(source_root: Path, source_commit: str) -> tuple[dict[str, Any], dict[str, bytes], dict[str, bytes]]:
    """Load the pinned Gateway identity and every registered historical capability base."""
    helper_dir = str(source_root.resolve() / "scripts/github-repository-bootstrap")
    if helper_dir not in sys.path:
        sys.path.insert(0, helper_dir)
    from adoption_reconciliation import GATEWAY_CAPABILITY_BASES
    from source_checkout import decode_local_source_blob, local_source_tree_map

    _tree_sha, entries = local_source_tree_map(source_root, source_commit)
    cache: dict[str, bytes] = {}

    def read(path: str) -> bytes:
        entry = entries.get(path)
        if entry is None or entry.get("mode") not in ("100644", "100755"):
            raise ValueError(f"pinned Gateway source contract is missing or unsafe: {path}")
        return decode_local_source_blob(source_root, entry, cache)

    try:
        locator = json.loads(read(".github/agent-gateway.json").decode("utf-8"))
        lock = json.loads(read(".github/agent-gateway-skill.json").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("pinned Gateway source config or Skill lock is invalid") from exc
    lock_source = lock.get("source") if isinstance(lock, dict) else None
    gateway_source = {
        "repository": locator.get("gateway_repository") if isinstance(locator, dict) else None,
        "commit": locator.get("gateway_ref") if isinstance(locator, dict) else None,
        "repository_id": locator.get("gateway_repository_id") if isinstance(locator, dict) else None,
        "app_id": locator.get("gateway_app_id") if isinstance(locator, dict) else None,
        "visibility": locator.get("gateway_visibility") if isinstance(locator, dict) else None,
        "version": lock.get("version") if isinstance(lock, dict) else None,
    }
    if (
        gateway_source["repository"] != "mojtaba-arvin/github-agent-gateway"
        or not isinstance(gateway_source["commit"], str)
        or not SHA_RE.fullmatch(gateway_source["commit"])
        or type(gateway_source["repository_id"]) is not int
        or gateway_source["repository_id"] <= 0
        or type(gateway_source["app_id"]) is not int
        or gateway_source["app_id"] <= 0
        or gateway_source["visibility"] not in ("public", "private")
        or not isinstance(gateway_source["version"], str)
        or locator.get("schema_version") != 1
        or locator.get("gateway_skill_version") != gateway_source["version"]
        or not isinstance(lock_source, dict)
        or lock_source.get("ref") != gateway_source["commit"]
        or lock_source.get("path") != "skills/github-agent-gateway/SKILL.md"
        or lock_source.get("repository_config") != ".github/agent-gateway.json"
        or lock_source.get("repository_field") != "gateway_repository"
        or lock_source.get("ref_field") != "gateway_ref"
        or lock_source.get("version_file") != "VERSION"
        or lock.get("schema_version") != 1
        or lock.get("document_type") != "gateway_agent_skill_lock"
        or lock.get("skill") != "github-agent-gateway"
    ):
        raise ValueError("pinned Gateway source config and Skill lock do not agree")

    capability_bases: dict[str, bytes] = {}
    routing_document_bases: dict[str, bytes] = {}
    for base_commit, metadata in GATEWAY_CAPABILITY_BASES.items():
        base = read(metadata["source_path"])
        if sha256(base, metadata["source_path"]) != metadata["sha256"]:
            raise ValueError(f"Gateway capability migration base digest mismatch: {metadata['source_path']}")
        capability_bases[base_commit] = base
        routing_path = metadata.get("routing_document_source_path")
        if routing_path is not None:
            routing_base = read(routing_path)
            if sha256(routing_base, routing_path) != metadata.get("routing_document_sha256"):
                raise ValueError(f"Gateway routing-document base digest mismatch: {routing_path}")
            routing_document_bases[base_commit] = routing_base
    return gateway_source, capability_bases, routing_document_bases


def gateway_routing_block_from_child_result(child_result: dict[str, Any] | None) -> str | None:
    """Extract the exact complete routing section from a qualified child response."""
    if child_result is None:
        return None
    import base64

    files = child_result.get("files") if isinstance(child_result, dict) else None
    if not isinstance(files, list):
        raise ValueError("Gateway child result has no file list")
    entry = next((item for item in files if isinstance(item, dict) and item.get("path") == ".github/agent-capabilities.md"), None)
    if entry is None or not isinstance(entry.get("content_base64"), str):
        raise ValueError("Gateway child result is missing capability documentation")
    try:
        text = base64.b64decode(entry["content_base64"], validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Gateway child capability document is invalid") from exc
    heading = "## Required operation routing — do not stop at Connector capability gaps"
    index = text.find(heading)
    if index < 0:
        raise ValueError("Gateway child capability document has no complete Required operation routing section")
    return text[index:].rstrip()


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
    repository_owned_paths: list[str] = []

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
            "code": None, "mode": mode, "owner": entry.get("owner", "bootstrap-managed"),
            "expected_sha256": expected_digest, "actual_sha256": source_digest,
        })

        existing = destination_files.get(path)
        existing_mode = destination_modes.get(path)
        if existing is None:
            destination_verification.append({
                "path": path, "status": "ABSENT", "code": None,
                "expected_sha256": source_digest, "actual_sha256": None, "mode": None, "planned_mode": mode,
                "owner": entry.get("owner", "bootstrap-managed"),
            })
            create.append({"path": path, "source_path": source_path, "mode": mode, "sha256": source_digest,
                "owner": entry.get("owner", "bootstrap-managed")})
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
                    "mode": existing_mode, "planned_mode": mode, "owner": entry.get("owner", "bootstrap-managed"),
                })
        elif path in reconciliation_bases and path in reconciliation_rules:
            reconciled = reconcile_file(
                path=path, source=content, source_mode=mode, destination=existing,
                destination_mode=existing_mode, base=reconciliation_bases[path],
                rule=reconciliation_rules[path],
            )
            if reconciled.get("status") == "READY" and reconciled.get("kind") == "PRESERVED_REPOSITORY_OWNED":
                repository_owned_paths.append(path)
                preserved.append(path)
                reconciliation_evidence.append({
                    key: value for key, value in reconciled.items() if key != "content"
                } | {"owner": "repository-owned"})
                destination_verification.append({
                    "path": path, "status": "PRESERVED_REPOSITORY_OWNED", "code": None,
                    "expected_sha256": source_digest, "actual_sha256": sha256(existing, path),
                    "mode": existing_mode, "planned_sha256": sha256(existing, path),
                    "planned_mode": existing_mode, "owner": "repository-owned",
                })
            elif reconciled.get("status") == "READY" and reconciled.get("kind") == "THREE_WAY_MERGE":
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
                        "owner": entry.get("owner", "bootstrap-managed"),
                    })
                else:
                    create.append({
                        "path": path, "source_path": source_path, "mode": mode,
                        "sha256": sha256(merged, path), "action": "reconcile_three_way",
                        "content_base64": base64.b64encode(merged).decode("ascii"),
                        "owner": entry.get("owner", "bootstrap-managed"),
                    })
                    destination_verification.append({
                        "path": path, "status": "THREE_WAY_MERGED", "code": None,
                        "expected_sha256": source_digest, "actual_sha256": sha256(existing, path),
                        "mode": existing_mode, "planned_sha256": sha256(merged, path), "planned_mode": mode,
                        "owner": entry.get("owner", "bootstrap-managed"),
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
        "gateway_child_validation": {"status": "MISSING", "mode": "BOOTSTRAP_CHILD", "required": True},
        "agents_integration": {"status": "MISSING", "mode": "BOOTSTRAP_CHILD", "required": True},
        "preserved_destination_paths": preserved,
        "repository_owned_paths": sorted(repository_owned_paths),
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
    gateway_child_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Observe bounded destination paths and return a read-only adoption plan."""
    helper_dir = str(source_root.resolve() / "scripts/github-repository-bootstrap")
    if helper_dir not in sys.path:
        sys.path.insert(0, helper_dir)

    from repository_access import decode_blob, repository_snapshot, resolve_commit, tree_map
    from source_checkout import decode_local_source_blob, local_source_tree_map, verify_source_checkout
    from template_update import validate_contract

    if not REPOSITORY_RE.fullmatch(repository) or not REPOSITORY_RE.fullmatch(source_repository):
        raise ValueError("repositories must use owner/name form")
    source_snapshot = repository_snapshot(source_repository)
    source_default_branch = (source_snapshot.get("defaultBranchRef") or {}).get("name")
    if not isinstance(source_default_branch, str) or not source_default_branch:
        from source_checkout import SourceCheckoutError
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
    components = (source_manifest.get("desired_state") or {}).get("components", {})
    gateway_child_required = isinstance(components, dict) and isinstance(components.get("github-agent-gateway"), dict)
    gateway_source = None
    gateway_capability_bases: dict[str, bytes] = {}
    gateway_routing_document_bases: dict[str, bytes] = {}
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
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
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

    gateway_paths = set(GATEWAY_CHILD_PATHS) if gateway_child_required else set()
    target_paths = set(source_paths) | package_paths | gateway_paths | {"bootstrap-manifest.json", "AGENTS.md"}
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
                validate_contract(existing_manifest, source_schema, matrix, matrix_schema, repository, check_component_compatibility=False)
            except ValueError as exc:
                return {
                    "status": "BLOCKED_INVALID_MANIFEST",
                    "error_code": "DESTINATION_MANIFEST_INVALID",
                    "repository": repository,
                    "default_branch": target_default,
                    "destination_base_sha": target_base_sha,
                    "message": f"Existing schema-v2 manifest failed validation: {exc}",
                }
            if gateway_child_required:
                from template_update import create_update_pr
                return create_update_pr(
                    repository,
                    source_repository,
                    source_commit,
                    source_root,
                    preview_only=True,
                    gateway_child_result=gateway_child_result,
                )
            return {
                "status": "ALREADY_ADOPTED",
                "next_action": "Use the existing pinned template-update workflow; do not run initial adoption.",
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

    if gateway_child_required:
        gateway_source, gateway_capability_bases, gateway_routing_document_bases = load_gateway_source_contract(source_root, source_commit)
    elif gateway_child_result is not None:
        raise AdoptionInspectionError("GATEWAY_CHILD_NOT_CONFIGURED", "a Gateway child result was supplied but the pinned Bootstrap source has no Gateway component")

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

    gateway_child_error = None
    try:
        gateway_routing_block = gateway_routing_block_from_child_result(gateway_child_result) if gateway_child_required and gateway_child_result is not None else None
    except (ValueError, TypeError, KeyError) as exc:
        # Keep malformed adapter output inside the fail-closed Preview contract.
        gateway_routing_block = None
        gateway_child_error = str(exc)
    gateway_destination_files: dict[str, bytes] = {}
    gateway_destination_modes: dict[str, str] = {}
    for child_path in sorted(gateway_paths | set(GATEWAY_CHILD_CONTEXT_PATHS)):
        child_entry = target_tree.get(child_path)
        if child_entry is None:
            continue
        child_mode = child_entry.get("mode", "")
        gateway_destination_modes[child_path] = child_mode
        if child_entry.get("type") != "blob" or child_mode not in ("100644", "100755"):
            gateway_destination_files[child_path] = b""
            continue
        try:
            gateway_destination_files[child_path] = decode_blob(repository, child_entry, target_cache)
        except ValueError:
            gateway_destination_files[child_path] = b""
            gateway_destination_modes[child_path] = "UNREADABLE"

    agents_entry = target_tree.get("AGENTS.md")
    if agents_entry is None:
        agents_plan = plan_agents_guidance(None, gateway_routing_block=gateway_routing_block, legacy_gateway_capabilities=gateway_destination_files.get(".github/agent-capabilities.md"))
    elif agents_entry.get("type") != "blob" or agents_entry.get("mode") not in ("100644", "100755"):
        agents_plan = {"status": "BLOCKED", "action": "conflict", "reason": "AGENTS_NOT_REGULAR_FILE"}
    else:
        try:
            agents_existing = decode_blob(repository, agents_entry, target_cache)
            agents_plan = plan_agents_guidance(agents_existing, gateway_routing_block=gateway_routing_block, legacy_gateway_capabilities=gateway_destination_files.get(".github/agent-capabilities.md"))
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
    # Build the package's virtual final filesystem from the candidate plan, even
    # when an unrelated path conflict has already cleared the all-or-nothing
    # operations list. Otherwise required managed dependencies that are planned
    # for installation are misreported as missing, obscuring the real conflict.
    planned_install_paths = {
        item["path"]
        for item in plan.get("destination_verification", [])
        if item.get("status") in {"ABSENT", "MODE_ONLY_DRIFT", "THREE_WAY_MERGED"}
    }
    package_report = validate_adoption_package(
        package_contract,
        source_root,
        package_destination_files,
        planned_install_paths,
        invalid_package_destination_paths,
    )
    attach_package_integrity(plan, package_report)
    plan["conflicts"].extend(path_ancestor_conflicts(set(source_paths) | gateway_paths, target_tree))
    if agents_plan["status"] != "READY":
        plan["conflicts"].append({"path": "AGENTS.md", "reason": agents_plan["reason"]})
    if plan["conflicts"]:
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        plan["summary"]["conflicts"] = len(plan["conflicts"])
        plan["summary"]["create"] = 0
        plan["summary"]["adopt_identical"] = 0
    agents_integration = {
        "status": "READY",
        "action": agents_plan["action"],
        "path": "AGENTS.md",
        "before_sha256": agents_plan.get("before_sha256"),
        "expected_sha256": sha256(agents_plan["content"], "AGENTS.md"),
        "before_mode": agents_entry.get("mode") if agents_entry is not None else None,
        "after_mode": agents_entry.get("mode") if agents_entry is not None else "100644",
        "owner": "repository-owned",
        "migration_id": "bootstrap-agents-pointer-v1",
        "actual_chars": agents_plan.get("actual_chars", len(agents_plan["content"].decode("utf-8"))),
        "limit": agents_plan.get("limit", MAX_AGENTS_CHARS),
        "reason": "preserve all existing instructions and keep only compact pointers to the skill catalog and Gateway capability document",
    } if agents_plan["status"] == "READY" else {"status": "BLOCKED", "action": "conflict", "path": "AGENTS.md", "reason": agents_plan["reason"]}
    plan["agents_integration"] = agents_integration
    if gateway_child_required and gateway_child_result is None:
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        plan["gateway_child_validation"] = {"status": "MISSING", "mode": "BOOTSTRAP_CHILD", "required": True}
        plan["conflicts"].append({"path": "", "reason": "GATEWAY_CHILD_RESULT_REQUIRED"})
    elif gateway_child_required:
        try:
            if gateway_child_error is not None:
                raise ValueError(f"GATEWAY_CHILD_RESULT_INVALID: {gateway_child_error}")
            from adoption_contract import build_gateway_child_plan, combine_composite_plan, select_gateway_capability_base
            capability_base, capability_base_commit = select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=gateway_destination_files,
                capability_bases=gateway_capability_bases,
                routing_document_bases=gateway_routing_document_bases,
            )
            gateway_plan = build_gateway_child_plan(
                child_result=gateway_child_result,
                target_repository=repository,
                default_branch=target_default,
                destination_base_sha=target_base_sha,
                gateway_source=gateway_source,
                destination_files=gateway_destination_files,
                destination_modes=gateway_destination_modes,
                capability_base=capability_base,
                capability_base_commit=capability_base_commit,
            )
            bootstrap_plan = plan
            plan = combine_composite_plan(bootstrap_plan, gateway_plan, destination_base_sha=target_base_sha)
            plan["package_integrity"] = package_report
        except (ValueError, KeyError, TypeError) as exc:
            plan["status"] = "BLOCKED"
            plan["operations"] = []
            plan["gateway_child_validation"] = {"status": "BLOCKED", "mode": "BOOTSTRAP_CHILD"}
            plan["conflicts"].append({"path": "", "reason": "GATEWAY_CHILD_RESULT_INVALID", "detail": str(exc)})
    else:
        plan["gateway_child_validation"] = {"status": "NOT_REQUIRED"}
    if agents_plan["status"] != "READY":
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        plan["conflicts"].append({"path": "AGENTS.md", "reason": agents_plan["reason"]})
    if plan["conflicts"]:
        plan["status"] = "BLOCKED"
        plan["operations"] = []
        plan["summary"]["conflicts"] = len(plan["conflicts"])
        plan["summary"]["create"] = 0
        plan["summary"]["adopt_identical"] = 0
    error_codes = []
    if plan.get("conflicts"):
        error_codes.append("DESTINATION_PATH_COLLISION")
    if package_report.get("status") != "READY":
        error_codes.append("PACKAGE_INTEGRITY_FAILED")
    if any(item.get("reason") == "GATEWAY_CHILD_RESULT_REQUIRED" for item in plan.get("conflicts", [])):
        error_codes.append("GATEWAY_CHILD_RESULT_REQUIRED")
    if any(item.get("reason") == "GATEWAY_CHILD_RESULT_INVALID" for item in plan.get("conflicts", [])):
        error_codes.append("GATEWAY_CHILD_RESULT_INVALID")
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
        "inventory_scope": "bounded Bootstrap-managed paths, " + ("the three Gateway child destinations, " if gateway_child_required else "") + "package dependency closure, AGENTS.md and manifest; unrelated application files are not enumerated",
    })
    if plan.get("status") == "READY" and gateway_child_required:
        from adoption_contract import canonical_plan_document, plan_digest
        canonical = canonical_plan_document(
            target_repository=repository,
            default_branch=target_default,
            destination_base_sha=target_base_sha,
            source_repository=source_repository,
            source_commit=source_commit,
            gateway_source=gateway_source,
            profile=profile,
            plan=plan,
        )
        plan["composite_plan_digest"] = plan_digest(canonical)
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
    parser.add_argument("--gateway-child-result-file", type=Path, help="Machine-readable BOOTSTRAP_CHILD result from the pinned Gateway Skill")
    parser.add_argument("--client", choices=("cli",), help="Explicit local GitHub CLI adapter; Gateway callers inject their own client.")
    args = parser.parse_args()
    gateway_child_result = json.loads(args.gateway_child_result_file.read_text(encoding="utf-8")) if args.gateway_child_result_file else None
    try:
        if not REPOSITORY_RE.fullmatch(args.target_repository):
            raise ValueError("target repository must use owner/name form")
        client_context = (
            use_github_api_client(CliGitHubApiClient())
            if args.client == "cli"
            else nullcontext(current_github_api_client())
        )
        with client_context:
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
                        gateway_child_result=gateway_child_result,
                    )
            else:
                result = inspect_adoption(
                    args.target_repository, args.source_repository, args.source_sha, args.source_root, args.profile,
                    gateway_child_result=gateway_child_result,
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
