#!/usr/bin/env python3
"""Deterministic, read-only planning primitives for adopting legacy repositories.

Remote observation and PR application are deliberately separate layers. This
module accepts bounded snapshots at immutable source/destination commits and
never performs network or filesystem mutation.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def valid_relative_path(value: str) -> bool:
    """Accept one canonical repository file path, never a traversal or directory."""
    if not isinstance(value, str) or not value or value.endswith("/") or "\\" in value or "\x00" in value:
        return False
    path = PurePosixPath(value)
    return (
        not path.is_absolute()
        and path.as_posix() == value
        and all(part not in ("", ".", "..") for part in path.parts)
    )


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
) -> dict[str, Any]:
    """Build a stable all-or-nothing plan for Bootstrap-managed source files.

    Missing destination paths are proposed for creation. Byte-identical files
    are safe to adopt into managed ownership without rewriting them. Any
    non-identical collision blocks the complete plan. Paths not declared as
    Bootstrap-managed by the source manifest are never considered.
    """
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

    create: list[dict[str, str]] = []
    adopt: list[dict[str, str]] = []
    conflicts: list[dict[str, str | None]] = []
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
        if not isinstance(content, bytes) or mode not in ("100644", "100755"):
            conflicts.append({"path": path, "reason": "SOURCE_FILE_MISSING_OR_UNSAFE", "source_sha256": None, "destination_sha256": None})
            continue
        source_digest = sha256(content)
        if source_digest != entry.get("sha256"):
            conflicts.append({"path": path, "reason": "SOURCE_DIGEST_MISMATCH", "source_sha256": source_digest, "destination_sha256": None})
            continue

        existing = destination_files.get(path)
        existing_mode = destination_modes.get(path)
        if existing is None:
            create.append({"path": path, "source_path": source_path, "mode": mode, "sha256": source_digest})
        elif not isinstance(existing, bytes) or existing_mode not in ("100644", "100755"):
            conflicts.append({"path": path, "reason": "DESTINATION_NOT_REGULAR_FILE", "source_sha256": source_digest, "destination_sha256": None})
        elif sha256(existing) == source_digest and existing_mode == mode:
            adopt.append({"path": path, "source_path": source_path, "mode": mode, "sha256": source_digest})
        else:
            conflicts.append({
                "path": path,
                "reason": "DESTINATION_PATH_COLLISION",
                "source_sha256": source_digest,
                "destination_sha256": sha256(existing),
            })

    managed_paths = {
        path for path, entry in managed.items()
        if isinstance(entry, dict) and entry.get("owner") == "bootstrap-managed"
    }
    for path in sorted(destination_files):
        if path not in managed_paths:
            preserved.append(path)

    if conflicts:
        status = "BLOCKED"
        operations: list[dict[str, str]] = []
    else:
        status = "READY"
        operations = create

    return {
        "status": status,
        "repository": repository,
        "source_repository": source_manifest.get("repository"),
        "source_commit": source_commit,
        "destination_base_sha": destination_base_sha,
        "manifest_schema_version": 2,
        "operations": operations,
        "adopt_identical": adopt,
        "preserved_destination_paths": preserved,
        "conflicts": conflicts,
        "summary": {
            "create": len(create) if not conflicts else 0,
            "adopt_identical": len(adopt) if not conflicts else 0,
            "preserved": len(preserved),
            "conflicts": len(conflicts),
        },
    }
