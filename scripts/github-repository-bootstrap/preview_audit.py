"""Deterministic, auditable adoption Preview reports."""
from __future__ import annotations

import copy
from pathlib import Path
from functools import lru_cache
from typing import Any

from adoption_contract import canonical_json_bytes
from hash_validation import HASH_VALIDATION_VERSION, verification_metadata, verified_sha256

TOOL_FILES = ("adoption.py", "adoption_apply.py", "adoption_contract.py", "adoption_reconciliation.py", "hash_validation.py", "preview_audit.py", "template_update.py", "validate_package_integrity.py")


@lru_cache(maxsize=1)
def _tool_identity() -> tuple[dict[str, str], dict[str, str]]:
    verifier = verification_metadata()
    source_root = Path(__file__).resolve().parent
    tool_file_digests = {
        name: verified_sha256((source_root / name).read_bytes())
        for name in TOOL_FILES
    }
    repository_root = source_root.parents[1]
    version_file = repository_root / "VERSION"
    tool_version = version_file.read_text(encoding="utf-8").strip()
    if not tool_version:
        raise ValueError("Bootstrap VERSION file is empty")
    tool_file_digests["VERSION"] = verified_sha256(version_file.read_bytes())
    tool_file_digests["package-integrity.json"] = verified_sha256((repository_root / "package-integrity.json").read_bytes())
    tool_file_digests["schemas/package-integrity-v1.schema.json"] = verified_sha256((repository_root / "schemas/package-integrity-v1.schema.json").read_bytes())
    tool_sha = verified_sha256(canonical_json_bytes(tool_file_digests))
    return (
        {"name": "github-repository-bootstrap", "version": tool_version, "sha256": tool_sha},
        verifier,
    )


def finalize_preview(plan: dict[str, Any]) -> dict[str, Any]:
    """Attach stable per-file decisions and a machine-verifiable Preview audit."""
    source_checks = {item.get("path"): item for item in plan.get("source_verification", [])}
    destination_checks = {item.get("path"): item for item in plan.get("destination_verification", [])}
    decisions: list[dict[str, Any]] = []
    preserved_paths = set(plan.get("preserved_destination_paths", []))
    for path in sorted(set(source_checks) | set(destination_checks)):
        source = source_checks.get(path, {})
        destination = destination_checks.get(path, {})
        if destination.get("status") in ("PRESERVED", "PRESERVED_CUSTOMIZATION") or (
            path in preserved_paths and destination.get("status") != "BLOCKED"
        ):
            state, decision = "MATCH", "PRESERVE"
        elif source.get("status") != "VERIFIED" or destination.get("status") == "BLOCKED":
            state, decision = "CONFLICT", "CONFLICT"
        elif destination.get("status") == "ABSENT":
            state, decision = "MATCH", "ADD"
        elif destination.get("status") == "VERIFIED_IDENTICAL":
            state, decision = "MATCH", "NOOP"
        elif destination.get("status") in ("THREE_WAY_MERGED", "MODE_ONLY_DRIFT", "GENERATED_FIELDS_UPDATED"):
            state, decision = "MATCH", "UPDATE"
        else:
            state, decision = "CONFLICT", "CONFLICT"
        decisions.append({
            "path": path, "status": state, "decision": decision,
            "source_sha256": source.get("actual_sha256"),
            "destination_sha256": destination.get("actual_sha256"),
            "before_sha256": destination.get("actual_sha256"),
            "after_sha256": source.get("actual_sha256") if decision == "ADD" else destination.get("planned_sha256") if decision == "UPDATE" else destination.get("actual_sha256") if decision in ("NOOP", "PRESERVE") else None,
            "source_mode": source.get("mode"),
            "before_mode": destination.get("mode"),
            "after_mode": (destination.get("planned_mode") or source.get("mode")) if decision in ("ADD", "UPDATE") else destination.get("mode"),
            "reason": source.get("code") or destination.get("code"),
        })

    known = {item["path"] for item in decisions}
    for conflict in plan.get("conflicts", []):
        path = conflict.get("path")
        if isinstance(path, str) and path and path not in known:
            decisions.append({
                "path": path, "status": "CONFLICT", "decision": "CONFLICT",
                "source_sha256": conflict.get("source_sha256"),
                "destination_sha256": conflict.get("destination_sha256"),
                "before_sha256": conflict.get("destination_sha256"),
                "after_sha256": None, "reason": conflict.get("reason"),
            })
            known.add(path)
    for path in plan.get("preserved_destination_paths", []):
        if path not in known:
            decisions.append({
                "path": path, "status": "MATCH", "decision": "PRESERVE",
                "source_sha256": None, "destination_sha256": None,
                "before_sha256": None, "after_sha256": None,
                "reason": "NOT_BOOTSTRAP_MANAGED",
            })
    agents = plan.get("agents_integration")
    if isinstance(agents, dict) and agents.get("path") == "AGENTS.md":
        action = agents.get("action")
        decisions = [item for item in decisions if item["path"] != "AGENTS.md"]
        if action in ("create", "append", "replace", "noop"):
            decisions.append({
                "path": "AGENTS.md", "status": "MATCH",
                "decision": "ADD" if action == "create" else "NOOP" if action == "noop" else "UPDATE",
                "source_sha256": None,
                "destination_sha256": agents.get("before_sha256"),
                "before_sha256": agents.get("before_sha256"),
                "after_sha256": agents.get("expected_sha256") if action in ("create", "append", "replace") else agents.get("before_sha256"),
                "before_mode": agents.get("before_mode"),
                "after_mode": agents.get("after_mode"),
                "actual_chars": agents.get("actual_chars"),
                "limit": agents.get("limit"),
                "reason": "COMPACT_GATEWAY_POINTER_MIGRATION",
            })
        else:
            decisions.append({
                "path": "AGENTS.md", "status": "CONFLICT", "decision": "CONFLICT",
                "source_sha256": None, "destination_sha256": None,
                "before_sha256": None, "after_sha256": None,
                "reason": "AGENTS_GUIDANCE_CONFLICT",
            })
    decisions.sort(key=lambda item: item["path"])
    plan["file_decisions"] = decisions

    tool_identity, verifier = _tool_identity()
    report_fields = {key: value for key, value in plan.items() if key not in ("plan_id", "preview_report")}
    plan_id = verified_sha256(canonical_json_bytes({"plan": report_fields, "tool": tool_identity, "verifier": verifier}))
    counts = {
        "match": sum(item["status"] == "MATCH" for item in decisions),
        "conflict": sum(item["status"] == "CONFLICT" for item in decisions),
        "validation_error": sum(item.get("code") != "OPTIONAL_DEPENDENCY_MISSING" for item in plan.get("package_integrity_validation", {}).get("diagnostics", [])),
        "add": sum(item["decision"] == "ADD" for item in decisions),
        "noop": sum(item["decision"] == "NOOP" for item in decisions),
        "preserve": sum(item["decision"] == "PRESERVE" for item in decisions),
        "changed": sum(item.get("after_sha256") is not None and item.get("after_sha256") != item.get("before_sha256") for item in decisions),
    }
    plan["plan_id"] = plan_id
    plan["preview_report"] = {
        "report_version": 1,
        "plan_id": plan_id,
        "source_commit": plan.get("source_commit"),
        "destination_base_sha": plan.get("destination_base_sha"),
        "tool": tool_identity,
        "hash_verification": {
            "method": verifier["hash_method"],
            "verifier_version": HASH_VALIDATION_VERSION,
            "verifier_sha256": verifier["sha256"],
            "known_answer_test": verifier["known_answer_test"],
            "independent_implementations_agree": "PASS",
            "status": "PASS",
        },
        "counts": counts,
        "package_integrity": copy.deepcopy(plan.get("package_integrity_validation", {"status": "NOT_RUN", "diagnostics": []})),
        "file_changes": copy.deepcopy(decisions),
    }
    return plan
