#!/usr/bin/env python3
"""Versioned, fail-closed reconciliation primitives for repository adoption."""
from __future__ import annotations

import difflib
import hashlib
from typing import Any

RECONCILIATION_VERSION = 1
MAX_TEXT_BYTES = 1_000_000
KNOWN_MIGRATIONS = frozenset({
    "legacy-agent-policy-v1",
    "legacy-agent-workflow-v1",
    "gateway-capabilities-v1",
})


def content_sha256(content: bytes) -> str:
    if not isinstance(content, bytes):
        raise TypeError("reconciliation content must be bytes")
    return hashlib.sha256(content).hexdigest()


def validate_rule(rule: dict[str, Any], base: bytes) -> dict[str, Any]:
    """Accept only explicitly versioned migration identifiers and a verified base."""
    if not isinstance(rule, dict) or rule.get("version") != RECONCILIATION_VERSION:
        raise ValueError("unsupported reconciliation rule version")
    migration_id = rule.get("migration_id")
    if migration_id not in KNOWN_MIGRATIONS:
        raise ValueError("unknown reconciliation migration identifier")
    expected = rule.get("base_sha256")
    if not isinstance(expected, str) or expected != content_sha256(base):
        raise ValueError("reconciliation base digest mismatch")
    return {"version": RECONCILIATION_VERSION, "migration_id": migration_id, "base_sha256": expected}


def _edits(base_lines: list[str], changed_lines: list[str]) -> list[tuple[int, int, list[str]]]:
    matcher = difflib.SequenceMatcher(a=base_lines, b=changed_lines, autojunk=False)
    return [
        (start, end, changed_lines[new_start:new_end])
        for tag, start, end, new_start, new_end in matcher.get_opcodes()
        if tag != "equal"
    ]


def three_way_merge(base: bytes, source: bytes, destination: bytes) -> dict[str, Any]:
    """Merge disjoint UTF-8 line edits; overlapping edits fail closed without markers."""
    for value in (base, source, destination):
        if not isinstance(value, bytes) or len(value) > MAX_TEXT_BYTES or b"\x00" in value:
            return {"status": "BLOCKED", "reason": "UNSUPPORTED_CONTENT"}
        try:
            value.decode("utf-8")
        except UnicodeDecodeError:
            return {"status": "BLOCKED", "reason": "NON_UTF8_CONTENT"}
    if destination == base:
        merged = source
    elif source == base or source == destination:
        merged = destination
    else:
        base_lines = base.decode("utf-8").splitlines(keepends=True)
        source_lines = source.decode("utf-8").splitlines(keepends=True)
        destination_lines = destination.decode("utf-8").splitlines(keepends=True)
        left = _edits(base_lines, source_lines)
        right = _edits(base_lines, destination_lines)
        combined = list(left)
        for candidate in right:
            start, end, replacement = candidate
            duplicate = False
            for other_start, other_end, other_replacement in left:
                overlaps = max(start, other_start) < min(end, other_end)
                same_insertion = start == end == other_start == other_end
                insertion_inside = (
                    (start == end and other_start < start < other_end)
                    or (other_start == other_end and start < other_start < end)
                )
                if overlaps or insertion_inside or same_insertion:
                    if candidate == (other_start, other_end, other_replacement):
                        duplicate = True
                        break
                    return {"status": "BLOCKED", "reason": "OVERLAPPING_EDITS"}
            if not duplicate:
                combined.append(candidate)
        result = list(base_lines)
        for start, end, replacement in sorted(combined, key=lambda item: (item[0], item[1]), reverse=True):
            result[start:end] = replacement
        merged = "".join(result).encode("utf-8")
    return {
        "status": "READY",
        "content": merged,
        "before_sha256": content_sha256(destination),
        "source_sha256": content_sha256(source),
        "after_sha256": content_sha256(merged),
        "preserved_destination_changes": destination != base and merged != source,
    }


def verify_destination_base(expected_sha: str, actual_sha: str) -> dict[str, Any]:
    """Require exact destination identity before applying a previously previewed plan."""
    if expected_sha != actual_sha:
        return {"status": "STALE_DESTINATION", "expected_sha": expected_sha, "actual_sha": actual_sha}
    return {"status": "CURRENT", "expected_sha": expected_sha, "actual_sha": actual_sha}


def reconcile_file(
    *,
    path: str,
    source: bytes,
    source_mode: str,
    destination: bytes,
    destination_mode: str,
    base: bytes | None = None,
    rule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify exact equality, mode-only drift, safe three-way merge, or conflict."""
    if source_mode not in ("100644", "100755") or destination_mode not in ("100644", "100755"):
        return {"status": "BLOCKED", "kind": "UNSAFE_MODE", "path": path}
    if source == destination:
        if source_mode == destination_mode:
            return {"status": "READY", "kind": "IDENTICAL", "path": path, "content": source, "mode": source_mode}
        return {
            "status": "READY", "kind": "MODE_ONLY_DRIFT", "path": path,
            "content": source, "mode": source_mode,
            "before_sha256": content_sha256(destination), "after_sha256": content_sha256(source),
            "before_mode": destination_mode, "after_mode": source_mode,
            "migration_id": "mode-only-drift-v1", "reconciliation_version": RECONCILIATION_VERSION,
        }
    if base is not None and rule is not None:
        try:
            validated = validate_rule(rule, base)
        except ValueError as exc:
            return {"status": "BLOCKED", "kind": "INVALID_RECONCILIATION_RULE", "path": path, "reason": str(exc)}
        merged = three_way_merge(base, source, destination)
        if merged["status"] == "READY":
            return {
                "status": "READY", "kind": "THREE_WAY_MERGE", "path": path,
                "content": merged["content"], "mode": source_mode,
                "before_mode": destination_mode, "after_mode": source_mode,
                "migration_id": validated["migration_id"], "reconciliation_version": RECONCILIATION_VERSION,
                "base_sha256": validated["base_sha256"], "before_sha256": merged["before_sha256"],
                "source_sha256": merged["source_sha256"], "after_sha256": merged["after_sha256"],
                "preserved_destination_changes": merged["preserved_destination_changes"],
            }
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "path": path, "reason": merged["reason"]}
    return {
        "status": "BLOCKED", "kind": "DESTINATION_PATH_COLLISION", "path": path,
        "before_sha256": content_sha256(destination), "source_sha256": content_sha256(source),
    }
