#!/usr/bin/env python3
"""Network-free, deterministic transformation for a repository created from the Bootstrap template."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SOURCE = "mojtaba-arvin/github-repository-bootstrap"
DEFAULT_UPDATE_POLICY = {
    "contract_version": 1,
    "enabled": True,
    "auto_merge": "when_required_checks_pass",
    "update_channels": ["compatible", "registered_migration"],
    "require_required_checks": True,
    "require_exact_preview_apply_binding": True,
}
EXECUTION_SPEC_PATH = "docs/EXECUTION-SPECIFICATION.md"
EXECUTION_SPEC_TEMPLATE = ".agents/skills/project-execution-specification/references/EXECUTION-SPECIFICATION-TEMPLATE.md"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from manifest_state import validate_v2  # noqa: E402


def _validate_repository(repository: str) -> None:
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("repository must be OWNER/REPOSITORY")
    if repository.casefold() == SOURCE.casefold():
        raise ValueError("Refusing to initialize the source template repository itself")


def _validate_branch(branch: str) -> None:
    invalid = (
        not isinstance(branch, str) or not branch or branch.startswith(("/", "."))
        or branch.endswith(("/", ".", ".lock")) or ".." in branch or "@{" in branch
        or "//" in branch or any(char in branch for char in " ~^:?*[\\")
        or any(ord(char) < 32 or ord(char) == 127 for char in branch)
    )
    if invalid:
        raise ValueError("default_branch is not a valid Git branch name")


def _load_documents(root: Path) -> tuple[Path, Path, dict[str, Any], dict[str, Any]]:
    if not root.exists() or not root.is_dir() or root.is_symlink():
        raise ValueError("root must be an existing non-symlink directory")
    policy_path = root / ".github/agent-policy.json"
    manifest_path = root / "bootstrap-manifest.json"
    if policy_path.is_symlink() or manifest_path.is_symlink():
        raise ValueError("policy and manifest files must not be symlinks")
    try:
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to load destination policy/manifest: {type(exc).__name__}") from exc
    if not isinstance(policy, dict):
        raise ValueError("agent policy must be a JSON object")
    if policy.get("schema_version") != 1:
        raise ValueError("unsupported agent policy schema_version")
    actors = policy.get("trusted_actor_ids")
    if not isinstance(actors, list) or any(type(value) is not int or value <= 0 for value in actors):
        raise ValueError("trusted_actor_ids must be an array of positive numeric GitHub user IDs")
    if len(actors) != len(set(actors)):
        raise ValueError("trusted_actor_ids must not contain duplicates")
    validate_v2(manifest)
    if ".github/agent-policy.json" not in manifest["desired_state"]["managed_paths"]:
        raise ValueError("manifest is missing the managed policy-path declaration")
    if manifest["desired_state"]["managed_paths"][".github/agent-policy.json"]["owner"] != "bootstrap-managed":
        raise ValueError("agent policy path is not declared bootstrap-managed")
    return policy_path, manifest_path, policy, manifest


def transform(root: Path, repository: str, default_branch: str, actor_id: int | None = None) -> dict[str, str]:
    """Return deterministic destination files; actor enrollment is optional and explicit."""
    _validate_repository(repository)
    _validate_branch(default_branch)
    if actor_id is not None and (type(actor_id) is not int or actor_id <= 0):
        raise ValueError("actor_id must be a positive numeric GitHub user ID when supplied")

    policy_path, manifest_path, policy, manifest = _load_documents(root)
    policy = copy.deepcopy(policy)
    manifest = copy.deepcopy(manifest)
    manifest.setdefault("update_policy", copy.deepcopy(DEFAULT_UPDATE_POLICY))

    manifest_actors = manifest.get("identity", {}).get("trusted_actor_ids")
    if not isinstance(manifest_actors, list) or any(type(value) is not int or value <= 0 for value in manifest_actors):
        raise ValueError("manifest identity trusted_actor_ids must be an array of positive numeric GitHub user IDs")
    if len(manifest_actors) != len(set(manifest_actors)):
        raise ValueError("manifest identity trusted_actor_ids must not contain duplicates")
    if manifest_actors != policy["trusted_actor_ids"]:
        raise ValueError("policy and manifest trusted actor allowlists must match before initialization")

    actors = sorted(set(policy["trusted_actor_ids"]) | ({actor_id} if actor_id is not None else set()))
    policy["trusted_actor_ids"] = actors
    policy_text = json.dumps(policy, indent=2, ensure_ascii=False) + "\n"

    manifest["repository"] = repository
    manifest["default_branch"] = default_branch
    manifest.setdefault("creation", {})["method"] = "github-template"
    manifest.setdefault("identity", {})["trusted_actor_ids"] = actors
    manifest["template_provenance"] = {
        "used": True,
        "status": "TEMPLATE_INITIALIZED",
        "source_repository": SOURCE,
    }
    manifest["template_distribution"] = {
        "source": SOURCE,
        "repository_template_setting": "NOT_APPLICABLE_TO_DESTINATION",
        "copy_model": "GitHub repository template copy initialized through a reviewed destination pull request",
        "status": "TEMPLATE_INITIALIZED",
    }
    manifest["desired_state"]["managed_paths"][".github/agent-policy.json"]["sha256"] = hashlib.sha256(
        policy_text.encode("utf-8")
    ).hexdigest()

    manifest["observed_state"] = {
        "status": "NOT_OBSERVED",
        "observed_at": None,
        "repository": {},
        "managed_paths": {},
    }
    manifest["applied_state"] = {"status": "NOT_RECORDED", "operations": []}
    verification = manifest.setdefault("verification", {})
    verification["last_verified_at"] = None
    verification["state"] = "NOT_VERIFIED"
    verification["evidence"] = {}

    validate_v2(manifest)
    changes = {
        str(policy_path): policy_text,
        str(manifest_path): json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
    }
    spec_path = root / EXECUTION_SPEC_PATH
    if spec_path.is_symlink():
        raise ValueError("execution specification must not be a symlink")
    if not spec_path.exists():
        template_path = root / EXECUTION_SPEC_TEMPLATE
        if template_path.is_symlink() or not template_path.is_file():
            raise ValueError("execution specification template is missing or is not a regular file")
        changes[str(spec_path)] = template_path.read_text(encoding="utf-8")
    elif not spec_path.is_file():
        raise ValueError("execution specification path exists but is not a regular file")
    return changes


def _write_atomically(changes: dict[str, str]) -> None:
    staged: list[tuple[Path, Path]] = []
    try:
        for name, content in changes.items():
            target = Path(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".bootstrap-tmp")
            with temporary.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
                handle.flush()
            staged.append((temporary, target))
        for temporary, target in staged:
            temporary.replace(target)
    except OSError:
        for temporary, _target in staged:
            temporary.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--actor-id", type=int)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        changes = transform(args.root, args.repository, args.default_branch, args.actor_id)
        if not args.apply:
            for path, content in changes.items():
                print(f"--- {Path(path).relative_to(args.root)} (preview) ---")
                print(content, end="")
            print("\nPreview only; pass --apply to write changes.")
            return 0
        _write_atomically(changes)
        print(f"Initialized {args.repository}; review the changed policy, manifest, and execution specification files.")
        return 0
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
