#!/usr/bin/env python3
"""Propose safe, immutable, PR-only updates of Bootstrap-managed template files."""
from __future__ import annotations

import argparse
import ast
import fnmatch
import base64
import copy
import hashlib
from hash_validation import HashValidationError, sha256
import json
import re
import subprocess
import sys
import tempfile
import time
from github_api_client import CliGitHubApiClient, GitHubTokenApiClient, current_github_api_client, use_github_api_client
import repository_access as _repository_access
from source_checkout import SourceCheckoutError, run_source_git, verify_source_checkout, verify_self_adoption_checkout, local_source_tree_map, decode_local_source_blob, load_local_source_json
from gateway_compatibility import validate_gateway_workflow_contract
from self_adoption import (
    prepare_self_adoption_manifest,
    resolve_prior_release_source,
    self_adoption_plan_digest,
    validate_self_adoption_apply,
    validate_self_adoption_base,
)
from pathlib import Path, PurePosixPath

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SOURCE_REPOSITORY = "mojtaba-arvin/github-repository-bootstrap"
SELF_ADOPTION_COMMIT_MESSAGE = "chore(bootstrap): record self adoption from prior release"
SELF_ADOPTION_PR_TITLE = "chore(bootstrap): self adopt prior release"
ROOT = Path(__file__).resolve().parents[2]
DESTINATION_BRANCH_POLICY_PATHS = (
    "scripts/check_branch_name.py",
    "scripts/validate_branch_name.py",
    "scripts/validate-branch-name.mjs",
    "scripts/branch_name_policy.py",
    "scripts/policy.py",
    "scripts/agent_branch_name_hook.py",
    "scripts/enforce_branch_name.py",
    "scripts/github-repository-bootstrap/pending_actions.py",
    "branch-policy.json",
    ".github/branch-policy.json",
    "docs/branch-naming-policy.md",
    "docs/architecture/branch-naming-agent-enforcement.md",
    "docs/migrations/1.0.0-branch-naming.md",
    ".agents/skills/branch-naming/SKILL.md",
    "docs/governance/branch-naming.md",
    "docs/governance/branch-naming-policy.md",
    "docs/governance/branch-and-commit-policy.md",
    ".github/workflows/branch-name-enforcement.yml",
    ".github/hooks/branch-name-enforcement.json",
    ".codex/hooks.json",
)
sys.path.insert(0, str(ROOT / "scripts"))


from repository_access import GitHubAPIError
from pending_actions import canonical_issue_branch
from adoption_reconciliation import HISTORICAL_BOOTSTRAP_BRANCH_POLICY_DOCUMENTS, reconcile_file


def extract_destination_branch_pattern(source: str) -> str:
    """Extract one literal PATTERN or BRANCH_PATTERN without executing destination code."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc
    patterns = []
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = {
            target.id for target in targets
            if isinstance(target, ast.Name) and target.id in {"PATTERN", "BRANCH_PATTERN"}
        }
        if not names:
            continue
        value = node.value
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Attribute)
            and isinstance(value.func.value, ast.Name)
            and value.func.value.id == "re"
            and value.func.attr == "compile"
            and len(value.args) == 1
            and not value.keywords
        ):
            value = value.args[0]
        try:
            pattern = ast.literal_eval(value)
        except (ValueError, TypeError) as exc:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc
        if not isinstance(pattern, str) or not pattern or len(pattern) > 4096:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
        re.compile(pattern)
        patterns.append(pattern)
    if len(patterns) != 1:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    return patterns[0]


def extract_javascript_destination_branch_pattern(source: str) -> str:
    """Extract exactly one literal BRANCH_NAME_PATTERN regex without executing JavaScript."""
    if not isinstance(source, str) or not source or len(source) > 65536:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    matches = re.findall(
        r"(?m)^\s*const\s+BRANCH_NAME_PATTERN\s*=\s*/((?:\\.|[^/\r\n])*)/;\s*$",
        source,
    )
    if len(matches) != 1:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    pattern = matches[0].replace(r"\/", "/")
    if not pattern or len(pattern) > 4096:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc
    return pattern


def _strict_json_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
        result[key] = value
    return result


def valid_attested_branch_candidate(candidate: str, pattern: str) -> bool:
    """Require both the attested pattern and Git's conservative branch-ref syntax."""
    if not isinstance(candidate, str) or not re.fullmatch(r"[A-Za-z0-9._/-]+", candidate):
        return False
    if candidate.startswith("/") or candidate.endswith("/") or "//" in candidate or ".." in candidate:
        return False
    if any(
        not part or part.startswith(".") or part.endswith(".") or part.endswith(".lock")
        for part in candidate.split("/")
    ):
        return False
    return re.fullmatch(pattern, candidate) is not None


def load_destination_branch_policy_attestation(
    repository: str,
    attestation_path: str,
    attestation_content: bytes,
    attestation: dict,
    present: dict[str, dict],
    cache: dict[str, bytes],
) -> dict:
    """Validate a destination-owned, hash-bound branch-policy attestation v1."""
    if set(attestation) != {
        "schema_version",
        "branch_pattern",
        "preferred_branch_template",
        "validator",
        "bound_files",
    }:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    if type(attestation.get("schema_version")) is not int or attestation["schema_version"] != 1:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")

    pattern = attestation.get("branch_pattern")
    if not isinstance(pattern, str) or not pattern or len(pattern) > 4096:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc

    if present[attestation_path].get("mode") != "100644":
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")

    preferred_template = attestation.get("preferred_branch_template")
    if (
        not isinstance(preferred_template, str)
        or not preferred_template
        or len(preferred_template) > 256
        or preferred_template.count("{issue_number}") != 1
    ):
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    literal_template = preferred_template.replace("{issue_number}", "")
    if "{" in literal_template or "}" in literal_template:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    for issue_number in (1, 123456):
        candidate = preferred_template.replace("{issue_number}", str(issue_number))
        if not valid_attested_branch_candidate(candidate, pattern):
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")

    validator = attestation.get("validator")
    if not isinstance(validator, dict) or set(validator) != {"path", "sha256"}:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    validator_path = validator.get("path")
    validator_sha256 = validator.get("sha256")
    allowed_validators = {
        "scripts/validate_branch_name.py",
        "scripts/validate-branch-name.mjs",
        "scripts/policy.py",
        "scripts/check_branch_name.py",
    }
    if (
        validator_path not in allowed_validators
        or validator_path not in present
        or not isinstance(validator_sha256, str)
        or not re.fullmatch(r"[0-9a-f]{64}", validator_sha256)
    ):
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")

    bound_files = attestation.get("bound_files")
    if not isinstance(bound_files, dict):
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    expected_paths = set(present) - {attestation_path}
    if set(bound_files) != expected_paths or validator_path not in bound_files:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    if bound_files.get(validator_path) != validator_sha256:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")

    verified_hashes = {}
    for path in sorted(expected_paths):
        digest = bound_files.get(path)
        if (
            not isinstance(path, str)
            or not valid_relative_path(path)
            or present[path].get("mode") not in {"100644", "100755"}
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
        content = decode_blob(repository, present[path], cache)
        actual = sha256(content, path)
        if actual != digest:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
        verified_hashes[path] = actual

    attestation_sha256 = sha256(attestation_content, attestation_path)
    verified_hashes[attestation_path] = attestation_sha256
    return {
        "contract": "destination-branch-attestation-v1",
        "attestation_path": attestation_path,
        "attestation_sha256": attestation_sha256,
        "validator_path": validator_path,
        "validator_sha256": validator_sha256,
        "bound_files": {path: verified_hashes[path] for path in sorted(expected_paths)},
        "preferred_branch_template": preferred_template,
        "source_paths": sorted(verified_hashes),
        "source_sha256": {path: verified_hashes[path] for path in sorted(verified_hashes)},
        "pattern": pattern,
    }


def _tree_entry_blob_sha(entry: dict | None) -> str | None:
    """Return a verified blob SHA from REST (sha) or GraphQL (oid) tree entries."""
    if not isinstance(entry, dict):
        return None
    candidates = [value for value in (entry.get("oid"), entry.get("sha")) if value is not None]
    if not candidates or len(set(candidates)) != 1:
        return None
    value = candidates[0]
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        return None
    return value


def _historical_bootstrap_default_blob_sha(
    path: str,
    target_manifest: dict | None,
    source_repository: str | None,
) -> str | None:
    """Return a historical default-doc blob only for a verified release source pair."""
    if source_repository != SOURCE_REPOSITORY or not isinstance(target_manifest, dict):
        return None
    applied_state = target_manifest.get("applied_state") or {}
    desired_state = target_manifest.get("desired_state") or {}
    components = desired_state.get("components") or {}
    bootstrap_component = components.get("github-repository-bootstrap")
    if not isinstance(bootstrap_component, dict):
        return None
    version = bootstrap_component.get("version")
    source_commit = applied_state.get("source_commit")
    if applied_state.get("source_repository") != SOURCE_REPOSITORY:
        return None
    if not isinstance(source_commit, str) or not SHA_RE.fullmatch(source_commit):
        return None
    release_files = HISTORICAL_BOOTSTRAP_BRANCH_POLICY_DOCUMENTS.get((version, source_commit), {})
    metadata = release_files.get(path) if isinstance(release_files, dict) else None
    if not isinstance(metadata, dict):
        return None
    source_path = metadata.get("source_path")
    expected_sha256 = metadata.get("sha256")
    expected_blob_sha = metadata.get("blob_sha")
    if (
        not isinstance(source_path, str)
        or not isinstance(expected_sha256, str)
        or not isinstance(expected_blob_sha, str)
        or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
        or not re.fullmatch(r"[0-9a-f]{40}", expected_blob_sha)
    ):
        return None
    try:
        historical_content = (ROOT / source_path).read_bytes()
    except OSError as exc:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc
    if sha256(historical_content, source_path) != expected_sha256:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    return expected_blob_sha


def load_destination_branch_policy(
    repository: str,
    entries: dict[str, dict],
    cache: dict[str, bytes],
    *,
    source_entries: dict[str, dict] | None = None,
    target_manifest: dict | None = None,
    source_repository: str | None = None,
) -> dict:
    """Bind a literal destination policy or an exact immutable Bootstrap default."""
    present = {path: entries[path] for path in DESTINATION_BRANCH_POLICY_PATHS if path in entries}
    source_entries = source_entries or {}
    attestation_paths = [
        path for path in ("branch-policy.json", ".github/branch-policy.json")
        if path in present
    ]
    if len(attestation_paths) > 1:
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    if attestation_paths:
        attestation_path = attestation_paths[0]
        attestation_content = decode_blob(repository, present[attestation_path], cache)
        try:
            attestation = json.loads(
                attestation_content.decode("utf-8"),
                object_pairs_hook=_strict_json_object,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc
        if isinstance(attestation, dict) and "schema_version" in attestation:
            if attestation.get("schema_version") != 1:
                raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
            return load_destination_branch_policy_attestation(
                repository,
                attestation_path,
                attestation_content,
                attestation,
                present,
                cache,
            )
    loader_path = "scripts/branch_name_policy.py"
    enforcement_paths = (
        ".github/workflows/branch-name-enforcement.yml",
        ".github/hooks/branch-name-enforcement.json",
    )
    informational_paths = (
        "docs/branch-naming-policy.md",
        ".agents/skills/branch-naming/SKILL.md",
    )
    for path in (loader_path, *enforcement_paths, *informational_paths):
        if path in present:
            expected_sha = _tree_entry_blob_sha(source_entries.get(path, {}))
            actual_sha = _tree_entry_blob_sha(present[path])
            historical_sha = _historical_bootstrap_default_blob_sha(
                path, target_manifest, source_repository
            )
            if actual_sha != expected_sha and actual_sha != historical_sha:
                raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
            if not expected_sha and not historical_sha:
                raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    json_paths = [path for path in ("branch-policy.json", ".github/branch-policy.json") if path in present]
    if "scripts/validate-branch-name.mjs" in present:
        validator_paths = ["scripts/validate-branch-name.mjs"]
    elif "scripts/validate_branch_name.py" in present:
        validator_paths = ["scripts/validate_branch_name.py"]
    elif "scripts/policy.py" in present:
        validator_paths = ["scripts/policy.py"]
    elif "scripts/check_branch_name.py" in present:
        validator_paths = ["scripts/check_branch_name.py"]
    else:
        validator_paths = []

    policy_document_paths = {
        "docs/governance/branch-naming.md",
        "docs/governance/branch-naming-policy.md",
        "docs/governance/branch-and-commit-policy.md",
    }
    markers = (
        set(present) - set(validator_paths) - set(json_paths)
        - {loader_path} - set(enforcement_paths) - set(informational_paths)
        - policy_document_paths
    )
    patterns = []
    digests = {}
    for path in validator_paths:
        content = decode_blob(repository, present[path], cache)
        digests[path] = sha256(content, path)
        if path == "scripts/check_branch_name.py":
            source_sha = _tree_entry_blob_sha((source_entries or {}).get(path, {}))
            if source_sha and _tree_entry_blob_sha(present[path]) == source_sha:
                # The exact pinned Bootstrap default uses a composed f-string PATTERN.
                # Bind its immutable blob instead of evaluating destination code.
                continue
        decoded = content.decode("utf-8")
        if path == "scripts/validate-branch-name.mjs":
            patterns.append(extract_javascript_destination_branch_pattern(decoded))
        else:
            patterns.append(extract_destination_branch_pattern(decoded))
    for path in json_paths:
        content = decode_blob(repository, present[path], cache)
        try:
            policy = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED") from exc
        pattern = policy.get("branch_pattern", policy.get("pattern")) if isinstance(policy, dict) else None
        if not isinstance(pattern, str) or not pattern or len(pattern) > 4096:
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
        re.compile(pattern)
        patterns.append(pattern)
        digests[path] = sha256(content, path)
    support_paths = [
        path for path in (
            loader_path,
            *enforcement_paths,
            *informational_paths,
            *sorted(policy_document_paths),
        )
        if path in present
    ]
    if patterns:
        if len(set(patterns)) != 1:
            raise ValueError("DESTINATION_BRANCH_POLICY_CONFLICT")
        for path in support_paths:
            content = decode_blob(repository, present[path], cache)
            digests[path] = sha256(content, path)
        return {
            "contract": "destination-branch-pattern-v1",
            "source_paths": sorted(validator_paths + json_paths + support_paths),
            "source_sha256": {path: digests[path] for path in sorted(digests)},
            "pattern": patterns[0],
        }

    default_validator_path = "scripts/check_branch_name.py"
    default_validator_matches = (
        default_validator_path in present
        and bool(_tree_entry_blob_sha(source_entries.get(default_validator_path, {})))
        and _tree_entry_blob_sha(present[default_validator_path]) == _tree_entry_blob_sha(source_entries[default_validator_path])
    )
    default_loader_matches = (
        loader_path not in present
        or (
            bool(_tree_entry_blob_sha(source_entries.get(loader_path, {})))
            and _tree_entry_blob_sha(present[loader_path]) == _tree_entry_blob_sha(source_entries[loader_path])
        )
    )
    enforcement_matches = all(
        bool(_tree_entry_blob_sha(source_entries.get(path, {})))
        and _tree_entry_blob_sha(present[path]) == _tree_entry_blob_sha(source_entries[path])
        for path in enforcement_paths if path in present
    )
    has_custom_policy = (
        any(
            path in present
            and _tree_entry_blob_sha(present[path]) != _tree_entry_blob_sha(source_entries.get(path, {}))
            for path in (
                "scripts/validate-branch-name.mjs",
                "scripts/validate_branch_name.py",
                "scripts/policy.py",
            )
        )
        or bool(json_paths)
        or any(
            path in present
            and _tree_entry_blob_sha(present[path]) != _tree_entry_blob_sha(source_entries.get(path, {}))
            for path in policy_document_paths
        )
    )
    if (
        default_validator_matches
        and default_loader_matches
        and enforcement_matches
        and not has_custom_policy
        and not markers
    ):
        default_paths = [default_validator_path, *support_paths]
        for path in default_paths:
            content = decode_blob(repository, present[path], cache)
            digests[path] = sha256(content, path)
        return {
            "contract": "bootstrap-no-slug-v1",
            "source_paths": sorted(default_paths),
            "source_sha256": {path: digests[path] for path in sorted(digests)},
            "bootstrap_default_source_blobs": {
                path: _tree_entry_blob_sha(present[path]) for path in sorted(default_paths)
            },
            "pattern": None,
        }

    if (
        markers
        or bool(policy_document_paths & set(present))
        or loader_path in present
        or any(path in present for path in enforcement_paths)
    ):
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    return {
        "contract": "bootstrap-no-slug-v1",
        "source_paths": [],
        "source_sha256": {},
        "pattern": None,
    }




def validate_destination_branch_policy_attestation_ownership(
    destination_branch_policy: dict | None,
    source_manifest: dict,
    target_manifest: dict,
) -> None:
    """Keep the destination-owned attestation outside Bootstrap-managed paths."""
    if not isinstance(destination_branch_policy, dict) or destination_branch_policy.get("contract") != "destination-branch-attestation-v1":
        return
    attestation_path = destination_branch_policy.get("attestation_path")
    source_paths = (
        (source_manifest.get("desired_state") or {}).get("managed_paths") or {}
    )
    target_paths = (
        (target_manifest.get("desired_state") or {}).get("managed_paths") or {}
    )
    if attestation_path in source_paths:
        raise ValueError("DESTINATION_BRANCH_POLICY_ATTESTATION_MUST_BE_DESTINATION_OWNED")
    target_entry = target_paths.get(attestation_path)
    if target_entry is not None and target_entry.get("owner") != "repository-owned":
        raise ValueError("DESTINATION_BRANCH_POLICY_ATTESTATION_MUST_BE_DESTINATION_OWNED")



def template_update_branch_name(
    issue_number: int,
    source_commit: str,
    *,
    self_adoption: bool = False,
    destination_branch_policy: dict | None = None,
) -> str:
    """Choose a deterministic issue branch accepted by the exact destination policy."""
    if type(issue_number) is not int or issue_number < 1:
        raise ValueError("Issue number must be a positive integer")
    if not SHA_RE.fullmatch(source_commit or ""):
        raise ValueError("source_commit must be a full lowercase commit SHA")
    canonical = canonical_issue_branch(issue_number, "chore")
    if self_adoption:
        return canonical
    if destination_branch_policy is None:
        raise ValueError("DESTINATION_BRANCH_POLICY_REQUIRED")
    policy = destination_branch_policy
    if policy.get("contract") == "destination-branch-attestation-v1":
        template = policy.get("preferred_branch_template")
        pattern = policy.get("pattern")
        if not isinstance(template, str) or not isinstance(pattern, str):
            raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
        candidate = template.replace("{issue_number}", str(issue_number))
        if not valid_attested_branch_candidate(candidate, pattern):
            raise ValueError("DESTINATION_BRANCH_NAME_REJECTED")
        return candidate
    if policy.get("contract") == "bootstrap-no-slug-v1" and policy.get("pattern") is None:
        return canonical
    if policy.get("contract") != "destination-branch-pattern-v1" or not isinstance(policy.get("pattern"), str):
        raise ValueError("DESTINATION_BRANCH_POLICY_UNSUPPORTED")
    candidates = (canonical, f"chore/issue-{issue_number}-update-shared-template")
    for candidate in candidates:
        if re.fullmatch(policy["pattern"], candidate):
            return candidate
    raise ValueError("DESTINATION_BRANCH_NAME_REJECTED")


def format_update_pr_body(issue_number: int, summary: str) -> str:
    """Include the machine-required Issue reference and GitHub's merge-close directive."""
    if type(issue_number) is not int or issue_number < 1:
        raise ValueError("Issue number must be a positive integer")
    if not isinstance(summary, str) or not summary:
        raise ValueError("summary must be non-empty text")
    return (
        "## Summary\n" + summary
        + "- The destination default branch was not modified; its own PR checks and maintainers control merge.\n\n"
        + "Review the changed files and destination CI before merging.\n\n"
        + f"Issue: #{issue_number}\n"
        + f"Closes #{issue_number}"
    )




def validate_source_version_consistency(source_version: str, source_manifest: dict) -> str:
    """Require the immutable source VERSION and manifest component version to agree."""
    normalized_version = source_version.strip() if isinstance(source_version, str) else ""
    desired_state = source_manifest.get("desired_state") if isinstance(source_manifest, dict) else None
    components = desired_state.get("components") if isinstance(desired_state, dict) else None
    component = components.get("github-repository-bootstrap") if isinstance(components, dict) else None
    manifest_version = component.get("version") if isinstance(component, dict) else None
    if not normalized_version or not isinstance(manifest_version, str) or not manifest_version:
        raise SourceCheckoutError(
            "SOURCE_VERSION_METADATA_INVALID",
            "immutable Bootstrap source VERSION or manifest component version is missing",
        )
    if normalized_version != manifest_version:
        raise SourceCheckoutError(
            "SOURCE_VERSION_MISMATCH",
            "immutable Bootstrap source VERSION does not match its manifest component version",
        )
    return normalized_version

def read_source_version(source_root: Path, source_tree: dict, source_cache: dict[str, bytes]) -> str:
    """Read VERSION from the exact immutable source tree, never the candidate checkout HEAD."""
    entry = source_tree.get("VERSION") if isinstance(source_tree, dict) else None
    if not isinstance(entry, dict):
        raise SourceCheckoutError(
            "SOURCE_VERSION_METADATA_INVALID",
            "immutable Bootstrap source VERSION file is missing or unreadable",
        )
    try:
        return decode_local_source_blob(source_root, entry, source_cache).decode("utf-8")
    except (UnicodeDecodeError, ValueError) as exc:
        raise SourceCheckoutError(
            "SOURCE_VERSION_METADATA_INVALID",
            "immutable Bootstrap source VERSION file is missing, non-regular, or unreadable",
        ) from exc


def prepare_self_adoption_target_manifest(
    target_manifest: dict,
    planned_manifest: dict,
    *,
    source_repository: str,
    release: dict,
    destination_base_sha: str,
    candidate_sha: str,
) -> dict:
    """Apply self-adoption provenance without normalizing destination-owned metadata."""
    planned_applied_state = planned_manifest.get("applied_state") if isinstance(planned_manifest, dict) else None
    if not isinstance(planned_applied_state, dict) or planned_applied_state.get("status") != "APPLIED":
        raise ValueError("SELF_ADOPTION_APPLIED_STATE_INVALID")
    if (
        planned_applied_state.get("source_repository") != source_repository
        or planned_applied_state.get("source_commit") != release.get("source_commit")
        or planned_applied_state.get("destination_base_sha") != destination_base_sha
    ):
        raise ValueError("SELF_ADOPTION_APPLIED_STATE_MISMATCH")
    updated = prepare_self_adoption_manifest(
        target_manifest,
        source_repository=source_repository,
        release=release,
        destination_base_sha=destination_base_sha,
        candidate_sha=candidate_sha,
    )
    updated["applied_state"] = copy.deepcopy(planned_applied_state)
    for key, value in target_manifest.items():
        if key not in {"template_provenance", "template_distribution", "applied_state"} and updated.get(key) != value:
            raise ValueError("SELF_ADOPTION_UNEXPECTED_MANIFEST_CHANGE")
    if updated.get("desired_state") != target_manifest.get("desired_state"):
        raise ValueError("SELF_ADOPTION_MANAGED_METADATA_CHANGED")
    return updated


def build_self_adoption_manifest_only_plan(
    target_manifest: dict,
    *,
    source_repository: str,
    source_commit: str,
    destination_base_sha: str,
) -> dict:
    """Prepare a manifest-only self-adoption plan without reconciling managed files."""
    if not isinstance(target_manifest, dict):
        raise ValueError("SELF_ADOPTION_TARGET_MANIFEST_INVALID")
    updated_manifest = copy.deepcopy(target_manifest)
    applied_state = updated_manifest.setdefault("applied_state", {})
    if not isinstance(applied_state, dict):
        raise ValueError("SELF_ADOPTION_APPLIED_STATE_INVALID")
    operations = applied_state.setdefault("operations", [])
    if not isinstance(operations, list):
        raise ValueError("SELF_ADOPTION_APPLIED_OPERATIONS_INVALID")
    applied_state.update({
        "status": "APPLIED",
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": destination_base_sha,
    })
    return {
        "status": "READY",
        "updated_manifest": updated_manifest,
        "operations": [],
        "conflicts": [],
        "changed_paths": ["bootstrap-manifest.json"],
        "plan_mode": "SELF_ADOPTION",
    }


def verify_self_adoption_candidate_in_destination(
    source_root: Path,
    candidate_sha: str,
    destination_base_sha: str,
) -> None:
    """Require the selected candidate to be integrated into the exact destination base."""
    result = run_source_git(
        source_root, "merge-base", "--is-ancestor", candidate_sha, destination_base_sha, check=False
    )
    if result.returncode == 0:
        return
    if result.returncode == 1:
        raise ValueError("SELF_ADOPTION_CANDIDATE_NOT_IN_DESTINATION")
    raise SourceCheckoutError(
        "SELF_ADOPTION_DESTINATION_ANCESTRY_UNKNOWN",
        "could not verify that the candidate is an ancestor of the destination base",
    )


def api(method: str, endpoint: str, payload: dict | None = None):
    return _repository_access.api(method, endpoint, payload)




def api_get_compare(repository: str, base_sha: str, head_sha: str) -> dict:
    return _repository_access.api_get_compare(repository, base_sha, head_sha)




def api_get_repository_rulesets(repository: str) -> list[dict]:
    return _repository_access.api_get_repository_rulesets(repository)


def api_get_repository_ruleset(repository: str, ruleset_id: int) -> dict:
    return _repository_access.api_get_repository_ruleset(repository, ruleset_id)


def api_patch_ref(repository: str, branch: str, sha: str) -> dict:
    return _repository_access.api_patch_ref(repository, branch, sha)




def graphql(query: str, variables: dict) -> dict:
    return _repository_access.graphql(query, variables)




def create_pull_request_rest(repository: str, *, title: str, body: str, head: str, base: str) -> dict:
    return _repository_access.create_pull_request_rest(repository, title=title, body=body, head=head, base=base)




def repository_snapshot(repository: str) -> dict:
    return _repository_access.repository_snapshot(repository, graphql_fn=graphql)




def graphql_commit(repository: str, expression: str) -> dict:
    return _repository_access.graphql_commit(repository, expression, graphql_fn=graphql)




def graphql_ref(repository: str, qualified_name: str) -> dict | None:
    return _repository_access.graphql_ref(repository, qualified_name, graphql_fn=graphql)




def graphql_tree_entries(repository: str, tree_oid: str) -> list[dict]:
    return _repository_access.graphql_tree_entries(repository, tree_oid, graphql_fn=graphql)




def graphql_blob_text(repository: str, blob_oid: str) -> bytes:
    return _repository_access.graphql_blob_text(repository, blob_oid, graphql_fn=graphql)




def graphql_open_issues(repository: str, marker: str) -> list[dict]:
    return _repository_access.graphql_open_issues(repository, marker, graphql_fn=graphql)




def graphql_open_pulls(repository: str, branch: str, base: str) -> list[dict]:
    return _repository_access.graphql_open_pulls(repository, branch, base, graphql_fn=graphql)




def graphql_pull(repository: str, number: int) -> dict:
    return _repository_access.graphql_pull(repository, number, graphql_fn=graphql)




def graphql_issue(repository: str, number: int) -> dict:
    return _repository_access.graphql_issue(repository, number, graphql_fn=graphql)




def valid_repository(value: str) -> bool:
    return _repository_access.valid_repository(value)




def valid_relative_path(value: str) -> bool:
    return _repository_access.valid_relative_path(value)




def reconcile_agent_policy(source: bytes, destination: bytes) -> bytes | None:
    """Preserve only the consumer-owned trusted actor allowlist during a shared policy update."""
    try:
        source_doc = json.loads(source.decode("utf-8"))
        destination_doc = json.loads(destination.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    expected_keys = {"schema_version", "trusted_actor_ids", "enabled_task_types"}
    if not isinstance(source_doc, dict) or not isinstance(destination_doc, dict):
        return None
    if set(source_doc) != expected_keys or set(destination_doc) != expected_keys:
        return None
    if source_doc.get("schema_version") != 1 or destination_doc.get("schema_version") != 1:
        return None
    source_tasks = source_doc.get("enabled_task_types")
    destination_tasks = destination_doc.get("enabled_task_types")
    if not isinstance(source_tasks, list) or source_tasks != destination_tasks:
        return None

    def valid_actor_ids(value: object) -> bool:
        return (
            isinstance(value, list)
            and all(type(actor_id) is int and actor_id > 0 for actor_id in value)
            and len(value) == len(set(value))
        )

    source_ids = source_doc.get("trusted_actor_ids")
    destination_ids = destination_doc.get("trusted_actor_ids")
    if not valid_actor_ids(source_ids) or not valid_actor_ids(destination_ids):
        return None
    merged = copy.deepcopy(source_doc)
    merged["trusted_actor_ids"] = sorted(set(source_ids) | set(destination_ids))
    if merged == destination_doc:
        return destination
    return (json.dumps(merged, indent=2) + "\n").encode("utf-8")


def agent_policy_preservation_verification(
    managed_path: str,
    source_digest: str,
    current: bytes | None,
    current_mode: str | None,
    operation: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Describe the valid consumer-owned actor allowlist when no policy write is needed."""
    if (
        managed_path != ".github/agent-policy.json"
        or current is None
        or current_mode not in ("100644", "100755")
        or operation is not None
    ):
        return None
    current_digest = sha256(current, managed_path)
    if current_digest == source_digest:
        return None
    return {
        "path": managed_path,
        "status": "PRESERVED_CUSTOMIZATION",
        "code": "AGENT_POLICY_CUSTOMIZATION_PRESERVED",
        "expected_sha256": source_digest,
        "actual_sha256": current_digest,
        "planned_sha256": current_digest,
        "mode": current_mode,
        "planned_mode": current_mode,
        "owner": "bootstrap-managed",
    }


def destination_head_is_current(expected_sha: str, actual_sha: str | None) -> bool:
    return bool(SHA_RE.fullmatch(expected_sha)) and actual_sha == expected_sha


def branch_content_matches_plan(
    parent_sha: str | None,
    expected_parent_sha: str,
    expected_files: dict[str, bytes],
    actual_files: dict[str, bytes],
) -> bool:
    if parent_sha != expected_parent_sha:
        return False
    return all(
        path in actual_files and sha256(actual_files[path], path) == sha256(content, path)
        for path, content in expected_files.items()
    )


def branch_tree_matches_plan(
    parent_sha: str | None,
    expected_parent_sha: str,
    expected_files: dict[str, bytes],
    expected_modes: dict[str, str],
    actual_entries: dict[str, dict],
    actual_files: dict[str, bytes],
) -> bool:
    """Verify parent, exact blob content, regular-file type, and Git mode."""
    if not branch_content_matches_plan(parent_sha, expected_parent_sha, expected_files, actual_files):
        return False
    return all(
        isinstance(actual_entries.get(path), dict)
        and actual_entries[path].get("type") == "blob"
        and actual_entries[path].get("mode") == expected_modes.get(path)
        for path in expected_files
    )


def _three_way_merge_bytes(base: bytes, pull_head: bytes, current_base: bytes) -> bytes | None:
    """Merge text changes from an adoption PR and a moved default branch without choosing a side."""
    if pull_head == base:
        return current_base
    if current_base == base:
        return pull_head
    if pull_head == current_base:
        return pull_head
    try:
        base.decode("utf-8")
        pull_head.decode("utf-8")
        current_base.decode("utf-8")
    except UnicodeDecodeError:
        return None

    with tempfile.TemporaryDirectory(prefix="bootstrap-three-way-") as directory:
        root = Path(directory)
        current_path = root / "current"
        base_path = root / "base"
        pull_path = root / "pull"
        current_path.write_bytes(current_base)
        base_path.write_bytes(base)
        pull_path.write_bytes(pull_head)
        result = subprocess.run(
            [
                "git", "merge-file", "-p",
                "-L", "current-default",
                "-L", "merge-base",
                "-L", "existing-adoption",
                str(current_path), str(base_path), str(pull_path),
            ],
            capture_output=True,
            check=False,
        )
    if result.returncode != 0:
        return None
    return result.stdout


def merge_existing_pr_trees(
    merge_base_tree: dict[str, dict[str, object] | None],
    pull_head_tree: dict[str, dict[str, object] | None],
    current_base_tree: dict[str, dict[str, object] | None],
) -> tuple[dict[str, dict[str, object] | None], list[dict[str, str]]]:
    """Three-way merge PR changes onto the live default tree; never silently resolve conflicts."""
    merged: dict[str, dict[str, object] | None] = {}
    conflicts: list[dict[str, str]] = []
    paths = set(merge_base_tree) | set(pull_head_tree) | set(current_base_tree)
    for path in sorted(paths):
        base = merge_base_tree.get(path)
        pull = pull_head_tree.get(path)
        current = current_base_tree.get(path)
        if pull == base:
            merged[path] = current
            continue
        if current == base:
            merged[path] = pull
            continue
        if pull == current:
            merged[path] = pull
            continue
        if base is None or pull is None or current is None:
            conflicts.append({"path": path, "reason": "DELETE_MODIFY_CONFLICT"})
            continue
        base_mode = base.get("mode")
        pull_mode = pull.get("mode")
        current_mode = current.get("mode")
        if any(mode not in ("100644", "100755") for mode in (base_mode, pull_mode, current_mode)):
            conflicts.append({"path": path, "reason": "UNSUPPORTED_FILE_MODE"})
            continue
        if (
            pull_mode != base_mode
            and current_mode != base_mode
            and pull_mode != current_mode
        ):
            conflicts.append({"path": path, "reason": "MODE_CONFLICT"})
            continue
        base_content = base.get("content")
        pull_content = pull.get("content")
        current_content = current.get("content")
        if not all(isinstance(value, bytes) for value in (base_content, pull_content, current_content)):
            conflicts.append({"path": path, "reason": "TREE_CONTENT_INVALID"})
            continue
        merged_content = _three_way_merge_bytes(base_content, pull_content, current_content)
        if merged_content is None:
            conflicts.append({"path": path, "reason": "CONTENT_CONFLICT"})
            continue
        merged[path] = {
            "content": merged_content,
            "mode": pull_mode if pull_mode != base_mode else current_mode,
        }
    return merged, conflicts


def validate_contract(
    manifest: dict,
    schema: dict,
    matrix: dict,
    matrix_schema: dict,
    expected_repository: str,
    *,
    check_component_compatibility: bool = True,
) -> None:
    from manifest_state import validate_schema
    from validate_component_compatibility import validate_matrix, validate_manifest_compatibility

    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        raise ValueError("unsupported manifest JSON Schema draft")
    errors = validate_schema(manifest, schema)
    if errors:
        raise ValueError("manifest contract invalid: " + "; ".join(errors))
    if manifest.get("schema_version") != 2:
        raise ValueError("only manifest schema v2 is supported for shared updates")
    if manifest.get("repository", "").lower() != expected_repository.lower():
        raise ValueError("manifest repository identity does not match the requested repository")
    errors = validate_matrix(matrix, matrix_schema)
    if check_component_compatibility:
        errors.extend(validate_manifest_compatibility(manifest, matrix))
    if errors:
        raise ValueError("component compatibility contract invalid: " + "; ".join(errors))


def validate_destination_manifest_for_update(
    manifest: dict,
    destination_schema: dict,
    source_schema: dict,
    matrix: dict,
    matrix_schema: dict,
    expected_repository: str,
) -> None:
    """Validate an existing manifest against the pinned source contract.

    The destination schema is itself a Bootstrap-managed file and may be older
    than the pinned source schema. Requiring the manifest to pass that stale
    schema before planning its replacement deadlocks forward-compatible
    schema-v2 updates. Keep the destination schema parseable and on the
    supported JSON Schema draft; its bytes and any local edits are reconciled
    later by the normal managed-path/base checks.
    """
    supported_draft = "https://json-schema.org/draft/2020-12/schema"
    if (
        not isinstance(destination_schema, dict)
        or destination_schema.get("$schema") != supported_draft
        or source_schema.get("$schema") != supported_draft
    ):
        raise ValueError("destination manifest schema uses an unsupported JSON Schema draft")
    validate_contract(
        manifest,
        source_schema,
        matrix,
        matrix_schema,
        expected_repository,
        check_component_compatibility=False,
    )


def is_branch_policy_path(path: str) -> bool:
    """Recognize untracked destination branch-governance files that must remain destination-owned."""
    if not valid_relative_path(path):
        return False
    normalized = path.casefold()
    name = PurePosixPath(normalized).name
    exact_names = {
        "branch-naming-policy.md", "branch-policy.md", "branch-policy.json",
        "branch-policy.yml", "branch-policy.yaml", "validate_branch_name.py",
        "branch_name_policy.py", "check_branch_name.py", "enforce_branch_name.py",
    }
    return (
        name in exact_names
        or normalized.startswith(".agents/skills/branch-naming/")
        or normalized.startswith(".agents/skills/branch-lifecycle/")
        or normalized.startswith(".github/workflows/branch-name-")
        or (
            normalized.startswith("scripts/")
            and "branch" in name
            and any(token in name for token in ("policy", "name", "validate", "check", "enforce"))
        )
        or (
            normalized.startswith("docs/")
            and "branch" in name
            and any(token in name for token in ("policy", "naming"))
        )
    )


def plan_update(
    destination_manifest: dict,
    source_manifest: dict,
    destination_files: dict[str, bytes],
    source_files: dict[str, bytes],
    destination_modes: dict[str, str],
    source_modes: dict[str, str],
    *,
    source_repository: str,
    source_commit: str,
    target_base_sha: str,
    reconciliation_bases: dict[str, bytes] | None = None,
) -> dict:
    """Build an all-or-nothing update plan without mutating either repository."""
    if not SHA_RE.fullmatch(source_commit):
        raise ValueError("source revision must be a full lowercase 40-character commit SHA")
    if not SHA_RE.fullmatch(target_base_sha):
        raise ValueError("destination base must be a full lowercase 40-character commit SHA")
    if destination_manifest.get("schema_version") != 2 or source_manifest.get("schema_version") != 2:
        raise ValueError("only manifest schema v2 is supported")
    dest_paths = destination_manifest["desired_state"]["managed_paths"]
    source_paths = source_manifest["desired_state"]["managed_paths"]
    updated = copy.deepcopy(destination_manifest)
    updated_paths = updated["desired_state"]["managed_paths"]
    changes: list[dict] = []
    conflicts: list[dict] = []
    reconciliation_evidence: list[dict] = []
    preserved_untracked_paths: list[str] = []
    reconciliation_bases = reconciliation_bases or {}
    seen_source_paths: set[str] = set()

    for path, source_entry in sorted(source_paths.items()):
        if source_entry.get("owner") != "bootstrap-managed":
            continue
        if not valid_relative_path(path):
            conflicts.append({"path": path, "reason": "UNSAFE_SOURCE_PATH"})
            continue
        destination_entry = dest_paths.get(path)
        if destination_entry and destination_entry.get("owner") != "bootstrap-managed":
            continue
        source_path = source_entry.get("source_path", path)
        if not valid_relative_path(source_path):
            conflicts.append({"path": path, "reason": "UNSAFE_SOURCE_PATH"})
            continue
        seen_source_paths.add(path)
        source_content = source_files.get(source_path)
        source_mode = source_modes.get(source_path)
        if source_content is None or source_mode not in ("100644", "100755"):
            conflicts.append({"path": path, "reason": "SOURCE_FILE_MISSING_OR_UNSAFE"})
            continue
        source_digest = sha256(source_content, path)
        if source_digest != source_entry.get("sha256"):
            conflicts.append({"path": path, "reason": "SOURCE_DIGEST_MISMATCH"})
            continue

        current_content = destination_files.get(path)
        current_mode = destination_modes.get(path)
        action = None
        planned_content = source_content
        if (
            path == ".github/agent-policy.json"
            and current_content is not None
            and sha256(current_content, path) != source_digest
        ):
            reconciled = reconcile_agent_policy(source_content, current_content)
            if reconciled is None:
                conflicts.append({"path": path, "reason": "MANAGED_PATH_DRIFT"})
                continue
            planned_content = reconciled
            if planned_content != current_content:
                action = "replace"
        elif destination_entry is None:
            if current_content is None:
                action = "create"
            elif sha256(current_content, path) == source_digest and current_mode in ("100644", "100755"):
                action = None
            elif is_branch_policy_path(path):
                updated_paths[path] = {"owner": "repository-owned"}
                preserved_untracked_paths.append(path)
                continue
            else:
                conflicts.append({"path": path, "reason": "UNTRACKED_DESTINATION_PATH"})
                continue
        elif current_content is None:
            action = "create"
        else:
            if current_mode not in ("100644", "100755"):
                conflicts.append({"path": path, "reason": "DESTINATION_NOT_REGULAR_FILE"})
                continue
            current_digest = sha256(current_content, path)
            if current_digest == source_digest:
                action = None
            elif isinstance(destination_entry.get("reconciliation"), dict):
                rule = destination_entry["reconciliation"]
                base = reconciliation_bases.get(path)
                if base is None:
                    conflicts.append({
                        "path": path,
                        "reason": "MANAGED_PATH_DRIFT",
                        "reconciliation_reason": "RECONCILIATION_BASE_MISSING",
                    })
                    continue
                reconciled = reconcile_file(
                    path=path,
                    source=source_content,
                    source_mode=source_mode,
                    destination=current_content,
                    destination_mode=current_mode,
                    base=base,
                    rule=rule,
                )
                if reconciled.get("status") != "READY" or not isinstance(reconciled.get("content"), bytes):
                    conflicts.append({
                        "path": path,
                        "reason": "MANAGED_PATH_DRIFT",
                        "reconciliation_reason": reconciled.get("kind") or reconciled.get("reason") or "RECONCILIATION_BLOCKED",
                    })
                    continue
                planned_content = reconciled["content"]
                if planned_content != current_content or source_mode != current_mode:
                    action = "replace"
                reconciliation_evidence.append({
                    "path": path,
                    "status": "READY",
                    "kind": reconciled.get("kind", "THREE_WAY_MERGE"),
                    "migration_id": reconciled.get("migration_id"),
                    "base_sha256": reconciled.get("base_sha256"),
                    "before_sha256": reconciled.get("before_sha256"),
                    "source_sha256": reconciled.get("source_sha256"),
                    "after_sha256": reconciled.get("after_sha256"),
                    "preserved_destination_changes": reconciled.get("preserved_destination_changes") is True,
                })
            elif current_digest == destination_entry.get("sha256"):
                action = "replace"
            elif path in reconciliation_bases:
                base = reconciliation_bases[path]
                rule = {
                    "version": 1,
                    "migration_id": "template-update-three-way-v1",
                    "base_sha256": sha256(base, path),
                }
                reconciled = reconcile_file(
                    path=path,
                    source=source_content,
                    source_mode=source_mode,
                    destination=current_content,
                    destination_mode=current_mode,
                    base=base,
                    rule=rule,
                )
                if reconciled.get("status") != "READY" or not isinstance(reconciled.get("content"), bytes):
                    conflicts.append({
                        "path": path,
                        "reason": "MANAGED_PATH_DRIFT",
                        "reconciliation_reason": reconciled.get("kind") or reconciled.get("reason") or "RECONCILIATION_BLOCKED",
                    })
                    continue
                planned_content = reconciled["content"]
                if planned_content != current_content or source_mode != current_mode:
                    action = "replace"
                reconciliation_evidence.append({
                    "path": path,
                    "status": "READY",
                    "kind": reconciled.get("kind", "THREE_WAY_MERGE"),
                    "migration_id": reconciled.get("migration_id"),
                    "base_sha256": reconciled.get("base_sha256"),
                    "before_sha256": reconciled.get("before_sha256"),
                    "source_sha256": reconciled.get("source_sha256"),
                    "after_sha256": reconciled.get("after_sha256"),
                    "preserved_destination_changes": reconciled.get("preserved_destination_changes") is True,
                })
            else:
                conflicts.append({"path": path, "reason": "MANAGED_PATH_DRIFT"})
                continue

        planned_digest = sha256(planned_content, path)
        updated_entry = {
            "owner": "bootstrap-managed",
            "sha256": planned_digest,
            "source_path": source_path,
        }
        if planned_content != source_content:
            updated_entry["source_sha256"] = source_digest
        if isinstance(destination_entry, dict) and isinstance(destination_entry.get("reconciliation"), dict):
            updated_entry["reconciliation"] = copy.deepcopy(destination_entry["reconciliation"])
        updated_paths[path] = updated_entry
        if action:
            changes.append({
                "path": path,
                "action": action,
                "mode": source_mode,
                "content": planned_content,
                "expected_sha256": planned_digest,
            })

    for path, entry in sorted(dest_paths.items()):
        if entry.get("owner") == "bootstrap-managed" and path not in seen_source_paths:
            conflicts.append({"path": path, "reason": "SOURCE_OWNERSHIP_RETIRED"})

    if conflicts:
        return {
            "status": "BLOCKED",
            "operations": [],
            "conflicts": conflicts,
            "reconciliation_evidence": reconciliation_evidence,
            "preserved_untracked_paths": preserved_untracked_paths,
            "updated_manifest": None,
        }

    manifest_changed = updated_paths != dest_paths
    provenance = {
        "source_repository": source_repository,
        "source_commit": source_commit,
        "destination_base_sha": target_base_sha,
    }
    prior_applied = updated.get("applied_state", {})
    if not changes and not manifest_changed and all(prior_applied.get(key) == value for key, value in provenance.items()):
        return {
            "status": "NOOP",
            "operations": [],
            "conflicts": [],
            "reconciliation_evidence": reconciliation_evidence,
            "preserved_untracked_paths": preserved_untracked_paths,
            "updated_manifest": updated,
        }

    updated["applied_state"] = {
        "status": "APPLIED",
        **provenance,
        "operations": [
            {
                "path": item["path"],
                "action": item["action"],
                "status": "applied",
                "expected_sha256": item["expected_sha256"],
            }
            for item in changes
        ],
    }
    return {
        "status": "READY",
        "operations": changes,
        "conflicts": [],
        "reconciliation_evidence": reconciliation_evidence,
        "preserved_untracked_paths": preserved_untracked_paths,
        "updated_manifest": updated,
    }


def gateway_component_pinned(manifest: dict) -> bool:
    state = manifest.get("desired_state")
    components = state.get("components") if isinstance(state, dict) else None
    gateway = components.get("github-agent-gateway") if isinstance(components, dict) else None
    return isinstance(gateway, dict)


def gateway_child_update_required(source_manifest: dict, destination_manifest: dict) -> bool:
    """Require a child result when the source Gateway component pin changes."""
    if not gateway_component_pinned(source_manifest):
        return False
    source_components = source_manifest["desired_state"]["components"]
    destination_state = destination_manifest.get("desired_state")
    destination_components = destination_state.get("components") if isinstance(destination_state, dict) else None
    destination_gateway = destination_components.get("github-agent-gateway") if isinstance(destination_components, dict) else None
    return source_components["github-agent-gateway"] != destination_gateway


def gateway_child_plan_enabled(source_manifest: dict, destination_manifest: dict, gateway_child_result: dict | None) -> bool:
    """Use a supplied verified child result, or require one when the Gateway pin changes."""
    return gateway_component_pinned(source_manifest) and (
        gateway_child_result is not None or gateway_child_update_required(source_manifest, destination_manifest)
    )

def merge_source_components(
    destination_manifest: dict,
    source_manifest: dict,
    *,
    source_commit: str,
    destination_files: dict[str, bytes] | None = None,
) -> dict:
    """Advance functional component pins while preserving destination-owned workflow contracts."""
    destination_state = destination_manifest.get("desired_state")
    source_state = source_manifest.get("desired_state")
    destination_components = destination_state.get("components") if isinstance(destination_state, dict) else None
    source_components = source_state.get("components") if isinstance(source_state, dict) else None
    if not isinstance(destination_components, dict) or not isinstance(source_components, dict):
        raise ValueError("destination and source manifests must declare component maps")
    if not isinstance(source_commit, str) or not SHA_RE.fullmatch(source_commit):
        raise ValueError("Template Update source commit must be a full immutable SHA")
    updated = copy.deepcopy(destination_manifest)
    merged = copy.deepcopy(destination_components)
    for name, component in source_components.items():
        if not isinstance(name, str) or not isinstance(component, dict):
            raise ValueError("source component declarations must be named objects")
        merged[name] = copy.deepcopy(component)
    bootstrap_component = merged.get("github-repository-bootstrap")
    if not isinstance(bootstrap_component, dict):
        raise ValueError("source manifest must declare the Bootstrap component")
    updated["desired_state"]["components"] = merged

    destination_paths = destination_state.get("managed_paths") if isinstance(destination_state, dict) else None
    task_workflow_entry = destination_paths.get(".github/workflows/agent-task.yml") if isinstance(destination_paths, dict) else None
    if isinstance(task_workflow_entry, dict) and task_workflow_entry.get("owner") in ("owner-managed", "repository-owned"):
        workflow_bytes = (destination_files or {}).get(".github/workflows/agent-task.yml")
        if not isinstance(workflow_bytes, bytes):
            raise ValueError("destination-owned Task workflow is missing or unreadable")
        gateway_component = merged.get("github-agent-gateway")
        gateway_contracts = gateway_component.get("contracts") if isinstance(gateway_component, dict) else None
        if not isinstance(gateway_contracts, dict):
            raise ValueError("source Gateway component has no workflow contract metadata")
        normalized_workflow = workflow_bytes.replace(b"\r\n", b"\n")
        gateway_contracts["task_workflow_normalized_sha1"] = hashlib.sha1(normalized_workflow).hexdigest()

    # Existing adopters created before the administration contract was added
    # must receive its desired policy through the ordinary manifest PR. Never
    # copy the source repository's observations or operation evidence into a
    # destination: a newly installed contract starts explicitly unobserved.
    source_admin = source_manifest.get("repository_administration")
    if "repository_administration" not in destination_manifest and isinstance(source_admin, dict):
        admin = copy.deepcopy(source_admin)
        observed = admin.get("observed")
        if isinstance(observed, dict):
            observed["status"] = "NOT_OBSERVED"
            observed["observed_at"] = None
            settings = observed.get("settings")
            if isinstance(settings, dict):
                for key in (
                    "allow_auto_merge", "delete_branch_on_merge",
                    "allow_merge_commit", "allow_rebase_merge", "allow_squash_merge",
                ):
                    settings[key] = None
            observed["rulesets"] = "UNVERIFIED"
        reconciliation = admin.get("reconciliation")
        if isinstance(reconciliation, dict):
            reconciliation["status"] = "NOT_REQUESTED"
            reconciliation["gateway_operation"] = "NOT_APPLICABLE"
            reconciliation["request_id"] = None
            reconciliation["readback"] = "NOT_ATTEMPTED"
        updated["repository_administration"] = admin
    return updated


def _permissions_cover(granted: dict, required: dict) -> bool:
    """Return whether every required GitHub permission is granted at the required level."""
    levels = {"read": 1, "write": 2, "admin": 3}
    if not isinstance(granted, dict) or not isinstance(required, dict):
        return False
    for permission, minimum in required.items():
        actual = granted.get(permission)
        if minimum not in levels or actual not in levels or levels[actual] < levels[minimum]:
            return False
    return True


TASK_V1_PERSISTENT_GATEWAY_PERMISSIONS = {
    "actions": "write",
    "contents": "read",
    "metadata": "read",
}


def update_gateway_child_manifest(manifest: dict, validation: dict) -> dict:
    """Update child files without downgrading the persistent Gateway instance qualification."""
    if not isinstance(manifest, dict) or not isinstance(validation, dict) or validation.get("status") != "READY":
        raise ValueError("Gateway child manifest update requires a READY validation")
    source = validation.get("source")
    qualification = validation.get("qualification")
    if not isinstance(source, dict) or not isinstance(qualification, dict):
        raise ValueError("Gateway child source and qualification evidence are required")
    gateway_identity = qualification.get("gateway")
    installation = qualification.get("installation")
    target = qualification.get("target")
    attestation = qualification.get("attestation")
    digest = ((attestation or {}).get("digest") or {}).get("value") if isinstance(attestation, dict) else None
    if (
        source.get("repository") != "mojtaba-arvin/github-agent-gateway"
        or not SHA_RE.fullmatch(source.get("commit", "") if isinstance(source.get("commit"), str) else "")
        or not isinstance(source.get("version"), str)
        or not source.get("version")
        or type(source.get("repository_id")) is not int
        or type(source.get("app_id")) is not int
        or qualification.get("qualified") is not True
        or qualification.get("status") != "GATEWAY_INSTANCE_QUALIFIED"
        or not isinstance(gateway_identity, dict)
        or gateway_identity.get("repository") != source.get("repository")
        or gateway_identity.get("repository_id") != source.get("repository_id")
        or gateway_identity.get("visibility") != source.get("visibility")
        or gateway_identity.get("ref") != source.get("commit")
        or gateway_identity.get("skill_version") != source.get("version")
        or not isinstance(installation, dict)
        or installation.get("verified") is not True
        or installation.get("app_id") != source.get("app_id")
        or type(installation.get("installation_id")) is not int
        or not isinstance(target, dict)
        or target.get("repository") != manifest.get("repository")
        or type(target.get("repository_id")) is not int
        or not isinstance(attestation, dict)
        or (attestation.get("digest") or {}).get("algorithm") != "sha256"
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):
        raise ValueError("Gateway child qualification does not match the exact pinned source and target")
    permissions = installation.get("permissions")
    if not isinstance(permissions, dict) or permissions.get("contents") not in ("read", "write", "admin"):
        raise ValueError("Gateway child qualification does not prove Contents read access")
    current_gateway = manifest.get("gateway")
    if not isinstance(current_gateway, dict):
        raise ValueError("destination manifest has no Gateway component metadata")
    # BOOTSTRAP_CHILD is intentionally contents:read-only. Keep its evidence
    # separate from the persistent Task-v1 instance qualification.
    expected_paths = {
        ".github/agent-gateway.json",
        ".github/agent-gateway-skill.json",
        ".github/agent-capabilities.md",
    }
    files = validation.get("files")
    if not isinstance(files, list) or len(files) != len(expected_paths):
        raise ValueError("Gateway child validation must contain exactly three managed files")
    file_hashes: dict[str, str] = {}
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Gateway child file validation entry is invalid")
        path = item.get("path")
        file_digest = item.get("after_sha256")
        owner = item.get("owner")
        if (
            not isinstance(path, str)
            or path not in expected_paths
            or path in file_hashes
            or owner not in ("externally-managed", "owner-managed", "repository-owned")
            or not isinstance(file_digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", file_digest)
        ):
            raise ValueError("Gateway child file hashes or ownership are invalid")
        file_hashes[path] = file_digest
    if set(file_hashes) != expected_paths:
        raise ValueError("Gateway child file validation is incomplete")

    managed_paths = manifest.get("desired_state", {}).get("managed_paths")
    if not isinstance(managed_paths, dict):
        raise ValueError("destination manifest has no managed-path ownership map")
    validation_owners = {item["path"]: item["owner"] for item in files}
    for path in expected_paths:
        entry = managed_paths.get(path)
        if not isinstance(entry, dict) or entry.get("owner") != validation_owners.get(path):
            raise ValueError(f"Gateway child path ownership changed during validation: {path}")

    updated = copy.deepcopy(manifest)
    updated_managed_paths = updated["desired_state"]["managed_paths"]
    for path, file_digest in file_hashes.items():
        if validation_owners[path] == "externally-managed":
            updated_managed_paths[path]["sha256"] = file_digest
    gateway = updated["gateway"]
    previous_gateway_ref = gateway.get("commit")
    previous_gateway_version = gateway.get("skill_version")
    previous_child_bundle = gateway.get("child_bundle")
    previous_child_files = previous_child_bundle.get("files") if isinstance(previous_child_bundle, dict) else {}
    if not isinstance(previous_child_files, dict):
        previous_child_files = {}
    child_bundle_files = copy.deepcopy(previous_child_files)
    for path, file_digest in file_hashes.items():
        if validation_owners[path] == "externally-managed":
            child_bundle_files[path] = file_digest
        elif not isinstance(child_bundle_files.get(path), str) or not re.fullmatch(r"[0-9a-f]{64}", child_bundle_files[path]):
            raise ValueError(f"preserved Gateway child bundle digest is missing or invalid: {path}")
    previous_child_attestation = (
        previous_child_bundle.get("qualification_attestation_sha256")
        if isinstance(previous_child_bundle, dict) else None
    )
    gateway.update({
        "repository": source["repository"],
        "commit": source["commit"],
        "repository_id": source["repository_id"],
        "app_id": source["app_id"],
        "visibility": source.get("visibility"),
        "skill_version": source["version"],
        "child_bundle": {
            "status": "INSTALLED_QUALIFIED",
            "source_commit": source["commit"],
            "skill_version": source["version"],
            "files": child_bundle_files,
        },
    })

    verification = updated.get("verification")
    evidence = verification.get("evidence") if isinstance(verification, dict) else None
    if not isinstance(evidence, dict):
        raise ValueError("destination manifest has no verification evidence map")
    previous_qualification = evidence.get("gateway_instance_qualification")
    previous_permissions = (
        previous_qualification.get("permissions")
        if isinstance(previous_qualification, dict) else None
    )
    may_replace_persistent = (
        _permissions_cover(permissions, TASK_V1_PERSISTENT_GATEWAY_PERMISSIONS)
        and (
            not isinstance(previous_qualification, dict)
            or _permissions_cover(permissions, previous_permissions)
        )
    )
    if may_replace_persistent:
        current_qualification = {
            "status": qualification.get("status"),
            "gateway_ref": source["commit"],
            "gateway_skill_version": source["version"],
            "target_repository_id": target["repository_id"],
            "installation_id": installation["installation_id"],
            "app_id": installation["app_id"],
            "permissions": copy.deepcopy(permissions),
            "previous_gateway_ref": previous_gateway_ref,
            "previous_gateway_skill_version": previous_gateway_version,
            "attestation_sha256": digest,
        }
        if isinstance(previous_qualification, dict):
            current_qualification["previous_qualification"] = copy.deepcopy(previous_qualification)
        evidence["gateway_instance_qualification"] = current_qualification
        updated["gateway"]["child_bundle"]["qualification_attestation_sha256"] = digest
    else:
        if isinstance(previous_qualification, dict):
            evidence["gateway_instance_qualification"] = copy.deepcopy(previous_qualification)
        evidence["gateway_child_read_only_qualification"] = {
            "status": qualification.get("status"),
            "gateway_ref": source["commit"],
            "gateway_skill_version": source["version"],
            "target_repository_id": target["repository_id"],
            "installation_id": installation["installation_id"],
            "app_id": installation["app_id"],
            "permissions": copy.deepcopy(permissions),
            "attestation_sha256": digest,
        }
        if isinstance(previous_child_attestation, str) and re.fullmatch(r"[0-9a-f]{64}", previous_child_attestation):
            updated["gateway"]["child_bundle"]["qualification_attestation_sha256"] = previous_child_attestation
    return updated

def decode_blob(repository: str, entry: dict, cache: dict[str, bytes]) -> bytes:
    return _repository_access.decode_blob(repository, entry, cache, graphql_fn=graphql)




def tree_map(repository: str, commit_sha: str, paths: set[str] | None = None) -> tuple[str, dict[str, dict]]:
    return _repository_access.tree_map(repository, commit_sha, paths, graphql_fn=graphql)




def git_blob_sha(content: bytes) -> str:
    """Return the deterministic Git SHA-1 for an inline blob without writing it."""
    return hashlib.sha1(b"blob " + str(len(content)).encode("ascii") + b"\0" + content).hexdigest()


def _ruleset_applies_to_branch(ruleset: dict, branch: str, default_branch: str) -> bool:
    """Evaluate the bounded GitHub branch-ref patterns used by repository rulesets."""
    if ruleset.get("target") != "branch" or ruleset.get("enforcement") != "active":
        return False
    conditions = ruleset.get("conditions")
    if not isinstance(conditions, dict):
        return True
    ref_condition = conditions.get("ref_name", conditions.get("refName"))
    if not isinstance(ref_condition, dict):
        return True
    include = ref_condition.get("include", [])
    exclude = ref_condition.get("exclude", [])
    if not isinstance(include, list) or not isinstance(exclude, list):
        raise ValueError("TARGET_RULESET_SCOPE_UNAVAILABLE")

    def matches(pattern: object) -> bool:
        if not isinstance(pattern, str) or not pattern:
            raise ValueError("TARGET_RULESET_SCOPE_INVALID")
        if pattern == "~DEFAULT_BRANCH":
            return branch == default_branch
        if pattern == "~ALL":
            return True
        if pattern.startswith("refs/heads/"):
            pattern = pattern[len("refs/heads/"):]
        return fnmatch.fnmatchcase(branch, pattern)

    return (not include or any(matches(pattern) for pattern in include)) and not any(
        matches(pattern) for pattern in exclude
    )


def target_merge_policy(repository: str, default_branch: str) -> dict:
    """Read repository merge methods and every active ruleset that applies to the PR base."""
    snapshot = repository_snapshot(repository)
    if not isinstance(snapshot, dict):
        raise ValueError("TARGET_MERGE_POLICY_UNAVAILABLE")
    method_fields = (
        ("merge", "mergeCommitAllowed"),
        ("squash", "squashMergeAllowed"),
        ("rebase", "rebaseMergeAllowed"),
    )
    allowed = []
    for method, field in method_fields:
        value = snapshot.get(field)
        if type(value) is not bool:
            raise ValueError(f"TARGET_MERGE_METHODS_UNAVAILABLE:{field}")
        if value:
            allowed.append(method)

    summaries = api_get_repository_rulesets(repository)
    if not isinstance(summaries, list):
        raise ValueError("TARGET_RULESET_INVENTORY_UNAVAILABLE")
    applicable_ids = []
    required_linear_history = False
    for summary in summaries:
        if not isinstance(summary, dict):
            raise ValueError("TARGET_RULESET_INVENTORY_INVALID")
        if summary.get("target") != "branch" or summary.get("enforcement") != "active":
            continue
        ruleset_id = summary.get("id")
        if type(ruleset_id) is not int or ruleset_id <= 0:
            raise ValueError("TARGET_RULESET_ID_INVALID")
        detail = api_get_repository_ruleset(repository, ruleset_id)
        if not _ruleset_applies_to_branch(detail, default_branch, default_branch):
            continue
        applicable_ids.append(ruleset_id)
        if detail.get("required_linear_history") is True:
            required_linear_history = True
        rules = detail.get("rules", [])
        if not isinstance(rules, list):
            raise ValueError(f"TARGET_RULESET_RULES_UNAVAILABLE:{ruleset_id}")
        overrides = detail.get("allowed_merge_methods")
        for rule in rules:
            if not isinstance(rule, dict):
                raise ValueError(f"TARGET_RULESET_RULE_INVALID:{ruleset_id}")
            rule_type = rule.get("type")
            if rule_type == "required_linear_history":
                required_linear_history = True
            if rule_type in {"allowed_merge_methods", "merge_methods", "pull_request"}:
                parameters = rule.get("parameters")
                if rule_type == "pull_request" and (
                    not isinstance(parameters, dict) or "allowed_merge_methods" not in parameters
                ):
                    continue
                if not isinstance(parameters, dict):
                    raise ValueError(f"TARGET_RULESET_MERGE_METHODS_INVALID:{ruleset_id}")
                overrides = parameters.get(
                    "allowed_merge_methods",
                    parameters.get("merge_methods", parameters.get("methods")),
                )
                if not isinstance(overrides, list) or not overrides or any(
                    method not in {"merge", "squash", "rebase"} for method in overrides
                ):
                    raise ValueError(f"TARGET_RULESET_MERGE_METHODS_INVALID:{ruleset_id}")
        if overrides is not None:
            if not isinstance(overrides, list) or any(
                method not in {"merge", "squash", "rebase"} for method in overrides
            ):
                raise ValueError(f"TARGET_RULESET_MERGE_METHODS_INVALID:{ruleset_id}")
            allowed = [method for method in allowed if method in overrides]

    if required_linear_history:
        allowed = [method for method in allowed if method != "merge"]
    return {
        "allowed_merge_methods": allowed,
        "required_linear_history": required_linear_history,
        "applicable_ruleset_ids": sorted(applicable_ids),
    }


def validate_existing_pr_context(
    repository: str,
    default_branch: str,
    destination_base_sha: str,
    requested: dict,
    *,
    expected_plan_digest: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """Bind the update to one open adoption PR, its tracking Issue, refs, and live merge policy."""
    required = {"pull_request_number", "tracking_issue_number", "head_branch", "head_sha"}
    if not isinstance(requested, dict) or set(requested) != required:
        raise ValueError("existing_pr must contain exactly pull_request_number, tracking_issue_number, head_branch, and head_sha")
    pr_number = requested.get("pull_request_number")
    issue_number = requested.get("tracking_issue_number")
    branch = requested.get("head_branch")
    head_sha = requested.get("head_sha")
    if type(pr_number) is not int or pr_number <= 0 or type(issue_number) is not int or issue_number <= 0:
        raise ValueError("existing adoption PR and tracking Issue numbers must be positive integers")
    if (
        not isinstance(branch, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", branch)
        or ".." in branch.split("/")
        or not SHA_RE.fullmatch(head_sha or "")
    ):
        raise ValueError("existing adoption PR branch and head SHA are invalid")

    pull = graphql_pull(repository, pr_number)
    issue = graphql_issue(repository, issue_number)
    if (
        pull.get("state") != "OPEN"
        or pull.get("headRefName") != branch
        or pull.get("baseRefName") != default_branch
        or (pull.get("headRepository") or {}).get("nameWithOwner") != repository
        or (pull.get("baseRepository") or {}).get("nameWithOwner") != repository
        or not re.search(rf"(?i)\bcloses\s+#{issue_number}\b", pull.get("body") or "")
    ):
        raise ValueError("EXISTING_PR_IDENTITY_MISMATCH")
    if issue.get("state") != "OPEN" or "Machine correlation marker:" not in (issue.get("body") or ""):
        raise ValueError("EXISTING_PR_TRACKING_ISSUE_MISMATCH")
    ref = graphql_ref(repository, f"refs/heads/{branch}")
    actual_ref_sha = ((ref or {}).get("target") or {}).get("oid")
    if actual_ref_sha != pull.get("headRefOid"):
        raise ValueError("EXISTING_PR_HEAD_REF_MISMATCH")

    comparison = api_get_compare(repository, destination_base_sha, head_sha)
    merge_base_sha = ((comparison.get("merge_base_commit") or {}).get("sha"))
    files = comparison.get("files")
    if not isinstance(merge_base_sha, str) or not SHA_RE.fullmatch(merge_base_sha):
        raise ValueError("EXISTING_PR_MERGE_BASE_UNAVAILABLE")
    if not isinstance(files, list) or len(files) >= 300:
        raise ValueError("EXISTING_PR_CHANGED_FILE_INVENTORY_INCOMPLETE")
    changed_paths: list[str] = []
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("EXISTING_PR_CHANGED_FILE_INVENTORY_INVALID")
        if item.get("status") in {"renamed", "copied"}:
            raise ValueError("EXISTING_PR_RENAME_REQUIRES_EXPLICIT_RECONCILIATION")
        path = item.get("filename")
        if not valid_relative_path(path):
            raise ValueError("EXISTING_PR_CHANGED_PATH_INVALID")
        changed_paths.append(path)
    if len(changed_paths) != len(set(changed_paths)):
        raise ValueError("EXISTING_PR_CHANGED_PATH_DUPLICATE")

    merge_policy = target_merge_policy(repository, default_branch)
    base_is_ancestor = merge_base_sha == destination_base_sha
    linear_pr_head_required = (
        merge_policy["required_linear_history"]
        or merge_policy["allowed_merge_methods"] == ["rebase"]
    )
    merge_policy_conflict = None
    if not merge_policy["allowed_merge_methods"]:
        merge_policy_conflict = {
            "code": "NO_ALLOWED_MERGE_METHOD",
            "message": "The target repository and active base rulesets allow no compatible PR merge method.",
        }
    elif linear_pr_head_required and not base_is_ancestor:
        merge_policy_conflict = {
            "code": "LINEAR_HEAD_REQUIRES_BASE_ANCESTOR",
            "message": (
                "The target permits only linear/rebase-compatible PR history, but the destination base "
                "is not an ancestor of the existing PR head; a two-parent update commit would be required."
            ),
        }

    if actual_ref_sha != head_sha:
        if not (
            isinstance(expected_plan_digest, str) and re.fullmatch(r"[0-9a-f]{64}", expected_plan_digest)
            and isinstance(idempotency_key, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", idempotency_key)
        ):
            raise ValueError("EXISTING_PR_HEAD_SHA_CHANGED")
        applied_commit = graphql_commit(repository, actual_ref_sha)
        applied_parents = [
            item.get("oid") for item in (applied_commit.get("parents") or {}).get("nodes", [])
        ]
        marker = (
            f"Bootstrap-Existing-PR-Update: {pr_number}:{issue_number}:"
            f"{head_sha}:{destination_base_sha}:{expected_plan_digest}:{idempotency_key}"
        )
        expected_parents = [head_sha] if base_is_ancestor else [head_sha, destination_base_sha]
        if (
            marker in (applied_commit.get("message") or "")
            and applied_parents == expected_parents
            and merge_policy_conflict is None
        ):
            return {
                "pull_request_number": pr_number,
                "tracking_issue_number": issue_number,
                "head_branch": branch,
                "head_sha": head_sha,
                "applied_head_sha": actual_ref_sha,
                "base_branch": default_branch,
                "destination_base_sha": destination_base_sha,
                "merge_base_sha": merge_base_sha,
                "base_is_ancestor": base_is_ancestor,
                "merge_policy": merge_policy,
                "already_applied": True,
                "pull_request_url": pull.get("url"),
            }
        if (
            marker in (applied_commit.get("message") or "")
            and base_is_ancestor
            and applied_parents == [head_sha, destination_base_sha]
        ):
            merge_policy_conflict = {
                "code": "EXISTING_PR_NONLINEAR_APPLY",
                "message": "The previous Apply created a redundant two-parent commit although the destination base was already an ancestor.",
            }
        elif marker not in (applied_commit.get("message") or ""):
            raise ValueError("EXISTING_PR_HEAD_SHA_CHANGED")
        elif merge_policy_conflict is None:
            raise ValueError("EXISTING_PR_HEAD_SHA_CHANGED")

    return {
        "pull_request_number": pr_number,
        "tracking_issue_number": issue_number,
        "head_branch": branch,
        "head_sha": head_sha,
        "base_branch": default_branch,
        "destination_base_sha": destination_base_sha,
        "merge_base_sha": merge_base_sha,
        "base_is_ancestor": base_is_ancestor,
        "merge_policy": merge_policy,
        "merge_policy_conflict": merge_policy_conflict,
        "changed_paths": sorted(changed_paths),
        "pull_request_url": pull.get("url"),
    }


def _extract_guidance_block(text: str, start_marker: str, end_marker: str) -> tuple[str, int, int] | None:
    if text.count(start_marker) != 1 or text.count(end_marker) != 1:
        return None
    start = text.find(start_marker)
    end_start = text.find(end_marker)
    if start < 0 or end_start < start:
        return None
    end = end_start + len(end_marker)
    if end < len(text) and text[end:end + 1] == "\n":
        end += 1
    return text[start:end], start, end


def merge_agents_guidance_after_full_file_move(
    merge_base_agents: bytes,
    pull_head_agents: bytes,
    current_agents: bytes,
    current_full_agents: bytes,
) -> bytes | None:
    """Carry only Bootstrap's marked guidance into a compact AGENTS.md after its full-file move."""
    try:
        base_text = merge_base_agents.decode("utf-8")
        pull_text = pull_head_agents.decode("utf-8")
        current_text = current_agents.decode("utf-8")
        full_text = current_full_agents.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if (
        full_text != base_text
        or "AGENTS.full.md" not in current_text
        or not pull_text.startswith(base_text)
    ):
        return None
    suffix = pull_text[len(base_text):]
    markers = (
        (
            "<!-- github-repository-bootstrap:skill-catalog:start -->",
            "<!-- github-repository-bootstrap:skill-catalog:end -->",
        ),
        (
            "<!-- github-agent-gateway:required-operation-routing:start -->",
            "<!-- github-agent-gateway:required-operation-routing:end -->",
        ),
    )
    blocks: list[str] = []
    remaining = suffix
    last_end = 0
    positions: list[tuple[int, int]] = []
    for start_marker, end_marker in markers:
        extracted = _extract_guidance_block(suffix, start_marker, end_marker)
        if extracted is None:
            return None
        block, start, end = extracted
        positions.append((start, end))
        blocks.append(block)
    if positions != sorted(positions) or any(
        suffix[positions[index][1]:positions[index + 1][0]].strip()
        for index in range(len(positions) - 1)
    ):
        return None
    if suffix[:positions[0][0]].strip() or suffix[positions[-1][1]:].strip():
        return None

    for block, (start_marker, end_marker) in zip(blocks, markers):
        existing = _extract_guidance_block(current_text, start_marker, end_marker)
        if existing is not None:
            if existing[0] != block:
                return None
            continue
        if start_marker in current_text or end_marker in current_text:
            return None
        current_text = current_text.rstrip() + "\n\n" + block + "\n"
    return current_text.encode("utf-8")


def build_existing_pr_tree(
    repository: str,
    context: dict,
    destination_base_sha: str,
    requested_paths: set[str],
    cache: dict[str, bytes],
) -> tuple[dict[str, dict], list[dict], list[dict], list[dict]]:
    """Build the virtual merged destination view and exact ref-update tree entries."""
    paths = set(requested_paths) | set(context.get("changed_paths", []))
    if "AGENTS.md" in context.get("changed_paths", []):
        paths.add("AGENTS.full.md")
    if any(not valid_relative_path(path) for path in paths):
        raise ValueError("existing adoption PR requested an unsafe path")
    _base_tree_sha, base_entries = tree_map(repository, context["merge_base_sha"], paths)
    _head_tree_sha, head_entries = tree_map(repository, context["head_sha"], paths)
    _current_tree_sha, current_entries = tree_map(repository, destination_base_sha, paths)

    def snapshot(entries: dict[str, dict], path: str):
        entry = entries.get(path)
        if entry is None:
            return None
        if entry.get("type") != "blob" or entry.get("mode") not in ("100644", "100755"):
            raise ValueError(f"EXISTING_PR_UNSUPPORTED_TREE_ENTRY:{path}")
        oid = entry.get("oid")
        if not isinstance(oid, str) or not SHA_RE.fullmatch(oid):
            raise ValueError(f"EXISTING_PR_INVALID_BLOB_OID:{path}")
        if oid not in cache:
            cache[oid] = graphql_blob_text(repository, oid)
        return {"content": cache[oid], "mode": entry["mode"]}

    base_snapshot = {path: snapshot(base_entries, path) for path in paths}
    head_snapshot = {path: snapshot(head_entries, path) for path in paths}
    current_snapshot = {path: snapshot(current_entries, path) for path in paths}
    special_agents_merge = None
    if "AGENTS.md" in context.get("changed_paths", []):
        base_agents = base_snapshot.get("AGENTS.md")
        pull_agents = head_snapshot.get("AGENTS.md")
        current_agents = current_snapshot.get("AGENTS.md")
        current_full_agents = current_snapshot.get("AGENTS.full.md")
        if all(isinstance(item, dict) for item in (base_agents, pull_agents, current_agents, current_full_agents)):
            special_agents_merge = merge_agents_guidance_after_full_file_move(
                base_agents["content"], pull_agents["content"],
                current_agents["content"], current_full_agents["content"],
            )
    merge_base_for_plan = dict(base_snapshot)
    pull_for_plan = dict(head_snapshot)
    current_for_plan = dict(current_snapshot)
    if special_agents_merge is not None:
        merge_base_for_plan.pop("AGENTS.md", None)
        pull_for_plan.pop("AGENTS.md", None)
        current_for_plan.pop("AGENTS.md", None)
    merged, conflicts = merge_existing_pr_trees(merge_base_for_plan, pull_for_plan, current_for_plan)
    if conflicts:
        return {}, [], [], conflicts
    if special_agents_merge is not None:
        merged["AGENTS.md"] = {
            "content": special_agents_merge,
            "mode": current_snapshot["AGENTS.md"]["mode"],
        }

    merged_entries: dict[str, dict] = {}
    tree_updates: list[dict] = []
    evidence: list[dict] = []
    for path in sorted(paths):
        value = merged.get(path)
        current_value = current_snapshot.get(path)
        head_value = head_snapshot.get(path)
        current_entry = current_entries.get(path)
        head_entry = head_entries.get(path)
        if value is not None:
            content = value["content"]
            mode = value["mode"]
            if value == current_value and current_entry is not None:
                entry = dict(current_entry)
            elif value == head_value and head_entry is not None:
                entry = dict(head_entry)
            else:
                oid = git_blob_sha(content)
                cache[oid] = content
                entry = {"path": path, "mode": mode, "type": "blob", "oid": oid}
            merged_entries[path] = entry
        else:
            entry = None

        if value != current_value:
            if value is None:
                if current_entry is not None:
                    tree_updates.append({
                        "path": path,
                        "mode": current_entry.get("mode", "100644"),
                        "type": "blob",
                        "sha": None,
                    })
                evidence.append({"path": path, "action": "delete", "mode": None, "sha256": None})
            else:
                content = value["content"]
                mode = value["mode"]
                merged_entry = merged_entries[path]
                tree_updates.append({
                    "path": path,
                    "mode": mode,
                    "type": "blob",
                    "sha": merged_entry["oid"],
                    "content": content,
                })
                evidence.append({
                    "path": path,
                    "action": (
                        "merge_policy_move" if path == "AGENTS.md" and special_agents_merge is not None
                        else "merge" if value != head_value else "apply_pr"
                    ),
                    "mode": mode,
                    "sha256": sha256(content, path),
                })
        elif path in context.get("changed_paths", []):
            evidence.append({
                "path": path,
                "action": "already_in_base",
                "mode": value.get("mode") if value else None,
                "sha256": sha256(value["content"], path) if value else None,
            })
    return merged_entries, tree_updates, evidence, []


def load_json_blob(repository: str, entries: dict[str, dict], path: str, cache: dict[str, bytes]) -> dict:
    return _repository_access.load_json_blob(repository, entries, path, cache, graphql_fn=graphql)


def load_destination_compatibility_contract(
    repository: str,
    entries: dict[str, dict],
    cache: dict[str, bytes],
    source_matrix: dict,
    source_matrix_schema: dict,
) -> tuple[dict, dict]:
    """Validate an existing destination matrix when present; tolerate the legacy absent pair.

    The destination compatibility matrix is not a Bootstrap-managed path. Older
    schema-v2 consumers may therefore have neither file. In that case the
    already-validated pinned source matrix is used only as a schema-valid
    validation scaffold while destination manifest compatibility checks remain
    disabled. A half-present pair is ambiguous and must fail closed.
    """
    matrix_present = "component-compatibility.json" in entries
    schema_present = "component-compatibility.schema.json" in entries
    if matrix_present != schema_present:
        raise ValueError(
            "destination component compatibility contract is partial; "
            "component-compatibility.json and component-compatibility.schema.json "
            "must both exist or both be absent"
        )
    if not matrix_present:
        return source_matrix, source_matrix_schema
    return (
        load_json_blob(repository, entries, "component-compatibility.json", cache),
        load_json_blob(repository, entries, "component-compatibility.schema.json", cache),
    )




def resolve_commit(repository: str, commit_sha: str) -> dict:
    return _repository_access.resolve_commit(repository, commit_sha, graphql_fn=graphql)







def open_update_issue(
    repository: str,
    source_commit: str,
    files: list[str],
    *,
    self_adoption_candidate_sha: str | None = None,
    release_tag: str | None = None,
) -> int:
    if self_adoption_candidate_sha:
        marker = f"bootstrap-self-adoption-source:{source_commit}:candidate:{self_adoption_candidate_sha}"
        title = "chore(bootstrap): record self adoption"
        purpose = (
            "This is a manifest-only self-adoption record. No managed file content or mode is changed; "
            "the exact published prior release and candidate are recorded for conformance."
        )
    else:
        marker = f"template-update-source:{source_commit}"
        title = "chore(bootstrap): update shared template"
        purpose = "The update is delivered only through a pull request; no default-branch write is performed."
    existing = graphql_open_issues(repository, marker)
    if existing:
        return int(existing[0]["number"])
    body = (
        "This issue tracks a reviewed Bootstrap maintenance transaction.\n\n"
        f"- Source repository: {SOURCE_REPOSITORY}\n"
        f"- Immutable source commit: `{source_commit}`\n"
        + (f"- Published release tag: `{release_tag}`\n- Candidate commit: `{self_adoption_candidate_sha}`\n" if self_adoption_candidate_sha else "")
        + f"- Proposed paths: {len(files)}\n"
        + f"- Paths: " + ", ".join(f"`{path}`" for path in files) + "\n\n"
        + f"Machine correlation marker: `{marker}`\n"
        + purpose
    )
    snapshot = repository_snapshot(repository)
    result = graphql(
        "mutation($input:CreateIssueInput!){createIssue(input:$input){issue{number url}}}",
        {"input": {"repositoryId": snapshot["id"], "title": title, "body": body}},
    )
    issue = (result.get("createIssue") or {}).get("issue") or {}
    number = issue.get("number")
    if type(number) is not int:
        raise ValueError("GitHub GraphQL did not return the created tracking Issue number")
    return number


def resolve_update_pull_request(
    repository: str,
    *,
    existing_pr_state: dict | None,
    branch_name: str,
    target_default: str,
    new_commit_sha: str,
    title: str,
    body: str,
) -> dict:
    """Read back the existing PR after an in-place update, or create a new PR."""
    if existing_pr_state is not None:
        pull_number = existing_pr_state.get("pull_request_number")
        if type(pull_number) is not int or pull_number <= 0:
            raise ValueError("existing PR update has no verified pull request number")
        # GitHub can briefly return the pre-update PR snapshot after the ref
        # mutation has succeeded. Poll only this exact PR for a bounded window;
        # persistent or structural mismatches remain fail-closed.
        verified = None
        for attempt in range(5):
            candidate = graphql_pull(repository, pull_number)
            if (
                candidate.get("state") == "OPEN"
                and candidate.get("headRefName") == branch_name
                and candidate.get("baseRefName") == target_default
                and candidate.get("headRefOid") == new_commit_sha
            ):
                verified = candidate
                break
            if attempt < 4:
                time.sleep(0.25)
        if verified is None:
            raise ValueError("existing PR read-back did not match the updated branch, head, and base after bounded polling")
        return verified

    created = create_pull_request_rest(
        repository,
        title=title,
        body=body,
        head=branch_name,
        base=target_default,
    )
    pull_number = created.get("number")
    if type(pull_number) is not int or pull_number <= 0:
        raise ValueError("GitHub did not return the created pull request number")
    verified = graphql_pull(repository, pull_number)
    if (
        verified.get("state") != "OPEN"
        or verified.get("headRefName") != branch_name
        or verified.get("baseRefName") != target_default
        or verified.get("headRefOid") != new_commit_sha
    ):
        raise ValueError("new pull request read-back did not match the updated branch, head, and base")
    return verified


def existing_pr_update_commit_message(
    pull_request_number: int,
    tracking_issue_number: int,
    source_commit: str,
    head_sha: str,
    destination_base_sha: str,
    plan_id: str,
    idempotency_key: str,
) -> str:
    subject = (
        f"chore(template): update existing pull request "
        f"{pull_request_number} from {source_commit[:12]}"
    )
    marker = (
        f"Bootstrap-Existing-PR-Update: {pull_request_number}:{tracking_issue_number}:"
        f"{head_sha}:{destination_base_sha}:{plan_id}:{idempotency_key}"
    )
    return f"{subject}\n\n{marker}"


def destination_paths_to_read(
    target_manifest: dict,
    source_manifest: dict,
    gateway_paths: set[str] | None = None,
    gateway_context_paths: set[str] | None = None,
) -> set[str]:
    """Return the bounded read set, including destination-owned Task workflow bytes needed for manifest reconciliation."""
    target_managed = target_manifest["desired_state"]["managed_paths"]
    source_managed = source_manifest["desired_state"]["managed_paths"]
    paths = {
        path for path, item in target_managed.items()
        if item.get("owner") == "bootstrap-managed"
    }
    paths.update(
        path for path, item in source_managed.items()
        if item.get("owner") == "bootstrap-managed"
        and (
            path not in target_managed
            or target_managed[path].get("owner") == "bootstrap-managed"
        )
    )
    paths.update(set(gateway_paths or ()) | set(gateway_context_paths or ()) | {"AGENTS.md"})
    task_workflow = target_managed.get(".github/workflows/agent-task.yml")
    if isinstance(task_workflow, dict) and task_workflow.get("owner") in ("owner-managed", "repository-owned"):
        # Read only to calculate the manifest's normalized workflow contract digest.
        # The ownership decision still excludes this path from the Bootstrap write set.
        paths.add(".github/workflows/agent-task.yml")
    return paths


def load_gateway_contract_for_preview(source_root: Path, source_commit: str):
    """Load all three pinned Gateway contract results for read-only Preview."""
    from adoption import load_gateway_source_contract

    gateway_source, capability_bases, routing_document_bases = load_gateway_source_contract(
        source_root, source_commit
    )
    return gateway_source, capability_bases, routing_document_bases


def reconciliation_base_paths(target_manifest: dict) -> set[str]:
    """Return safe destination-snapshot paths required by declared reconciliations."""
    managed_paths = target_manifest.get("desired_state", {}).get("managed_paths", {})
    if not isinstance(managed_paths, dict):
        raise ValueError("destination manifest managed_paths is invalid")
    paths: set[str] = set()
    for entry in managed_paths.values():
        if not isinstance(entry, dict):
            continue
        rule = entry.get("reconciliation")
        if not isinstance(rule, dict):
            continue
        base_path = rule.get("base_source_path")
        if valid_relative_path(base_path):
            paths.add(base_path)
    return paths


def load_reconciliation_bases(
    repository: str,
    target_manifest: dict,
    destination_tree: dict,
    target_cache: dict,
) -> dict[str, bytes]:
    """Load three-way merge bases from the exact destination snapshot."""
    bases: dict[str, bytes] = {}
    managed_paths = target_manifest.get("desired_state", {}).get("managed_paths", {})
    if not isinstance(managed_paths, dict):
        raise ValueError("destination manifest managed_paths is invalid")
    for managed_path, entry in managed_paths.items():
        if not isinstance(entry, dict):
            continue
        rule = entry.get("reconciliation")
        if not isinstance(rule, dict):
            continue
        base_path = rule.get("base_source_path")
        if not valid_relative_path(base_path):
            continue
        base_entry = destination_tree.get(base_path)
        if base_entry is None or base_entry.get("mode") not in ("100644", "100755"):
            continue
        bases[managed_path] = decode_blob(repository, base_entry, target_cache)
    return bases


def load_applied_source_bases(
    source_root: Path,
    target_manifest: dict,
    current_source_commit: str,
) -> dict[str, bytes]:
    """Load prior Bootstrap bytes only when immutable ancestry and manifest digests agree."""
    applied = target_manifest.get("applied_state")
    if not isinstance(applied, dict) or applied.get("status") != "APPLIED":
        return {}
    applied_repository = applied.get("source_repository")
    if not isinstance(applied_repository, str) or applied_repository.casefold() != SOURCE_REPOSITORY.casefold():
        return {}
    prior_commit = applied.get("source_commit")
    if not isinstance(prior_commit, str) or not SHA_RE.fullmatch(prior_commit):
        return {}
    if not SHA_RE.fullmatch(current_source_commit or ""):
        return {}
    ancestry = run_source_git(
        source_root, "merge-base", "--is-ancestor", prior_commit, current_source_commit, check=False
    )
    if ancestry.returncode != 0:
        return {}

    managed_paths = target_manifest.get("desired_state", {}).get("managed_paths", {})
    if not isinstance(managed_paths, dict):
        return {}
    bases: dict[str, bytes] = {}
    for managed_path, entry in sorted(managed_paths.items()):
        if not isinstance(entry, dict) or entry.get("owner") != "bootstrap-managed":
            continue
        source_path = entry.get("source_path", managed_path)
        if not valid_relative_path(source_path):
            continue
        expected_digest = entry.get("source_sha256") or entry.get("sha256")
        if not isinstance(expected_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
            continue
        result = run_source_git(
            source_root, "show", f"{prior_commit}:{source_path}", check=False
        )
        if result.returncode != 0 or not isinstance(result.stdout, bytes):
            continue
        if sha256(result.stdout, managed_path) != expected_digest:
            continue
        bases[managed_path] = result.stdout
    return bases


def create_update_pr(
    repository: str,
    source_repository: str,
    source_commit: str,
    source_root: Path | None = None,
    *,
    self_adoption_candidate_sha: str | None = None,
    self_adoption_preview: bool = False,
    expected_plan_digest: str | None = None,
    expected_destination_base_sha: str | None = None,
    preview_only: bool = False,
    gateway_child_result: dict | None = None,
    commit_identity: dict[str, str] | None = None,
    existing_pr_context: dict | None = None,
    idempotency_key: str | None = None,
) -> dict:
    if not valid_repository(repository) or not valid_repository(source_repository):
        raise ValueError("repositories must use owner/name form")
    self_adoption = repository.lower() == source_repository.lower()
    if self_adoption_preview and not self_adoption:
        raise ValueError("self-adoption Preview is valid only when source and destination are the same repository")
    if self_adoption and not self_adoption_candidate_sha:
        raise ValueError("self-update is disabled; use a verified prior-release self-adoption candidate")
    if not self_adoption and self_adoption_candidate_sha:
        raise ValueError("self-adoption candidate is valid only when source and destination are the same repository")
    if existing_pr_context is not None and self_adoption:
        raise ValueError("existing-PR update mode cannot be combined with self-adoption")
    if existing_pr_context is not None and not preview_only and (
        not isinstance(idempotency_key, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,127}", idempotency_key)
        or not isinstance(expected_plan_digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", expected_plan_digest)
    ):
        raise ValueError("existing-PR Apply requires the exact Preview digest and idempotency key")

    if source_root is None:
        source_root = ROOT
    source_snapshot = repository_snapshot(source_repository)
    source_default_branch = (source_snapshot.get("defaultBranchRef") or {}).get("name")
    if not isinstance(source_default_branch, str) or not source_default_branch:
        raise SourceCheckoutError("SOURCE_DEFAULT_BRANCH_REF_MISSING", "Bootstrap repository has no readable default branch")
    release = None
    if self_adoption:
        source_root = verify_self_adoption_checkout(
            Path(source_root), source_repository, source_commit, self_adoption_candidate_sha
        )
        def is_ancestor(prior_sha: str, candidate_sha: str) -> bool:
            result = run_source_git(source_root, "merge-base", "--is-ancestor", prior_sha, candidate_sha, check=False)
            if result.returncode not in (0, 1):
                raise SourceCheckoutError("SOURCE_CHECKOUT_INVALID", "self-adoption ancestry check failed")
            return result.returncode == 0
        candidate_created_at = run_source_git(
            source_root, "show", "-s", "--format=%cI", self_adoption_candidate_sha
        ).stdout.decode().strip()
        try:
            release = resolve_prior_release_source(
                source_repository,
                self_adoption_candidate_sha,
                candidate_created_at=candidate_created_at,
                is_ancestor=is_ancestor,
            )
        except ValueError as exc:
            return {
                "status": "BLOCKED_SELF_ADOPTION_SOURCE_SELECTION",
                "repository": repository,
                "candidate_commit": self_adoption_candidate_sha,
                "reason": str(exc),
                "no_writes": True,
            }
        if release.get("source_commit") != source_commit:
            return {
                "status": "BLOCKED_SELF_ADOPTION_SOURCE_NOT_LATEST_PRIOR_RELEASE",
                "repository": repository,
                "requested_source_commit": source_commit,
                "selected_source_commit": release.get("source_commit"),
                "candidate_commit": self_adoption_candidate_sha,
                "no_writes": True,
            }
    else:
        source_root = verify_source_checkout(Path(source_root), source_repository, source_commit, source_default_branch)
    source_meta = {"html_url": f"https://github.com/{source_repository}"}
    source_tree_sha, source_tree = local_source_tree_map(source_root, source_commit)
    source_cache: dict[str, bytes] = {}
    source_json = lambda path: load_local_source_json(source_root, source_tree, path, source_cache)
    source_bytes = lambda entry, _path: decode_local_source_blob(source_root, entry, source_cache)

    target_meta = repository_snapshot(repository)
    if target_meta.get("isArchived") or target_meta.get("isDisabled"):
        raise ValueError("destination repository is archived or disabled")
    target_default = (target_meta.get("defaultBranchRef") or {}).get("name")
    if not isinstance(target_default, str) or not target_default:
        raise ValueError("destination repository has no default branch")
    target_base_sha = ((target_meta.get("defaultBranchRef") or {}).get("target") or {}).get("oid")
    if not isinstance(target_base_sha, str) or not SHA_RE.fullmatch(target_base_sha):
        raise ValueError("destination default branch did not resolve to an immutable SHA")
    if self_adoption:
        try:
            validate_self_adoption_base(source_commit, target_base_sha, self_adoption_candidate_sha)
            verify_self_adoption_candidate_in_destination(
                Path(source_root), self_adoption_candidate_sha, target_base_sha
            )
        except ValueError as exc:
            return {
                "status": "BLOCKED_SELF_ADOPTION_BASE",
                "repository": repository,
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "candidate_commit": self_adoption_candidate_sha,
                "reason": str(exc),
                "no_writes": True,
            }

    target_cache: dict[str, bytes] = {}
    existing_pr_state = None
    existing_pr_tree_updates: list[dict] = []
    existing_pr_merge_evidence: list[dict] = []
    if existing_pr_context is not None:
        existing_pr_state = validate_existing_pr_context(
            repository, target_default, target_base_sha, existing_pr_context,
            expected_plan_digest=expected_plan_digest,
            idempotency_key=idempotency_key,
        )
        if existing_pr_state.get("merge_policy_conflict"):
            return {
                "status": "BLOCKED_TARGET_MERGE_POLICY",
                "repository": repository,
                "pull_request_number": existing_pr_state["pull_request_number"],
                "tracking_issue_number": existing_pr_state["tracking_issue_number"],
                "destination_base_sha": target_base_sha,
                "merge_base_sha": existing_pr_state.get("merge_base_sha"),
                "merge_policy": existing_pr_state.get("merge_policy"),
                "conflicts": [existing_pr_state["merge_policy_conflict"]],
                "no_writes": True,
                "writes_performed": False,
            }
        if existing_pr_state.get("already_applied"):
            return {
                "status": "EXISTING_PR_ALREADY_UPDATED",
                "repository": repository,
                "issue_number": existing_pr_state["tracking_issue_number"],
                "pull_request_number": existing_pr_state["pull_request_number"],
                "pull_request_url": existing_pr_state.get("pull_request_url"),
                "head_sha": existing_pr_state["applied_head_sha"],
                "verified_paths": [],
                "no_writes": True,
                "writes_performed": False,
                "idempotent_replay": True,
            }
        target_tree, existing_pr_tree_updates, existing_pr_merge_evidence, merge_conflicts = build_existing_pr_tree(
            repository, existing_pr_state, target_base_sha, {"bootstrap-manifest.json", *DESTINATION_BRANCH_POLICY_PATHS}, target_cache
        )
        if merge_conflicts:
            return {
                "status": "BLOCKED_EXISTING_PR_MERGE_CONFLICT",
                "repository": repository,
                "pull_request_number": existing_pr_state["pull_request_number"],
                "tracking_issue_number": existing_pr_state["tracking_issue_number"],
                "destination_base_sha": target_base_sha,
                "merge_base_sha": existing_pr_state["merge_base_sha"],
                "conflicts": merge_conflicts,
                "no_writes": True,
                "writes_performed": False,
            }
    else:
        target_contract_paths = {
            "bootstrap-manifest.json",
            "bootstrap-manifest.schema.json",
            "component-compatibility.json",
            "component-compatibility.schema.json",
            *DESTINATION_BRANCH_POLICY_PATHS,
        }
        _target_tree_sha, target_tree = tree_map(repository, target_base_sha, target_contract_paths)
    destination_branch_policy = None
    source_manifest = source_json("bootstrap-manifest.json")
    source_version = read_source_version(source_root, source_tree, source_cache)
    validate_source_version_consistency(source_version, source_manifest)
    source_schema = source_json("bootstrap-manifest.schema.json")
    source_matrix = source_json("component-compatibility.json")
    matrix_schema = source_json("component-compatibility.schema.json")
    validate_contract(source_manifest, source_schema, source_matrix, matrix_schema, source_repository)

    target_manifest = load_json_blob(repository, target_tree, "bootstrap-manifest.json", target_cache)
    target_schema = load_json_blob(repository, target_tree, "bootstrap-manifest.schema.json", target_cache)
    target_matrix, target_matrix_schema = load_destination_compatibility_contract(
        repository, target_tree, target_cache, source_matrix, matrix_schema
    )
    validate_destination_manifest_for_update(
        target_manifest, target_schema, source_schema, target_matrix, target_matrix_schema, repository,
    )
    destination_branch_policy = (
        None
        if self_adoption
        else load_destination_branch_policy(
            repository,
            target_tree,
            target_cache,
            source_entries=source_tree,
            target_manifest=target_manifest,
            source_repository=source_repository,
        )
    )
    validate_destination_branch_policy_attestation_ownership(
        destination_branch_policy, source_manifest, target_manifest
    )

    gateway_component_is_pinned = gateway_component_pinned(source_manifest)
    gateway_child_required = gateway_child_plan_enabled(source_manifest, target_manifest, gateway_child_result)
    gateway_source = None
    gateway_capability_bases: dict[str, bytes] = {}
    gateway_routing_document_bases: dict[str, bytes] = {}
    gateway_paths: set[str] = set()
    gateway_context_paths: set[str] = set()
    if gateway_child_required:
        from adoption import GATEWAY_CHILD_CONTEXT_PATHS, GATEWAY_CHILD_PATHS
        from adoption_contract import (
            build_gateway_child_plan,
            canonical_plan_document,
            combine_composite_plan,
            plan_digest,
            select_gateway_capability_base,
        )
        gateway_paths = set(GATEWAY_CHILD_PATHS)
        gateway_context_paths = set(GATEWAY_CHILD_CONTEXT_PATHS)
        gateway_source, gateway_capability_bases, gateway_routing_document_bases = load_gateway_contract_for_preview(source_root, source_commit)
        if not isinstance(gateway_child_result, dict):
            return {
                "status": "BLOCKED",
                "error_codes": ["GATEWAY_CHILD_RESULT_REQUIRED"],
                "repository": repository,
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "gateway_child_validation": {"status": "MISSING", "mode": "BOOTSTRAP_CHILD", "required": True},
                "no_writes": True,
                "writes_performed": False,
            }
    elif gateway_child_result is not None and not gateway_component_is_pinned:
        raise ValueError("GATEWAY_CHILD_NOT_CONFIGURED: child result supplied without a pinned Gateway component")

    source_files: dict[str, bytes] = {}
    source_modes: dict[str, str] = {}
    for path, entry in source_manifest["desired_state"]["managed_paths"].items():
        if entry.get("owner") != "bootstrap-managed":
            continue
        source_path = entry.get("source_path", path)
        if not valid_relative_path(source_path):
            raise ValueError(f"source manifest contains unsafe path: {path}")
        tree_entry = source_tree.get(source_path)
        if tree_entry is None:
            continue
        source_files[source_path] = source_bytes(tree_entry, source_path)
        source_modes[source_path] = tree_entry.get("mode", "")

    gateway_compatibility = {"contract_version": 1, "status": "NOT_REQUIRED", "checks": [], "errors": []}
    if gateway_child_required:
        gateway_compatibility = validate_gateway_workflow_contract(source_files)
        if gateway_compatibility.get("status") != "READY":
            return {
                "status": "BLOCKED",
                "error_codes": ["GATEWAY_WORKFLOW_COMPATIBILITY_FAILED"],
                "repository": repository,
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "gateway_compatibility": gateway_compatibility,
                "no_writes": True,
                "writes_performed": False,
            }

    destination_files: dict[str, bytes] = {}
    destination_modes: dict[str, str] = {}
    paths_to_read = destination_paths_to_read(
        target_manifest, source_manifest, gateway_paths, gateway_context_paths
    )
    paths_to_read.update(reconciliation_base_paths(target_manifest))
    if existing_pr_state is not None:
        target_tree, existing_pr_tree_updates, existing_pr_merge_evidence, merge_conflicts = build_existing_pr_tree(
            repository, existing_pr_state, target_base_sha,
            paths_to_read | {"bootstrap-manifest.json", *DESTINATION_BRANCH_POLICY_PATHS}, target_cache,
        )
        if merge_conflicts:
            return {
                "status": "BLOCKED_EXISTING_PR_MERGE_CONFLICT",
                "repository": repository,
                "pull_request_number": existing_pr_state["pull_request_number"],
                "tracking_issue_number": existing_pr_state["tracking_issue_number"],
                "destination_base_sha": target_base_sha,
                "merge_base_sha": existing_pr_state["merge_base_sha"],
                "conflicts": merge_conflicts,
                "no_writes": True,
                "writes_performed": False,
            }
    else:
        _target_tree_sha, target_tree = tree_map(repository, target_base_sha, paths_to_read | {"bootstrap-manifest.json"})
    for path in paths_to_read:
        entry = target_tree.get(path)
        if entry is not None and path not in gateway_paths and path != "AGENTS.md":
            destination_files[path] = decode_blob(repository, entry, target_cache)
            destination_modes[path] = entry.get("mode", "")

    reconciliation_bases = load_reconciliation_bases(
        repository, target_manifest, target_tree, target_cache
    )
    for managed_path, base_content in load_applied_source_bases(
        Path(source_root), target_manifest, source_commit
    ).items():
        reconciliation_bases.setdefault(managed_path, base_content)

    gateway_destination_files: dict[str, bytes] = {}
    gateway_destination_modes: dict[str, str] = {}
    for child_path in sorted(gateway_paths | gateway_context_paths):
        child_entry = target_tree.get(child_path)
        if child_entry is None:
            continue
        gateway_destination_modes[child_path] = child_entry.get("mode", "")
        try:
            gateway_destination_files[child_path] = decode_blob(repository, child_entry, target_cache)
        except ValueError:
            gateway_destination_files[child_path] = b""
            gateway_destination_modes[child_path] = "UNREADABLE"

    agents_entry = target_tree.get("AGENTS.md")
    if agents_entry is None or agents_entry.get("type") != "blob" or agents_entry.get("mode") not in ("100644", "100755"):
        return {
            "status": "BLOCKED",
            "error_codes": ["AGENTS_GUIDANCE_CONFLICT"],
            "repository": repository,
            "source_commit": source_commit,
            "destination_base_sha": target_base_sha,
            "conflicts": [{"path": "AGENTS.md", "reason": "AGENTS_NOT_REGULAR_FILE"}],
            "no_writes": True,
            "writes_performed": False,
        }
    agents_existing = decode_blob(repository, agents_entry, target_cache)
    agents_integration = {
        "status": "READY",
        "action": "noop",
        "path": "AGENTS.md",
        "before_sha256": sha256(agents_existing, "AGENTS.md"),
        "expected_sha256": sha256(agents_existing, "AGENTS.md"),
        "before_mode": agents_entry.get("mode"),
        "after_mode": agents_entry.get("mode"),
        "owner": "repository-owned",
        "migration_id": "existing-adopter-preserve-agents-v1",
        "reason": "existing adopter update preserves all repository-owned AGENTS.md content",
    }

    if self_adoption:
        plan = build_self_adoption_manifest_only_plan(
            target_manifest,
            source_repository=source_repository,
            source_commit=source_commit,
            destination_base_sha=target_base_sha,
        )
    else:
        plan = plan_update(
            target_manifest, source_manifest, destination_files, source_files,
            destination_modes, source_modes, source_repository=source_repository,
            source_commit=source_commit, target_base_sha=target_base_sha,
            reconciliation_bases=reconciliation_bases,
        )

    existing_update_manifest = None
    if not self_adoption and plan.get("status") in ("READY", "NOOP"):
        existing_update_manifest = merge_source_components(
            plan["updated_manifest"], source_manifest, source_commit=source_commit,
            destination_files=destination_files,
        )
        if existing_update_manifest != target_manifest and plan.get("status") == "NOOP":
            plan["status"] = "READY"
        try:
            validate_contract(
                existing_update_manifest, source_schema, source_matrix, matrix_schema, repository,
                check_component_compatibility=True,
            )
        except ValueError as exc:
            return {
                "status": "BLOCKED",
                "error_codes": ["UPDATED_MANIFEST_COMPATIBILITY_FAILED"],
                "repository": repository,
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "message": f"Updated destination component pins do not satisfy the source compatibility matrix: {exc}",
                "no_writes": True,
                "writes_performed": False,
            }
        plan["updated_manifest"] = existing_update_manifest

    if not self_adoption and gateway_child_required and plan.get("status") in ("READY", "NOOP"):
        bootstrap_operations = []
        operation_by_path = {item["path"]: item for item in plan.get("operations", [])}
        for item in plan.get("operations", []):
            content = item.get("content")
            if not isinstance(content, bytes):
                raise ValueError(f"Bootstrap update operation has no byte content: {item.get('path')}")
            bootstrap_operations.append({
                "path": item["path"],
                "source_path": item.get("source_path", item["path"]),
                "mode": item["mode"],
                "sha256": item["expected_sha256"],
                "action": item["action"],
                "content_base64": base64.b64encode(content).decode("ascii"),
                "owner": "bootstrap-managed",
            })

        source_verification = []
        destination_verification = []
        adopt_identical = []
        for managed_path, source_entry in sorted(source_manifest["desired_state"]["managed_paths"].items()):
            if source_entry.get("owner") != "bootstrap-managed":
                continue
            source_path = source_entry.get("source_path", managed_path)
            source_content = source_files.get(source_path)
            if source_content is None:
                continue
            source_digest = sha256(source_content, managed_path)
            source_mode = source_modes.get(source_path)
            source_verification.append({
                "path": managed_path, "source_path": source_path, "status": "VERIFIED",
                "code": None, "mode": source_mode, "owner": "bootstrap-managed",
                "expected_sha256": source_digest, "actual_sha256": source_digest,
            })
            destination_entry = target_manifest["desired_state"]["managed_paths"].get(managed_path)
            if isinstance(destination_entry, dict) and destination_entry.get("owner") in ("repository-owned", "owner-managed"):
                destination_verification.append({
                    "path": managed_path, "status": "PRESERVED", "code": "NOT_BOOTSTRAP_MANAGED",
                    "expected_sha256": source_digest, "actual_sha256": None, "mode": None,
                    "owner": destination_entry["owner"],
                })
                continue
            current = destination_files.get(managed_path)
            current_mode = destination_modes.get(managed_path)
            operation = operation_by_path.get(managed_path)
            if current is None:
                destination_verification.append({
                    "path": managed_path, "status": "ABSENT", "code": None,
                    "expected_sha256": source_digest, "actual_sha256": None,
                    "mode": None, "planned_mode": source_mode,
                })
            elif sha256(current, managed_path) == source_digest and current_mode in ("100644", "100755"):
                adopt_identical.append({
                    "path": managed_path, "source_path": source_path, "mode": source_mode,
                    "sha256": source_digest, "owner": "bootstrap-managed",
                })
                destination_verification.append({
                    "path": managed_path, "status": "VERIFIED_IDENTICAL", "code": None,
                    "expected_sha256": source_digest, "actual_sha256": source_digest, "mode": current_mode,
                })
            elif operation is not None:
                destination_verification.append({
                    "path": managed_path, "status": "THREE_WAY_MERGED", "code": None,
                    "expected_sha256": source_digest, "actual_sha256": sha256(current, managed_path),
                    "planned_sha256": operation["expected_sha256"], "mode": current_mode,
                    "planned_mode": source_mode,
                })
            else:
                policy_preservation = agent_policy_preservation_verification(
                    managed_path, source_digest, current, current_mode, operation,
                )
                if policy_preservation is not None:
                    destination_verification.append(policy_preservation)

        preserved_paths = sorted(
            {
                path for path, entry in target_manifest["desired_state"]["managed_paths"].items()
                if entry.get("owner") in ("repository-owned", "owner-managed")
            }
            | {
                item["path"] for item in destination_verification
                if item.get("status") == "PRESERVED_CUSTOMIZATION"
            }
            | set(plan.get("preserved_untracked_paths", []))
        )
        bootstrap_plan = {
            "status": "READY",
            "operations": bootstrap_operations,
            "source_verification": source_verification,
            "destination_verification": destination_verification,
            "adopt_identical": adopt_identical,
            "reconciliation_evidence": list(plan.get("reconciliation_evidence", [])),
            "gateway_child_validation": {"status": "NOT_REQUIRED"},
            "agents_integration": agents_integration,
            "ownership": {},
            "preserved_destination_paths": preserved_paths,
            "preserved_destination_owners": {
                **{
                    path: entry.get("owner")
                    for path, entry in target_manifest["desired_state"]["managed_paths"].items()
                    if isinstance(entry, dict) and entry.get("owner") in ("repository-owned", "owner-managed")
                },
                **{path: "repository-owned" for path in plan.get("preserved_untracked_paths", [])},
            },
            "conflicts": list(plan.get("conflicts", [])),
            "summary": {
                "create": sum(item["action"] == "create" for item in bootstrap_operations),
                "adopt_identical": len(adopt_identical),
                "preserved": len(preserved_paths),
                "conflicts": len(plan.get("conflicts", [])),
            },
        }
        capability_entry = target_manifest["desired_state"]["managed_paths"].get(".github/agent-capabilities.md")
        if isinstance(capability_entry, dict) and capability_entry.get("owner") in ("owner-managed", "repository-owned"):
            capability_base, capability_base_commit = None, gateway_source["commit"]
        else:
            capability_base, capability_base_commit = select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=gateway_destination_files,
                capability_bases=gateway_capability_bases,
                routing_document_bases=gateway_routing_document_bases,
                target_manifest=target_manifest,
            )
        gateway_plan = build_gateway_child_plan(
            child_result=gateway_child_result,
            target_repository=repository,
            default_branch=target_default,
            destination_base_sha=target_base_sha,
            gateway_source=gateway_source,
            destination_files=gateway_destination_files,
            destination_modes=gateway_destination_modes,
            destination_owners={
                path: entry.get("owner", "bootstrap-managed")
                for path, entry in target_manifest["desired_state"]["managed_paths"].items()
                if isinstance(entry, dict)
            },
            capability_base=capability_base,
            capability_base_commit=capability_base_commit,
        )
        plan = combine_composite_plan(
            bootstrap_plan, gateway_plan, destination_base_sha=target_base_sha
        )
        plan["destination_branch_policy"] = destination_branch_policy
        if plan.get("status") != "READY":
            return {
                **plan,
                "repository": repository,
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "default_branch": target_default,
                "no_writes": True,
                "writes_performed": False,
            }
        try:
            existing_update_manifest = update_gateway_child_manifest(
                existing_update_manifest, plan["gateway_child_validation"]
            )
        except ValueError as exc:
            return {
                "status": "BLOCKED",
                "error_codes": ["GATEWAY_CHILD_MANIFEST_RECONCILIATION_FAILED"],
                "repository": repository,
                "source_commit": source_commit,
                "destination_base_sha": target_base_sha,
                "message": str(exc),
                "no_writes": True,
                "writes_performed": False,
            }
        plan["updated_manifest"] = existing_update_manifest
        manifest_bytes = (
            json.dumps(existing_update_manifest, indent=2, ensure_ascii=False) + "\n"
        ).encode("utf-8")
        manifest_entry_for_digest = target_tree.get("bootstrap-manifest.json")
        if manifest_entry_for_digest is None:
            raise ValueError("destination manifest disappeared during composite Preview")
        target_manifest_bytes = decode_blob(repository, manifest_entry_for_digest, target_cache)
        manifest_changed = manifest_bytes != target_manifest_bytes
        plan["manifest_update"] = {
            "path": "bootstrap-manifest.json",
            "owner": "bootstrap-manifest",
            "sha256": sha256(manifest_bytes, "bootstrap-manifest.json"),
            "changed": manifest_changed,
            "components": existing_update_manifest["desired_state"]["components"],
        }
        plan["manifest_sha256"] = sha256(manifest_bytes, "bootstrap-manifest.json")
        plan["ownership"]["preserved_destination_owners"] = {
            path: entry["owner"]
            for path, entry in target_manifest["desired_state"]["managed_paths"].items()
            if isinstance(entry, dict) and entry.get("owner") in ("repository-owned", "owner-managed")
        }
        plan["plan_mode"] = "TEMPLATE_UPDATE"
        plan["repository"] = repository
        plan["source_commit"] = source_commit
        plan["destination_base_sha"] = target_base_sha
        plan["default_branch"] = target_default
        if existing_pr_state is not None:
            plan["existing_pr"] = {
                "pull_request_number": existing_pr_state["pull_request_number"],
                "tracking_issue_number": existing_pr_state["tracking_issue_number"],
                "head_branch": existing_pr_state["head_branch"],
                "head_sha": existing_pr_state["head_sha"],
                "base_branch": existing_pr_state["base_branch"],
                "destination_base_sha": existing_pr_state["destination_base_sha"],
                "merge_base_sha": existing_pr_state["merge_base_sha"],
                "base_is_ancestor": existing_pr_state["base_is_ancestor"],
                "merge_policy": existing_pr_state["merge_policy"],
                "pr_delta": existing_pr_merge_evidence,
            }
            plan["next_action"] = (
                "Review the read-only three-way plan and the target merge policy. Apply updates this exact existing PR branch in place; it uses a single-parent commit when the destination base is already an ancestor and a two-parent commit only when the active target rules permit it. No new Issue, branch, or PR is created."
            )
        else:
            plan["next_action"] = (
                "Review the read-only composite Template Update Preview. Apply requires its exact digest and destination base SHA and creates one PR only."
            )
        plan["gateway_compatibility"] = gateway_compatibility
        canonical = canonical_plan_document(
            target_repository=repository,
            default_branch=target_default,
            destination_base_sha=target_base_sha,
            source_repository=source_repository,
            source_commit=source_commit,
            gateway_source=gateway_source,
            profile="standard-agent",
            plan=plan,
            existing_pr=plan.get("existing_pr"),
        )
        plan["composite_plan_digest"] = plan_digest(canonical)
        from preview_audit import finalize_preview
        plan = finalize_preview(plan)
        if preview_only:
            return {
                **plan,
                "operations": [
                    {key: value for key, value in item.items() if key != "content_base64"}
                    for item in plan.get("operations", [])
                ],
                "changed_paths": sorted(set(
                    [item["path"] for item in plan.get("operations", [])]
                    + (["bootstrap-manifest.json"] if manifest_changed else [])
                    + (existing_pr_state["changed_paths"] if existing_pr_state is not None else [])
                )),
                "writes_performed": False,
                "no_writes": True,
            }
        if expected_destination_base_sha != target_base_sha:
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "expected_destination_base_sha": expected_destination_base_sha,
                "actual_destination_base_sha": target_base_sha,
                "no_writes": True,
                "writes_performed": False,
            }
        if not expected_plan_digest or plan.get("plan_id") != expected_plan_digest:
            return {
                "status": "STALE_PREVIEW",
                "repository": repository,
                "expected_plan_digest": expected_plan_digest,
                "actual_plan_digest": plan.get("plan_id"),
                "destination_base_sha": target_base_sha,
                "no_writes": True,
                "writes_performed": False,
            }
        plan["updated_manifest"] = existing_update_manifest

    if self_adoption and plan["status"] in ("READY", "NOOP"):
        updated_manifest = prepare_self_adoption_target_manifest(
            target_manifest,
            plan["updated_manifest"],
            source_repository=source_repository,
            release=release,
            destination_base_sha=target_base_sha,
            candidate_sha=self_adoption_candidate_sha,
        )
        plan["updated_manifest"] = updated_manifest
        plan["status"] = "READY" if updated_manifest != target_manifest else "NOOP"

    if plan["status"] != "READY":
        return {
            "status": plan["status"],
            "repository": repository,
            "source_commit": source_commit,
            "target_base_sha": target_base_sha,
            "destination_base_sha": target_base_sha,
            "operations": [
                {key: value for key, value in item.items() if key != "content"}
                for item in plan["operations"]
            ],
            "changed_paths": sorted(set(
                item["path"] for item in plan["operations"]
                if isinstance(item, dict) and isinstance(item.get("path"), str)
            )),
            "conflicts": plan["conflicts"],
            "no_writes": True,
            "writes_performed": False,
        }

    if self_adoption and plan["operations"]:
        return {
            "status": "BLOCKED_SELF_ADOPTION_NON_MANIFEST_CHANGE",
            "repository": repository,
            "source_commit": source_commit,
            "candidate_commit": self_adoption_candidate_sha,
            "target_base_sha": target_base_sha,
            "operations": [],
            "no_writes": True,
        }

    manifest_entry = target_tree.get("bootstrap-manifest.json")
    if manifest_entry is None or manifest_entry.get("mode") not in ("100644", "100755"):
        raise ValueError("destination manifest is not a regular tracked file")
    manifest_bytes = (json.dumps(plan["updated_manifest"], indent=2, ensure_ascii=False) + "\n").encode()

    if self_adoption:
        actual_plan_digest = self_adoption_plan_digest(
            repository=repository,
            release=release,
            candidate_sha=self_adoption_candidate_sha,
            destination_base_sha=target_base_sha,
            manifest_bytes=manifest_bytes,
        )
        if self_adoption_preview:
            return {
                "status": "READY",
                "plan_id": actual_plan_digest,
                "plan_digest": actual_plan_digest,
                "repository": repository,
                "source_release": release,
                "source_commit": source_commit,
                "candidate_commit": self_adoption_candidate_sha,
                "destination_base_sha": target_base_sha,
                "changed_paths": ["bootstrap-manifest.json"],
                "operations": [],
                "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                "writes_performed": False,
                "no_writes": True,
            }
        try:
            validate_self_adoption_apply(
                expected_plan_digest,
                expected_destination_base_sha,
                actual_plan_digest,
                target_base_sha,
            )
        except ValueError as exc:
            reason = str(exc)
            status = (
                "BLOCKED_SELF_ADOPTION_STALE_BASE" if "STALE_BASE" in reason else
                "BLOCKED_SELF_ADOPTION_STALE_PLAN" if "STALE_PLAN" in reason else
                "BLOCKED_SELF_ADOPTION_PREVIEW_REQUIRED"
            )
            return {
                "status": status,
                "repository": repository,
                "source_commit": source_commit,
                "candidate_commit": self_adoption_candidate_sha,
                "destination_base_sha": target_base_sha,
                "reason": reason,
                "no_writes": True,
            }
    elif not gateway_child_required and (expected_plan_digest or expected_destination_base_sha):
        raise ValueError("expected self-adoption Preview fields are valid only in self-adoption mode")

    if plan.get("plan_mode") == "TEMPLATE_UPDATE":
        write_operations = []
        for item in plan["operations"]:
            encoded = item.get("content_base64")
            if not isinstance(encoded, str):
                raise ValueError(f"composite operation is missing base64 content: {item.get('path')}")
            try:
                content = base64.b64decode(encoded, validate=True)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"composite operation content is invalid for {item.get('path')}") from exc
            if sha256(content, item["path"]) != item.get("sha256"):
                raise ValueError(f"composite operation digest mismatch for {item.get('path')}")
            write_operations.append({"path": item["path"], "content": content, "mode": item["mode"]})
    else:
        write_operations = list(plan["operations"])

    if plan.get("plan_mode") == "TEMPLATE_UPDATE":
        changed_paths = [item["path"] for item in write_operations]
        if manifest_changed:
            changed_paths.append("bootstrap-manifest.json")
        changed_paths.sort()
    else:
        changed_paths = ["bootstrap-manifest.json"] if self_adoption else [item["path"] for item in write_operations]
    if not changed_paths and plan["updated_manifest"] == target_manifest:
        return {"status": "NOOP", "repository": repository, "source_commit": source_commit, "target_base_sha": target_base_sha}
    blobs_to_write = list(write_operations)
    if self_adoption or plan.get("plan_mode") != "TEMPLATE_UPDATE" or manifest_changed:
        blobs_to_write.append({
            "path": "bootstrap-manifest.json",
            "content": manifest_bytes,
            "mode": manifest_entry["mode"],
        })
    tree_entries = []
    for item in blobs_to_write:
        blob = api("POST", f"repos/{repository}/git/blobs", {
            "content": base64.b64encode(item["content"]).decode("ascii"),
            "encoding": "base64",
        })
        blob_sha = blob.get("sha")
        if not isinstance(blob_sha, str) or not SHA_RE.fullmatch(blob_sha):
            raise ValueError("GitHub did not return a valid blob SHA")
        tree_entries.append({
            "path": item["path"],
            "mode": item["mode"],
            "type": "blob",
            "sha": blob_sha,
        })

    latest_target_ref = graphql_ref(repository, f"refs/heads/{target_default}")
    latest_target_sha = ((latest_target_ref or {}).get("target") or {}).get("oid")
    if not destination_head_is_current(target_base_sha, latest_target_sha):
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "expected_base_sha": target_base_sha,
            "actual_base_sha": latest_target_sha,
            "message": "Destination default branch moved during planning; no branch or pull request was created.",
        }

    if existing_pr_state is not None:
        issue_number = existing_pr_state["tracking_issue_number"]
        branch_name = existing_pr_state["head_branch"]
    else:
        issue_files = ["bootstrap-manifest.json"] if self_adoption else changed_paths
        issue_number = open_update_issue(
            repository, source_commit, issue_files,
            self_adoption_candidate_sha=self_adoption_candidate_sha,
            release_tag=release.get("tag_name") if release else None,
        )
        branch_name = template_update_branch_name(issue_number, source_commit, self_adoption=self_adoption, destination_branch_policy=plan.get("destination_branch_policy"))
    existing_ref = graphql_ref(repository, f"refs/heads/{branch_name}")
    new_commit_sha = None

    if existing_ref is not None and existing_pr_state is None:
        new_commit_sha = (existing_ref.get("target") or {}).get("oid")
        if not isinstance(new_commit_sha, str) or not SHA_RE.fullmatch(new_commit_sha):
            raise ValueError("existing update branch has no valid commit SHA")
        existing_commit = graphql_commit(repository, new_commit_sha)
        parents = (existing_commit.get("parents") or {}).get("nodes", [])
        parent_sha = parents[0].get("oid") if parents else None
        if not destination_head_is_current(target_base_sha, parent_sha):
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "message": "Existing update branch was created from a different destination base SHA; it was not changed.",
            }
        _existing_tree_sha, existing_tree = tree_map(repository, new_commit_sha, {item["path"] for item in blobs_to_write})
        existing_files = {}
        for item in blobs_to_write:
            entry = existing_tree.get(item["path"])
            if entry is not None:
                existing_files[item["path"]] = decode_blob(repository, entry, {})
        expected_files = {item["path"]: item["content"] for item in blobs_to_write}
        expected_modes = {item["path"]: item["mode"] for item in blobs_to_write}
        if not branch_tree_matches_plan(
            parent_sha, target_base_sha, expected_files, expected_modes, existing_tree, existing_files
        ):
            raise ValueError("existing update branch content or modes differ from the deterministic update plan")

        pulls = graphql_open_pulls(repository, branch_name, target_default)
        for pull in pulls:
            if pull.get("headRefName") != branch_name:
                continue
            if (
                pull.get("headRefOid") != new_commit_sha
                or pull.get("baseRefName") != target_default
                or source_commit not in pull.get("body", "")
            ):
                raise ValueError("existing update PR does not match the verified branch, base, and source revision")
            return {
                "status": "EXISTING_PR",
                "repository": repository,
                "issue_number": issue_number,
                "pull_request_url": pull.get("url"),
                "head_sha": new_commit_sha,
                "verified_paths": [item["path"] for item in blobs_to_write],
            }
    else:
        base_commit = graphql_commit(repository, target_base_sha)
        base_tree_sha = base_commit.get("tree", {}).get("oid")
        tree_entries_by_path = {}
        if existing_pr_state is not None:
            for merge_item in existing_pr_tree_updates:
                if merge_item.get("sha") is None:
                    tree_entries_by_path[merge_item["path"]] = {
                        "path": merge_item["path"],
                        "mode": merge_item.get("mode") or "100644",
                        "type": "blob",
                        "sha": None,
                    }
                    continue
                merge_content = merge_item.get("content")
                if not isinstance(merge_content, bytes):
                    raise ValueError(f"existing PR merge is missing verified content for {merge_item['path']}")
                merge_blob = api("POST", f"repos/{repository}/git/blobs", {
                    "content": base64.b64encode(merge_content).decode("ascii"),
                    "encoding": "base64",
                })
                merge_blob_sha = merge_blob.get("sha")
                if merge_blob_sha != merge_item.get("sha"):
                    raise ValueError(f"existing PR merge blob SHA mismatch for {merge_item['path']}")
                tree_entries_by_path[merge_item["path"]] = {
                    "path": merge_item["path"],
                    "mode": merge_item["mode"],
                    "type": "blob",
                    "sha": merge_blob_sha,
                }
        for item in tree_entries:
            tree_entries_by_path[item["path"]] = item
        tree_entries = [tree_entries_by_path[path] for path in sorted(tree_entries_by_path)]
        new_tree = api("POST", f"repos/{repository}/git/trees", {
            "base_tree": base_tree_sha,
            "tree": tree_entries,
        })
        tree_sha = new_tree.get("sha")
        if not isinstance(tree_sha, str) or not SHA_RE.fullmatch(tree_sha):
            raise ValueError("GitHub did not return a valid update tree SHA")
        commit_parents = (
            [existing_pr_state["head_sha"]]
            if existing_pr_state is not None and existing_pr_state.get("base_is_ancestor") is True
            else (
                [existing_pr_state["head_sha"], target_base_sha]
                if existing_pr_state is not None else [target_base_sha]
            )
        )
        commit_payload = {
            "message": (
                SELF_ADOPTION_COMMIT_MESSAGE
                if self_adoption else (
                    existing_pr_update_commit_message(
                        existing_pr_state["pull_request_number"],
                        issue_number,
                        source_commit,
                        existing_pr_state["head_sha"],
                        target_base_sha,
                        plan.get("plan_id"),
                        idempotency_key,
                    )
                    if existing_pr_state is not None
                    else f"chore(template): update managed baseline from {source_commit[:12]}"
                )
            ),
            "tree": tree_sha,
            "parents": commit_parents,
        }
        if commit_identity is not None:
            name = commit_identity.get("name") if isinstance(commit_identity, dict) else None
            email = commit_identity.get("email") if isinstance(commit_identity, dict) else None
            if (
                not isinstance(name, str) or not name.strip()
                or not isinstance(email, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
            ):
                raise ValueError("trusted commit identity must include a name and verified email")
            commit_payload["author"] = {"name": name, "email": email}
            commit_payload["committer"] = {"name": name, "email": email}
        new_commit = api("POST", f"repos/{repository}/git/commits", commit_payload)
        new_commit_sha = new_commit.get("sha")
        if not isinstance(new_commit_sha, str) or not SHA_RE.fullmatch(new_commit_sha):
            raise ValueError("GitHub did not return a valid update commit SHA")
        latest_target_ref = graphql_ref(repository, f"refs/heads/{target_default}")
        latest_target_sha = ((latest_target_ref or {}).get("target") or {}).get("oid")
        if latest_target_sha != target_base_sha:
            return {
                "status": "STALE_DESTINATION",
                "repository": repository,
                "expected_base_sha": target_base_sha,
                "actual_base_sha": latest_target_sha,
                "message": "Destination default branch moved before branch creation; no destination ref or pull request was created.",
            }
        if existing_pr_state is not None:
            latest_pr_ref = graphql_ref(repository, f"refs/heads/{branch_name}")
            latest_pr_sha = ((latest_pr_ref or {}).get("target") or {}).get("oid")
            if latest_pr_sha != existing_pr_state["head_sha"]:
                return {
                    "status": "STALE_EXISTING_PR_HEAD",
                    "repository": repository,
                    "pull_request_number": existing_pr_state["pull_request_number"],
                    "expected_head_sha": existing_pr_state["head_sha"],
                    "actual_head_sha": latest_pr_sha,
                    "no_writes": True,
                }
            api_patch_ref(repository, branch_name, new_commit_sha)
        else:
            api("POST", f"repos/{repository}/git/refs", {
                "ref": f"refs/heads/{branch_name}",
                "sha": new_commit_sha,
            })

    latest_target_ref = graphql_ref(repository, f"refs/heads/{target_default}")
    latest_target_sha = ((latest_target_ref or {}).get("target") or {}).get("oid")
    if latest_target_sha != target_base_sha:
        return {
            "status": "STALE_DESTINATION",
            "repository": repository,
            "expected_base_sha": target_base_sha,
            "actual_base_sha": latest_target_sha,
            "message": "Destination default branch moved before pull request creation; the update branch was left intact for safe inspection.",
        }

    if self_adoption:
        summary = (
            f"Record self-adoption of published release `{release['tag_name']}` without downgrading the repository.\n\n"
            f"- Candidate commit: `{self_adoption_candidate_sha}`\n"
            f"- Published source release: `{release['tag_name']}`\n"
            f"- Immutable source SHA: `{source_commit}`\n"
            f"- Destination base SHA: `{target_base_sha}`\n"
            "- This PR changes only `bootstrap-manifest.json`; all managed file contents, modes, and ownership classifications are preserved.\n"
            "- The published source release is an ancestor of the candidate, and the candidate is an ancestor of the exact destination base; the destination may be ahead without rewriting managed files.\n"
        )
    elif plan.get("plan_mode") == "TEMPLATE_UPDATE":
        summary = (
            f"Propose one composite Bootstrap/Gateway update from [{source_commit[:12]}]({source_meta.get('html_url', 'https://github.com/' + source_repository)}/commit/{source_commit}).\n\n"
            f"- Destination base SHA: `{target_base_sha}`\n"
            f"- Immutable source SHA: `{source_commit}`\n"
            f"- Composite plan digest: `{plan.get('composite_plan_digest')}`\n"
            f"- Manifest SHA-256: `{plan.get('manifest_sha256')}`\n"
            "- Bootstrap-managed paths and manifest component pins were updated from the validated source.\n"
            "- Exactly three Gateway child artifacts were planned under `externally-managed` ownership.\n"
            "- Repository-owned and owner-managed paths, including AGENTS.md, were preserved.\n"
        )
    else:
        summary = (
            f"Propose the reviewed Bootstrap-managed baseline from [{source_commit[:12]}]({source_meta.get('html_url', 'https://github.com/' + source_repository)}/commit/{source_commit}).\n\n"
            f"- Destination base SHA: `{target_base_sha}`\n"
            f"- Immutable source SHA: `{source_commit}`\n"
            "- Only paths explicitly marked `bootstrap-managed` were considered.\n"
            "- Locally drifted, untracked, repository-owned, and owner-managed files were not overwritten.\n"
        )
    pr_body = format_update_pr_body(issue_number, summary)
    verified_pr = resolve_update_pull_request(
        repository,
        existing_pr_state=existing_pr_state,
        branch_name=branch_name,
        target_default=target_default,
        new_commit_sha=new_commit_sha,
        title=(
            SELF_ADOPTION_PR_TITLE
            if self_adoption else f"chore(template): update managed baseline ({source_commit[:12]})"
        ),
        body=pr_body,
    )
    pr_number = verified_pr["number"]
    verification_paths = {item["path"] for item in blobs_to_write}
    if existing_pr_state is not None:
        verification_paths.update(item["path"] for item in existing_pr_tree_updates)
    verified_tree_sha, verified_tree = tree_map(
        repository, new_commit_sha, verification_paths
    )
    try:
        for item in blobs_to_write:
            entry = verified_tree.get(item["path"])
            if entry is None:
                raise ValueError(f"PR read-back is missing {item['path']}")
            if entry.get("type") != "blob" or entry.get("mode") != item["mode"]:
                raise ValueError(f"PR read-back mode/type mismatch for {item['path']}")
            readback = decode_blob(repository, entry, {})
            if sha256(readback, item["path"]) != sha256(item["content"], item["path"]):
                raise ValueError(f"PR read-back digest mismatch for {item['path']}")
        if existing_pr_state is not None:
            for merge_item in existing_pr_tree_updates:
                entry = verified_tree.get(merge_item["path"])
                if merge_item.get("sha") is None:
                    if entry is not None:
                        raise ValueError(f"existing PR deletion read-back failed for {merge_item['path']}")
                    continue
                if entry is None or entry.get("mode") != merge_item.get("mode") or entry.get("type") != "blob":
                    raise ValueError(f"existing PR merge read-back mode/type mismatch for {merge_item['path']}")
                readback = decode_blob(repository, entry, {})
                if sha256(readback, merge_item["path"]) != sha256(merge_item["content"], merge_item["path"]):
                    raise ValueError(f"existing PR merge read-back digest mismatch for {merge_item['path']}")
    except HashValidationError as exc:
        return {
            "status": "PARTIAL",
            "repository": repository,
            "issue_number": issue_number,
            "pull_request_number": pr_number,
            "pull_request_url": verified_pr.get("url"),
            "head_sha": new_commit_sha,
            "target_base_sha": target_base_sha,
            "reason": "POST_WRITE_HASH_VALIDATION_ERROR",
            "message": f"PR was created but read-back hash validation could not complete: {exc}",
            "no_writes": False,
        }

    return {
        "status": "EXISTING_PR_UPDATED" if existing_pr_state is not None else "PULL_REQUEST_CREATED",
        "repository": repository,
        "issue_number": issue_number,
        "pull_request_number": pr_number,
        "pull_request_url": verified_pr.get("url"),
        "source_commit": source_commit,
        "target_base_sha": target_base_sha,
        "head_sha": new_commit_sha,
        "verified_paths": sorted(verification_paths),
        **({
            "parent_shas": commit_parents,
            "updated_existing_pull_request": True,
        } if existing_pr_state is not None else {}),
    }


def main(argv: list[str] | None = None, *, github_api_client=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-repository", required=True, help="Destination repository in owner/name form")
    parser.add_argument("--source-repository", default=SOURCE_REPOSITORY)
    parser.add_argument("--source-sha", required=True, help="Full immutable Bootstrap source commit SHA")
    parser.add_argument(
        "--source-root",
        type=Path,
        default=ROOT,
        help="Bootstrap Git checkout whose HEAD is the requested immutable source SHA",
    )
    parser.add_argument("--self-adoption-candidate-sha", help="Candidate commit being validated; enables manifest-only self-adoption from the latest published prior release")
    parser.add_argument("--self-adoption-preview", action="store_true", help="Return a read-only self-adoption plan and digest without creating an Issue or PR")
    parser.add_argument("--expected-plan-digest", help="Exact plan digest returned by self-adoption Preview; required for Apply")
    parser.add_argument("--expected-destination-base-sha", help="Exact destination base SHA returned by self-adoption Preview; required for Apply")
    parser.add_argument("--client", choices=["cli"], help="Explicit local maintainer transport; destination workflows use GITHUB_TOKEN by default")
    args = parser.parse_args(argv)
    try:
        if not valid_repository(args.target_repository) or not valid_repository(args.source_repository):
            raise ValueError("repositories must use owner/name form")
        client = github_api_client or (CliGitHubApiClient() if args.client == "cli" else GitHubTokenApiClient())
        with use_github_api_client(client):
            result = create_update_pr(
                args.target_repository, args.source_repository, args.source_sha, args.source_root,
                self_adoption_candidate_sha=args.self_adoption_candidate_sha,
                self_adoption_preview=args.self_adoption_preview,
                expected_plan_digest=args.expected_plan_digest,
                expected_destination_base_sha=args.expected_destination_base_sha,
            )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 3 if str(result.get("status", "")).startswith(("BLOCKED", "STALE")) else 0
    except HashValidationError as exc:
        print(json.dumps({"status": "VALIDATION_ERROR", "error": str(exc), "validation_error": {"path": exc.path, "message": str(exc)}, "file_decisions": ([{"path": exc.path, "status": "VALIDATION_ERROR"}] if exc.path else []), "no_writes": True, "operations": [], "conflicts": []}, sort_keys=True))
        return 4
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"TEMPLATE_UPDATE_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())