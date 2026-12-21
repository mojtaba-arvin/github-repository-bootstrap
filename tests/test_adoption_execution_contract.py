from __future__ import annotations

import base64
import copy
import hashlib
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption_apply import (  # noqa: E402
    _adopted_managed_path_entry,
    _destination_expected_author_login,
    _destination_expected_committer_login,
    _destination_issue_title,
    _manifest_action_for_plan_action,
    _validate_actor_commit_identity,
    _validate_destination_commit_identity,
    _verify_destination_author_email_binding,
    _verify_github_resolved_commit_identity,
)
from adoption_reconciliation import GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID  # noqa: E402
from adoption_contract import (  # noqa: E402
    build_apply_request,
    build_gateway_child_plan,
    build_preview_request,
    canonical_plan_document,
    classify_branch_inventory,
    combine_composite_plan,
    plan_digest,
    select_gateway_capability_base,
)


class AdoptionExecutionContractTests(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "status": "READY",
            "operations": [
                {"path": ".agents/skills/a/SKILL.md", "action": "create", "sha256": "a" * 64},
                {"path": ".agents/skills/b/SKILL.md", "action": "create", "sha256": "b" * 64},
            ],
            "source_verification": [
                {"path": ".agents/skills/a/SKILL.md", "status": "VERIFIED", "actual_sha256": "a" * 64},
                {"path": ".agents/skills/b/SKILL.md", "status": "VERIFIED", "actual_sha256": "b" * 64},
            ],
            "destination_verification": [
                {"path": ".agents/skills/a/SKILL.md", "status": "ABSENT", "actual_sha256": None},
                {"path": ".agents/skills/b/SKILL.md", "status": "ABSENT", "actual_sha256": None},
            ],
            "adopt_identical": [],
            "reconciliation_evidence": [],
            "gateway_child_validation": {"status": "READY", "mode": "BOOTSTRAP_CHILD", "source_commit": "3" * 40, "files": [{"path": ".github/agent-gateway.json", "owner": "externally-managed", "before_sha256": None, "after_sha256": "c" * 64}]},
            "agents_integration": {"status": "READY", "path": "AGENTS.md", "before_sha256": "d" * 64, "expected_sha256": "e" * 64, "before_mode": "100644", "after_mode": "100644", "owner": "repository-owned", "migration_id": "bootstrap-agents-pointer-v1", "actual_chars": 6473, "limit": 6500},
            "ownership": {"bootstrap_paths": [".github/agent-policy.json"], "gateway_paths": [".github/agent-gateway.json"], "bootstrap_owners": {".github/agent-policy.json": "bootstrap-managed"}, "gateway_owners": {".github/agent-gateway.json": "externally-managed"}, "overlaps": []},
            "preserved_destination_paths": ["README.md"],
            "conflicts": [],
            "summary": {"create": 2, "adopt_identical": 0, "conflicts": 0},
        }
        self.identity = {
            "target_repository": "example/legacy",
            "default_branch": "main",
            "destination_base_sha": "1" * 40,
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "2" * 40,
            "gateway_source": {
                "repository": "mojtaba-arvin/github-agent-gateway",
                "commit": "3" * 40,
                "repository_id": 1485549376, "app_id": 6081322, "visibility": "public", "version": "0.1.0-dev.9",
            },
            "profile": "standard-agent",
            "plan": self.plan,
        }

    def test_adopted_bootstrap_managed_path_preserves_reconciliation_metadata(self):
        reconciliation = {
            "version": 1,
            "migration_id": "legacy-agent-policy-v1",
            "base_source_path": "migration-bases/legacy-agent-policy-v1.json",
            "base_sha256": "f" * 64,
        }
        entry = {
            "owner": "bootstrap-managed",
            "sha256": "a" * 64,
            "source_path": ".github/agent-policy.json",
            "reconciliation": reconciliation,
        }
        adopted = _adopted_managed_path_entry(".github/agent-policy.json", entry)
        self.assertEqual(adopted["owner"], "bootstrap-managed")
        self.assertEqual(adopted["sha256"], "a" * 64)
        self.assertEqual(adopted["source_path"], ".github/agent-policy.json")
        self.assertEqual(adopted["reconciliation"], reconciliation)

    def test_adopted_owner_path_never_copies_source_digest(self):
        entry = {
            "owner": "repository-owned",
            "sha256": "a" * 64,
            "reconciliation": {
                "version": 1,
                "migration_id": "gateway-capabilities-v2",
                "base_source_path": "migration-bases/gateway-capabilities-v2.md",
                "base_sha256": "f" * 64,
            },
        }
        adopted = _adopted_managed_path_entry("docs/", entry)
        self.assertEqual(adopted["owner"], "repository-owned")
        self.assertNotIn("sha256", adopted)
        self.assertEqual(adopted["reconciliation"], entry["reconciliation"])

    def test_manifest_action_normalizes_reconciliation_to_replace(self):
        self.assertEqual(_manifest_action_for_plan_action("create"), "create")
        self.assertEqual(_manifest_action_for_plan_action("replace"), "replace")
        self.assertEqual(_manifest_action_for_plan_action("reconcile_three_way"), "replace")
        self.assertEqual(_manifest_action_for_plan_action("reconcile_mode"), "replace")
        with self.assertRaisesRegex(ValueError, "unsupported adoption plan action"):
            _manifest_action_for_plan_action("delete")

    def test_digest_is_stable_for_equivalent_json_key_order(self):
        first = canonical_plan_document(**self.identity)
        changed = copy.deepcopy(self.identity)
        changed["plan"]["summary"] = {
            "conflicts": 0, "adopt_identical": 0, "create": 2
        }
        second = canonical_plan_document(**changed)
        self.assertEqual(plan_digest(first), plan_digest(second))

    def test_digest_binds_gateway_source_commit_and_version(self):
        first = canonical_plan_document(**self.identity)
        changed = copy.deepcopy(self.identity)
        changed["gateway_source"]["commit"] = "4" * 40
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))
        changed = copy.deepcopy(self.identity)
        changed["plan"]["reconciliation_evidence"] = [{"path": "AGENTS.md", "kind": "THREE_WAY_MERGE", "version": 1}]
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))
        changed = copy.deepcopy(self.identity)
        changed["gateway_source"]["version"] = "0.1.0-dev.10"
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))
        changed = copy.deepcopy(self.identity)
        changed["plan"]["gateway_child_validation"]["files"][0]["before_sha256"] = "f" * 64
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))
        changed = copy.deepcopy(self.identity)
        changed["plan"]["agents_integration"]["expected_sha256"] = "9" * 64
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))
        changed = copy.deepcopy(self.identity)
        changed["plan"]["ownership"]["gateway_owners"][".github/agent-gateway.json"] = "repository-owned"
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))

    def test_composite_digest_binds_manifest_component_upgrade(self):
        first = canonical_plan_document(**self.identity)
        changed = copy.deepcopy(self.identity)
        changed["plan"]["manifest_update"] = {
            "path": "bootstrap-manifest.json",
            "owner": "bootstrap-manifest",
            "sha256": "a" * 64,
            "changed": True,
            "components": {"github-agent-gateway": {"version": "0.1.0-dev.16"}},
        }
        upgraded = canonical_plan_document(**changed)
        self.assertNotEqual(plan_digest(first), plan_digest(upgraded))
        changed["plan"]["manifest_update"]["sha256"] = "b" * 64
        self.assertNotEqual(plan_digest(upgraded), plan_digest(canonical_plan_document(**changed)))

    def test_digest_binds_target_source_base_and_plan(self):
        first = canonical_plan_document(**self.identity)
        changed = dict(self.identity)
        changed["destination_base_sha"] = "3" * 40
        second = canonical_plan_document(**changed)
        self.assertNotEqual(plan_digest(first), plan_digest(second))

    def test_operation_order_must_be_deterministic(self):
        changed = copy.deepcopy(self.identity)
        changed["plan"]["operations"].reverse()
        with self.assertRaisesRegex(ValueError, "sorted by path"):
            canonical_plan_document(**changed)

    def test_preview_request_is_read_only_and_minimal(self):
        request = build_preview_request("example/legacy", "2" * 40)
        self.assertEqual(request["operation"], "preview")
        self.assertNotIn("destination_base_sha", request["target"])
        self.assertNotIn("plan_digest", request)
        self.assertNotIn("idempotency_key", request)

    def test_requested_merge_outcome_is_bound_to_preview_and_plan_digest(self):
        preview = build_preview_request("example/legacy", "2" * 40, "merge_if_authorized")
        self.assertEqual(preview["requested_outcome"], "merge_if_authorized")
        first = canonical_plan_document(**self.identity)
        second = canonical_plan_document(**self.identity, requested_outcome="merge_if_authorized")
        self.assertNotEqual(plan_digest(first), plan_digest(second))

    def test_apply_defaults_to_pr_only_and_can_bind_explicit_merge_intent(self):
        request = build_apply_request(
            target_repository="example/legacy",
            destination_base_sha="1" * 40,
            source_commit="2" * 40,
            digest="a" * 64,
            idempotency_key="adoption-apply-0001",
            requested_outcome="merge_if_authorized",
        )
        self.assertEqual(request["requested_outcome"], "merge_if_authorized")

    def test_apply_request_binds_exact_preview_and_idempotency_key(self):
        request = build_apply_request(
            target_repository="example/legacy",
            destination_base_sha="1" * 40,
            source_commit="2" * 40,
            digest="a" * 64,
            idempotency_key="adoption-apply-0001",
        )
        self.assertEqual(request["operation"], "apply")
        self.assertEqual(request["target"]["destination_base_sha"], "1" * 40)
        self.assertEqual(request["plan_digest"], "a" * 64)
        self.assertEqual(request["idempotency_key"], "adoption-apply-0001")

    def test_composite_plan_merges_disjoint_bootstrap_and_gateway_paths(self):
        bootstrap = copy.deepcopy(self.plan)
        gateway = copy.deepcopy(self.plan)
        gateway["operations"] = [{
            "path": ".github/agent-gateway.json",
            "action": "create",
            "sha256": "c" * 64,
        }]
        gateway["preserved_destination_paths"] = []
        gateway["adopt_identical"] = []
        gateway["conflicts"] = []
        gateway["gateway_child_validation"] = {"status": "READY", "mode": "BOOTSTRAP_CHILD", "files": [{"path": ".github/agent-gateway.json"}]}
        gateway["source_verification"] = [{
            "path": ".github/agent-gateway.json",
            "status": "VERIFIED",
            "actual_sha256": "c" * 64,
        }]
        gateway["reconciliation_evidence"] = [{
            "path": ".github/agent-gateway.json", "kind": "MODE_ONLY_DRIFT", "version": 1,
            "before_sha256": "c" * 64, "after_sha256": "c" * 64,
            "before_mode": "100644", "after_mode": "100755", "owner": "gateway-managed",
            "migration_id": "mode-only-drift-v1", "reason": "mode correction",
        }]
        gateway["destination_verification"] = [{
            "path": ".github/agent-gateway.json",
            "status": "ABSENT",
            "actual_sha256": None,
        }]
        gateway["summary"] = {"create": 1, "adopt_identical": 0, "preserved": 0, "conflicts": 0}
        result = combine_composite_plan(bootstrap, gateway, destination_base_sha="d" * 40)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["destination_base_sha"], "d" * 40)
        self.assertEqual(
            [item["path"] for item in result["operations"]],
            [".agents/skills/a/SKILL.md", ".agents/skills/b/SKILL.md", ".github/agent-gateway.json"],
        )
        self.assertEqual(result["summary"]["create"], 3)
        self.assertEqual(result["reconciliation_evidence"][0]["kind"], "MODE_ONLY_DRIFT")
        self.assertEqual(result["gateway_child_validation"]["status"], "READY")
        self.assertEqual(result["ownership"]["overlaps"], [])

    def test_composite_plan_blocks_bootstrap_gateway_path_overlap(self):
        bootstrap = copy.deepcopy(self.plan)
        gateway = copy.deepcopy(self.plan)
        gateway["operations"] = [{
            "path": ".agents/skills/a/SKILL.md",
            "action": "create",
            "sha256": "c" * 64,
        }]
        gateway["preserved_destination_paths"] = []
        gateway["adopt_identical"] = []
        gateway["conflicts"] = []
        gateway["gateway_child_validation"] = {"status": "READY", "mode": "BOOTSTRAP_CHILD", "files": []}
        gateway["source_verification"] = []
        gateway["destination_verification"] = []
        result = combine_composite_plan(bootstrap, gateway, destination_base_sha="d" * 40)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["ownership"]["overlaps"], [".agents/skills/a/SKILL.md"])
        self.assertIn("BOOTSTRAP_GATEWAY_OWNERSHIP_OVERLAP", [item["reason"] for item in result["conflicts"]])


    def test_composite_plan_preserves_owner_managed_gateway_path(self):
        bootstrap = copy.deepcopy(self.plan)
        bootstrap["preserved_destination_paths"] = [".github/agent-capabilities.md"]
        gateway = copy.deepcopy(self.plan)
        gateway["operations"] = [
            {"path": ".github/agent-gateway.json", "action": "replace", "sha256": "c" * 64},
            {"path": ".github/agent-capabilities.md", "action": "replace", "sha256": "e" * 64},
        ]
        gateway["preserved_destination_paths"] = []
        gateway["adopt_identical"] = []
        gateway["conflicts"] = []
        gateway["gateway_child_validation"] = {
            "status": "READY",
            "mode": "BOOTSTRAP_CHILD",
            "files": [
                {"path": ".github/agent-gateway.json", "owner": "externally-managed"},
                {"path": ".github/agent-gateway-skill.json", "owner": "externally-managed"},
                {"path": ".github/agent-capabilities.md", "owner": "externally-managed"},
            ],
        }
        gateway["source_verification"] = []
        gateway["destination_verification"] = [{
            "path": ".github/agent-capabilities.md",
            "status": "THREE_WAY_MERGED",
            "expected_sha256": "e" * 64,
            "actual_sha256": "f" * 64,
            "mode": "100644",
        }]
        result = combine_composite_plan(
            bootstrap,
            gateway,
            destination_base_sha="d" * 40,
            destination_owners={
                ".github/agent-gateway.json": "externally-managed",
                ".github/agent-gateway-skill.json": "externally-managed",
                ".github/agent-capabilities.md": "owner-managed",
            },
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(
            [item["path"] for item in result["operations"]],
            [".agents/skills/a/SKILL.md", ".agents/skills/b/SKILL.md", ".github/agent-gateway.json"],
        )
        self.assertIn(".github/agent-capabilities.md", result["preserved_destination_paths"])
        self.assertEqual(result["ownership"]["gateway_owners"][".github/agent-capabilities.md"], "owner-managed")
        self.assertEqual(result["ownership"]["overlaps"], [])
        preserved = next(
            item for item in result["destination_verification"]
            if item["path"] == ".github/agent-capabilities.md"
        )
        self.assertEqual(preserved["status"], "PRESERVED_DESTINATION_OWNER")
        self.assertEqual(preserved["owner"], "owner-managed")

    def test_gateway_child_result_migrates_pinned_files_and_preserves_capability_customization(self):
        import base64
        import hashlib
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITIES_BASE_COMMIT, GATEWAY_CAPABILITIES_V1_BASE_COMMIT

        root = Path(__file__).resolve().parents[1]
        capability_base = (root / "migration-bases/gateway-capabilities-v1.md").read_bytes()
        capability_candidate = (root / "migration-bases/gateway-capabilities-rc1-8aaf71.md").read_bytes()
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "repository_id": 1485549376, "app_id": 6081322, "visibility": "public",
            "version": "0.1.0",
        }
        locator = json.dumps({
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": gateway_source["commit"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": gateway_source["version"],
        }).encode()
        lock = json.dumps({
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {"repository_config": ".github/agent-gateway.json", "repository_field": "gateway_repository", "ref_field": "gateway_ref", "path": "skills/github-agent-gateway/SKILL.md", "version_file": "VERSION", "ref": gateway_source["commit"]},
            "version": gateway_source["version"],
        }).encode()
        raw = {
            ".github/agent-gateway.json": ("templates/target-agent-gateway.json", locator),
            ".github/agent-gateway-skill.json": ("templates/target-agent-skill.json", lock),
            ".github/agent-capabilities.md": ("templates/agent-capabilities.md", capability_candidate),
        }
        files = [{
            "path": path, "source_path": source_path, "owner": "externally-managed",
            "mode": "100644", "sha256": hashlib.sha256(content).hexdigest(),
            "content_base64": base64.b64encode(content).decode("ascii"),
        } for path, (source_path, content) in raw.items()]
        child = {
            "schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY",
            "source_qualification": {"status": "VERIFIED", "repository": gateway_source["repository"],
                "commit": gateway_source["commit"], "repository_id": gateway_source["repository_id"],
                "app_id": gateway_source["app_id"], "visibility": gateway_source["visibility"], "version": gateway_source["version"]},
            "qualification": {
                "qualified": True, "status": "GATEWAY_INSTANCE_QUALIFIED",
                "gateway": {"repository_id": gateway_source["repository_id"], "repository": gateway_source["repository"], "visibility": gateway_source["visibility"], "ref": gateway_source["commit"], "skill_version": gateway_source["version"]},
                "target": {"repository_id": 12345, "repository": "example/legacy", "visibility": "public"},
                "installation": {"verified": True, "app_id": gateway_source["app_id"], "installation_id": 98765, "permissions": {"contents": "read"}},
                "required_permissions": {"contents": "read"},
            },
            "execution": {"creates_issue": False, "creates_branch": False, "creates_commit": False, "creates_pull_request": False, "starts_workflow": False, "merges": False},
            "target_scope": {"status": "VERIFIED", "repository": "example/legacy", "repository_id": 12345, "visibility": "public", "installation_id": 98765, "destination_base_sha": "1" * 40},
            "target": {"repository": "example/legacy", "repository_id": 12345, "visibility": "public", "default_branch": "main", "destination_base_sha": "1" * 40},
            "source": gateway_source, "files": files,
        }
        old_locator = dict(json.loads(locator))
        old_locator["gateway_ref"] = GATEWAY_CAPABILITIES_V1_BASE_COMMIT
        old_locator["gateway_skill_version"] = "0.1.0-dev.7"
        old_lock = json.loads(lock)
        old_lock["source"]["ref"] = GATEWAY_CAPABILITIES_V1_BASE_COMMIT
        old_lock["version"] = "0.1.0-dev.7"
        existing_capabilities = capability_base + b"\n\nKeep this project-specific text.\n"
        destination_files = {
            ".github/agent-gateway.json": json.dumps(old_locator).encode(),
            ".github/agent-gateway-skill.json": json.dumps(old_lock).encode(),
            ".github/agent-capabilities.md": existing_capabilities,
        }
        destination_modes = {path: "100644" for path in destination_files}
        plan = build_gateway_child_plan(
            child_result=child, target_repository="example/legacy", default_branch="main",
            destination_base_sha="1" * 40, gateway_source=gateway_source,
            destination_files=destination_files, destination_modes=destination_modes,
            capability_base=capability_base, capability_base_commit=GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
        )
        self.assertEqual(plan["status"], "READY")

        # The Gateway repository-root self-document is never a valid consumer source.
        selfdoc_child = copy.deepcopy(child)
        selfdoc_capability = next(
            item for item in selfdoc_child["files"]
            if item["path"] == ".github/agent-capabilities.md"
        )
        selfdoc_capability["source_path"] = ".github/agent-capabilities.md"
        with self.assertRaisesRegex(ValueError, "source path differs"):
            build_gateway_child_plan(
                child_result=selfdoc_child, target_repository="example/legacy", default_branch="main",
                destination_base_sha="1" * 40, gateway_source=gateway_source,
                destination_files=destination_files, destination_modes=destination_modes,
                capability_base=capability_base, capability_base_commit=GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
            )

        invalid_manifest_child = copy.deepcopy(child)
        invalid_manifest_capability = next(
            item for item in invalid_manifest_child["files"]
            if item["path"] == ".github/agent-capabilities.md"
        )
        invalid_manifest_capability["source_path"] = "templates/unrelated-capabilities.md"
        with self.assertRaisesRegex(ValueError, "source path differs"):
            build_gateway_child_plan(
                child_result=invalid_manifest_child, target_repository="example/legacy", default_branch="main",
                destination_base_sha="1" * 40, gateway_source=gateway_source,
                destination_files=destination_files, destination_modes=destination_modes,
                capability_base=capability_base, capability_base_commit=GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
            )

        self.assertEqual(len(plan["operations"]), 3)
        cap_operation = next(item for item in plan["operations"] if item["path"] == ".github/agent-capabilities.md")
        merged = base64.b64decode(cap_operation["content_base64"])
        self.assertIn(b"Keep this project-specific text.", merged)
        self.assertIn(b"## Required operation routing", merged)
        self.assertEqual(plan["gateway_child_validation"]["mode"], "BOOTSTRAP_CHILD")
        self.assertEqual(plan["gateway_child_validation"]["capability_base_commit"], GATEWAY_CAPABILITIES_V1_BASE_COMMIT)
        self.assertIn("gateway-generated-pin-update-v1", [item["migration_id"] for item in plan["reconciliation_evidence"]])

        protected_plan = build_gateway_child_plan(
            child_result=child, target_repository="example/legacy", default_branch="main",
            destination_base_sha="1" * 40, gateway_source=gateway_source,
            destination_files=destination_files, destination_modes=destination_modes,
            capability_base=capability_base, capability_base_commit=GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
            destination_owners={".github/agent-capabilities.md": "owner-managed"},
        )
        self.assertEqual(protected_plan["status"], "READY")
        self.assertNotIn(".github/agent-capabilities.md", [item["path"] for item in protected_plan["operations"]])
        self.assertIn(".github/agent-capabilities.md", protected_plan["preserved_destination_paths"])
        protected_evidence = next(
            item for item in protected_plan["destination_verification"]
            if item["path"] == ".github/agent-capabilities.md"
        )
        self.assertEqual(protected_evidence["status"], "PRESERVED_DESTINATION_OWNER")
        self.assertEqual(protected_evidence["actual_sha256"], digest(existing_capabilities))

        missing_protected_files = dict(destination_files)
        missing_protected_files.pop(".github/agent-capabilities.md")
        missing_protected = build_gateway_child_plan(
            child_result=child, target_repository="example/legacy", default_branch="main",
            destination_base_sha="1" * 40, gateway_source=gateway_source,
            destination_files=missing_protected_files,
            destination_modes={key: value for key, value in destination_modes.items() if key != ".github/agent-capabilities.md"},
            capability_base=capability_base, capability_base_commit=GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
            destination_owners={".github/agent-capabilities.md": "owner-managed"},
        )
        self.assertEqual(missing_protected["status"], "BLOCKED")
        self.assertIn(
            "PROTECTED_DESTINATION_PATH_NOT_REGULAR_FILE",
            [item["reason"] for item in missing_protected["conflicts"]],
        )

        # An adopter already at the exact current immutable pin is a read-only
        # no-op even when no historical migration base exists for that ref.
        current_locator = json.loads(locator)
        current_lock = json.loads(lock)
        for serialized_locator, serialized_lock in (
            (locator, lock),
            (json.dumps(current_locator, indent=2).encode(), json.dumps(current_lock, indent=4).encode()),
        ):
            current_destination = {
                ".github/agent-gateway.json": serialized_locator,
                ".github/agent-gateway-skill.json": serialized_lock,
                ".github/agent-capabilities.md": capability_candidate,
            }
            current_plan = build_gateway_child_plan(
                child_result=child, target_repository="example/legacy", default_branch="main",
                destination_base_sha="1" * 40, gateway_source=gateway_source,
                destination_files=current_destination,
                destination_modes={path: "100644" for path in current_destination},
                capability_base=None, capability_base_commit=None,
            )
            self.assertEqual(current_plan["status"], "READY")
            self.assertEqual(current_plan["operations"], [])
            expected_status = (
                "VERIFIED_IDENTICAL" if serialized_locator == locator and serialized_lock == lock
                else "CURRENT_PIN_PRESERVED"
            )
            expected_preserved = set() if expected_status == "VERIFIED_IDENTICAL" else {
                ".github/agent-gateway.json", ".github/agent-gateway-skill.json",
            }
            self.assertEqual(set(current_plan["preserved_destination_paths"]), expected_preserved)
            for path in (".github/agent-gateway.json", ".github/agent-gateway-skill.json"):
                evidence = next(item for item in current_plan["destination_verification"] if item["path"] == path)
                self.assertEqual(evidence["status"], expected_status)
                self.assertEqual(evidence["actual_sha256"], evidence.get("planned_sha256", evidence["actual_sha256"]))

        mismatched_lock = json.loads(lock)
        mismatched_lock["source"]["ref"] = "0" * 40
        mismatch_destination = {
            ".github/agent-gateway.json": locator,
            ".github/agent-gateway-skill.json": json.dumps(mismatched_lock).encode(),
            ".github/agent-capabilities.md": capability_candidate,
        }
        mismatch_plan = build_gateway_child_plan(
            child_result=child, target_repository="example/legacy", default_branch="main",
            destination_base_sha="1" * 40, gateway_source=gateway_source,
            destination_files=mismatch_destination,
            destination_modes={path: "100644" for path in mismatch_destination},
            capability_base=None, capability_base_commit=None,
        )
        self.assertEqual(mismatch_plan["status"], "BLOCKED")
        self.assertTrue(mismatch_plan["conflicts"])
        self.assertEqual(mismatch_plan["operations"], [])
        self.assertTrue({item["path"] for item in mismatch_plan["conflicts"]}.issubset({
            ".github/agent-gateway.json", ".github/agent-gateway-skill.json",
        }))

        customized_locator = json.loads(locator)
        customized_locator["operator_override"] = True
        customized_destination = {
            ".github/agent-gateway.json": json.dumps(customized_locator).encode(),
            ".github/agent-gateway-skill.json": lock,
            ".github/agent-capabilities.md": capability_candidate,
        }
        customized_plan = build_gateway_child_plan(
            child_result=child, target_repository="example/legacy", default_branch="main",
            destination_base_sha="1" * 40, gateway_source=gateway_source,
            destination_files=customized_destination,
            destination_modes={path: "100644" for path in customized_destination},
            capability_base=None, capability_base_commit=None,
        )
        self.assertEqual(customized_plan["status"], "BLOCKED")
        self.assertTrue(customized_plan["conflicts"])
        self.assertEqual(customized_plan["operations"], [])
        self.assertIn(".github/agent-gateway.json", {item["path"] for item in customized_plan["conflicts"]})


    def test_gateway_child_result_migrates_verified_rc5_skill_lock_generated_pins(self):
        import base64
        import hashlib
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES, GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID

        root = Path(__file__).resolve().parents[1]
        legacy_ref = "55ec64eb37f031fd6a5fc92a323f0931fbf69e80"
        metadata = GATEWAY_CAPABILITY_BASES[legacy_ref]
        capability_base = (root / metadata["source_path"]).read_bytes()
        capability_source = (root / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "3ea399043c2cddc7610c15ce75771ba18af09a49",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.2",
        }
        final_metadata = GATEWAY_CAPABILITY_BASES[gateway_source["commit"]]
        self.assertEqual(final_metadata["source_path"], "migration-bases/gateway-capabilities-rc5-55ec64.md")
        self.assertEqual(final_metadata["capability_catalog_path"], "templates/agent-capabilities.md")
        self.assertEqual(final_metadata["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")
        self.assertEqual(final_metadata["sha256"], "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58")
        self.assertEqual(hashlib.sha256(capability_source).hexdigest(), final_metadata["sha256"])
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": gateway_source["commit"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": gateway_source["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": gateway_source["commit"],
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": gateway_source["version"],
        }
        raw = {
            ".github/agent-gateway.json": ("templates/target-agent-gateway.json", json.dumps(locator).encode()),
            ".github/agent-gateway-skill.json": ("templates/target-agent-skill.json", json.dumps(lock).encode()),
            ".github/agent-capabilities.md": ("templates/agent-capabilities.md", capability_source),
        }
        files = [{
            "path": path, "source_path": source_path, "owner": "externally-managed",
            "mode": "100644", "sha256": hashlib.sha256(content).hexdigest(),
            "content_base64": base64.b64encode(content).decode("ascii"),
        } for path, (source_path, content) in raw.items()]
        child = {
            "schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY",
            "source_qualification": {
                "status": "VERIFIED", "repository": gateway_source["repository"],
                "commit": gateway_source["commit"], "repository_id": gateway_source["repository_id"],
                "app_id": gateway_source["app_id"], "visibility": gateway_source["visibility"],
                "version": gateway_source["version"],
            },
            "qualification": {
                "qualified": True, "status": "GATEWAY_INSTANCE_QUALIFIED",
                "gateway": {
                    "repository_id": gateway_source["repository_id"], "repository": gateway_source["repository"],
                    "visibility": gateway_source["visibility"], "ref": gateway_source["commit"],
                    "skill_version": gateway_source["version"],
                },
                "target": {"repository_id": 12345, "repository": "mojtaba-arvin/openstrategist", "visibility": "public"},
                "installation": {"verified": True, "app_id": gateway_source["app_id"],
                    "installation_id": 98765, "permissions": {"contents": "read"}},
                "required_permissions": {"contents": "read"},
            },
            "execution": {
                "creates_issue": False, "creates_branch": False, "creates_commit": False,
                "creates_pull_request": False, "starts_workflow": False, "merges": False,
            },
            "target_scope": {
                "status": "VERIFIED", "repository": "mojtaba-arvin/openstrategist",
                "repository_id": 12345, "visibility": "public", "installation_id": 98765,
                "destination_base_sha": "1" * 40,
            },
            "target": {
                "repository": "mojtaba-arvin/openstrategist", "repository_id": 12345,
                "visibility": "public", "default_branch": "main", "destination_base_sha": "1" * 40,
            },
            "source": gateway_source, "files": files,
        }
        old_locator = copy.deepcopy(locator)
        old_locator["gateway_ref"] = legacy_ref
        old_locator["gateway_skill_version"] = metadata["version"]
        old_lock = copy.deepcopy(lock)
        old_lock["source"]["ref"] = legacy_ref
        old_lock["version"] = metadata["version"]
        old_lock["source"].update({
            "skill_blob_sha": metadata["skill_blob_sha"],
            "capability_catalog_path": metadata["capability_catalog_path"],
            "capability_catalog_blob_sha": metadata["capability_catalog_blob_sha"],
        })
        destination_files = {
            ".github/agent-gateway.json": json.dumps(old_locator).encode(),
            ".github/agent-gateway-skill.json": json.dumps(old_lock).encode(),
            ".github/agent-capabilities.md": capability_base + b"\n\nKeep this project-specific text.\n",
        }
        destination_modes = {path: "100644" for path in destination_files}
        kwargs = {
            "child_result": child,
            "target_repository": "mojtaba-arvin/openstrategist",
            "default_branch": "main",
            "destination_base_sha": "1" * 40,
            "gateway_source": gateway_source,
            "destination_modes": destination_modes,
            "capability_base": capability_base,
            "capability_base_commit": legacy_ref,
        }
        plan = build_gateway_child_plan(**(kwargs | {"destination_files": destination_files}))
        self.assertEqual(plan["status"], "READY")
        self.assertEqual(plan["conflicts"], [])
        lock_operation = next(item for item in plan["operations"] if item["path"] == ".github/agent-gateway-skill.json")
        migrated_lock = json.loads(base64.b64decode(lock_operation["content_base64"]).decode())
        self.assertEqual(migrated_lock["source"]["ref"], gateway_source["commit"])
        self.assertNotIn("skill_blob_sha", migrated_lock["source"])
        self.assertNotIn("capability_catalog_path", migrated_lock["source"])
        self.assertNotIn("capability_catalog_blob_sha", migrated_lock["source"])
        lock_evidence = next(item for item in plan["reconciliation_evidence"] if item["path"] == ".github/agent-gateway-skill.json")
        self.assertEqual(lock_evidence["migration_id"], GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID)
        self.assertIn("registered RC5 source base", lock_evidence["reason"])

        mismatched_lock = copy.deepcopy(old_lock)
        mismatched_lock["source"]["skill_blob_sha"] = "0" * 40
        mismatched_files = dict(destination_files)
        mismatched_files[".github/agent-gateway-skill.json"] = json.dumps(mismatched_lock).encode()
        mismatched_plan = build_gateway_child_plan(**(kwargs | {"destination_files": mismatched_files}))
        self.assertEqual(mismatched_plan["status"], "BLOCKED")
        self.assertIn(".github/agent-gateway-skill.json", {item["path"] for item in mismatched_plan["conflicts"]})
        self.assertNotIn(".github/agent-gateway-skill.json", {item["path"] for item in mismatched_plan["operations"]})

        customized_lock = copy.deepcopy(old_lock)
        customized_lock["source"]["operator_note"] = "preserve this operator customization"
        customized_files = dict(destination_files)
        customized_files[".github/agent-gateway-skill.json"] = json.dumps(customized_lock).encode()
        customized_plan = build_gateway_child_plan(**(kwargs | {"destination_files": customized_files}))
        self.assertEqual(customized_plan["status"], "BLOCKED")
        self.assertIn(".github/agent-gateway-skill.json", {item["path"] for item in customized_plan["conflicts"]})


    def test_gateway_child_plan_migrates_mixed_rc5_pin_and_dev19_capability_document(self):
        import base64
        import hashlib
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        root = Path(__file__).resolve().parents[1]
        current_ref = "72b81a9ec8310aa73dbd326dd56f411b64bac384"
        previous_ref = "4e860a14efc0376661e05930d1394481d61162fd"
        current_metadata = GATEWAY_CAPABILITY_BASES[current_ref]
        previous_metadata = GATEWAY_CAPABILITY_BASES[previous_ref]
        capability_base = (root / previous_metadata["source_path"]).read_bytes()
        capability_source = (root / "migration-bases/gateway-capabilities-rc7-66a334.md").read_bytes()
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.0",
        }
        current_locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": current_ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": current_metadata["version"],
        }
        current_lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": current_ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": current_metadata["version"],
        }
        source_locator = dict(current_locator)
        source_locator["gateway_ref"] = gateway_source["commit"]
        source_locator["gateway_skill_version"] = gateway_source["version"]
        source_lock = copy.deepcopy(current_lock)
        source_lock["source"]["ref"] = gateway_source["commit"]
        source_lock["version"] = gateway_source["version"]
        raw = {
            ".github/agent-gateway.json": ("templates/target-agent-gateway.json", json.dumps(source_locator).encode()),
            ".github/agent-gateway-skill.json": ("templates/target-agent-skill.json", json.dumps(source_lock).encode()),
            ".github/agent-capabilities.md": ("templates/agent-capabilities.md", capability_source),
        }
        files = [{
            "path": path, "source_path": source_path, "owner": "externally-managed",
            "mode": "100644", "sha256": hashlib.sha256(content).hexdigest(),
            "content_base64": base64.b64encode(content).decode("ascii"),
        } for path, (source_path, content) in raw.items()]
        child = {
            "schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY",
            "source_qualification": {
                "status": "VERIFIED", "repository": gateway_source["repository"],
                "commit": gateway_source["commit"], "repository_id": gateway_source["repository_id"],
                "app_id": gateway_source["app_id"], "visibility": gateway_source["visibility"],
                "version": gateway_source["version"],
            },
            "qualification": {
                "qualified": True, "status": "GATEWAY_INSTANCE_QUALIFIED",
                "gateway": {
                    "repository_id": gateway_source["repository_id"], "repository": gateway_source["repository"],
                    "visibility": gateway_source["visibility"], "ref": gateway_source["commit"],
                    "skill_version": gateway_source["version"],
                },
                "target": {"repository_id": 12345, "repository": "mojtaba-arvin/agent-native", "visibility": "public"},
                "installation": {"verified": True, "app_id": gateway_source["app_id"],
                    "installation_id": 98765, "permissions": {"contents": "read"}},
                "required_permissions": {"contents": "read"},
            },
            "execution": {
                "creates_issue": False, "creates_branch": False, "creates_commit": False,
                "creates_pull_request": False, "starts_workflow": False, "merges": False,
            },
            "target_scope": {
                "status": "VERIFIED", "repository": "mojtaba-arvin/agent-native",
                "repository_id": 12345, "visibility": "public", "installation_id": 98765,
                "destination_base_sha": "1" * 40,
            },
            "target": {
                "repository": "mojtaba-arvin/agent-native", "repository_id": 12345,
                "visibility": "public", "default_branch": "main", "destination_base_sha": "1" * 40,
            },
            "source": gateway_source, "files": files,
        }
        destination_files = {
            ".github/agent-gateway.json": json.dumps(current_locator).encode(),
            ".github/agent-gateway-skill.json": json.dumps(current_lock).encode(),
            ".github/agent-capabilities.md": capability_base,
        }
        plan = build_gateway_child_plan(
            child_result=child, target_repository="mojtaba-arvin/agent-native",
            default_branch="main", destination_base_sha="1" * 40,
            gateway_source=gateway_source, destination_files=destination_files,
            destination_modes={path: "100644" for path in destination_files},
            capability_base=capability_base, capability_base_commit=previous_ref,
        )
        self.assertEqual(plan["status"], "READY")
        self.assertEqual(plan["conflicts"], [])
        self.assertEqual(plan["gateway_child_validation"]["capability_base_commit"], previous_ref)
        self.assertEqual(plan["gateway_child_validation"]["pin_base_commit"], current_ref)
        self.assertEqual({item["path"] for item in plan["operations"]}, set(destination_files))
        locator_operation = next(item for item in plan["operations"] if item["path"] == ".github/agent-gateway.json")
        lock_operation = next(item for item in plan["operations"] if item["path"] == ".github/agent-gateway-skill.json")
        migrated_locator = json.loads(base64.b64decode(locator_operation["content_base64"]).decode())
        migrated_lock = json.loads(base64.b64decode(lock_operation["content_base64"]).decode())
        self.assertEqual(migrated_locator["gateway_ref"], gateway_source["commit"])
        self.assertEqual(migrated_lock["source"]["ref"], gateway_source["commit"])
        self.assertEqual(migrated_lock["version"], gateway_source["version"])
        pin_evidence = [item for item in plan["reconciliation_evidence"] if item["path"] in {
            ".github/agent-gateway.json", ".github/agent-gateway-skill.json",
        }]
        self.assertEqual({item["base_source_commit"] for item in pin_evidence}, {current_ref})
        capability_evidence = next(item for item in plan["reconciliation_evidence"] if item["path"] == ".github/agent-capabilities.md")
        self.assertEqual(capability_evidence["base_source_commit"], previous_ref)


    def test_gateway_child_result_rejects_stale_target_and_unverified_file_digest(self):
        import base64
        import hashlib
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITIES_BASE_COMMIT

        root = Path(__file__).resolve().parents[1]
        capability_base = (root / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        capability_source = (root / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        gateway_source = {"repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba", "repository_id": 1485549376,
            "app_id": 6081322, "visibility": "public", "version": "0.1.0"}
        contents = {
            ".github/agent-gateway.json": json.dumps({"schema_version": 1, "gateway_repository": gateway_source["repository"], "gateway_ref": gateway_source["commit"], "gateway_repository_id": gateway_source["repository_id"], "gateway_app_id": gateway_source["app_id"], "gateway_visibility": gateway_source["visibility"], "gateway_skill_version": gateway_source["version"]}).encode(),
            ".github/agent-gateway-skill.json": json.dumps({"schema_version": 1, "document_type": "gateway_agent_skill_lock", "skill": "github-agent-gateway", "source": {"repository_config": ".github/agent-gateway.json", "repository_field": "gateway_repository", "ref_field": "gateway_ref", "path": "skills/github-agent-gateway/SKILL.md", "version_file": "VERSION", "ref": gateway_source["commit"]}, "version": gateway_source["version"]}).encode(),
            ".github/agent-capabilities.md": capability_source,
        }
        sources = {
            ".github/agent-gateway.json": "templates/target-agent-gateway.json",
            ".github/agent-gateway-skill.json": "templates/target-agent-skill.json",
            ".github/agent-capabilities.md": "templates/agent-capabilities.md",
        }
        files = [{"path": p, "source_path": sources[p], "owner": "externally-managed", "mode": "100644",
            "sha256": hashlib.sha256(v).hexdigest(), "content_base64": base64.b64encode(v).decode("ascii")}
            for p, v in contents.items()]
        child = {"schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY",
            "source_qualification": {"status": "VERIFIED", "repository": gateway_source["repository"],
                "commit": gateway_source["commit"], "repository_id": gateway_source["repository_id"],
                "app_id": gateway_source["app_id"], "visibility": gateway_source["visibility"], "version": gateway_source["version"]},
            "qualification": {
                "qualified": True, "status": "GATEWAY_INSTANCE_QUALIFIED",
                "gateway": {"repository_id": gateway_source["repository_id"], "repository": gateway_source["repository"], "visibility": gateway_source["visibility"], "ref": gateway_source["commit"], "skill_version": gateway_source["version"]},
                "target": {"repository_id": 12345, "repository": "example/legacy", "visibility": "public"},
                "installation": {"verified": True, "app_id": gateway_source["app_id"], "installation_id": 98765, "permissions": {"contents": "read"}},
                "required_permissions": {"contents": "read"},
            },
            "execution": {"creates_issue": False, "creates_branch": False, "creates_commit": False, "creates_pull_request": False, "starts_workflow": False, "merges": False},
            "target_scope": {"status": "VERIFIED", "repository": "example/legacy", "repository_id": 12345, "visibility": "public", "installation_id": 98765, "destination_base_sha": "1" * 40},
            "target": {"repository": "example/legacy", "repository_id": 12345, "visibility": "public", "default_branch": "main", "destination_base_sha": "1" * 40},
            "source": gateway_source, "files": files}
        kwargs = dict(child_result=child, target_repository="example/legacy", default_branch="main",
            destination_base_sha="1" * 40, gateway_source=gateway_source, destination_files={},
            destination_modes={}, capability_base=capability_base, capability_base_commit=GATEWAY_CAPABILITIES_BASE_COMMIT)
        stale = copy.deepcopy(child)
        stale["target_scope"]["destination_base_sha"] = "2" * 40
        with self.assertRaisesRegex(ValueError, "target scope"):
            build_gateway_child_plan(**(kwargs | {"child_result": stale}))
        corrupt = copy.deepcopy(child)
        corrupt["files"][0]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            build_gateway_child_plan(**(kwargs | {"child_result": corrupt}))
        missing_qualification = copy.deepcopy(child)
        missing_qualification.pop("qualification")
        with self.assertRaisesRegex(ValueError, "GH-022"):
            build_gateway_child_plan(**(kwargs | {"child_result": missing_qualification}))
        unsafe_execution = copy.deepcopy(child)
        unsafe_execution["execution"]["creates_commit"] = True
        with self.assertRaisesRegex(ValueError, "read-only"):
            build_gateway_child_plan(**(kwargs | {"child_result": unsafe_execution}))

        changed_source = copy.deepcopy(child)
        capability_file = next(item for item in changed_source["files"] if item["path"] == ".github/agent-capabilities.md")
        changed_bytes = base64.b64decode(capability_file["content_base64"]).replace(
            b"Required operation routing", b"Required operation routing!"
        )
        capability_file["content_base64"] = base64.b64encode(changed_bytes).decode("ascii")
        capability_file["sha256"] = hashlib.sha256(changed_bytes).hexdigest()
        with self.assertRaisesRegex(ValueError, "pinned immutable source snapshot"):
            build_gateway_child_plan(**(kwargs | {"child_result": changed_source}))

    def test_gateway_capability_base_is_selected_from_the_destination_lock(self):
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITIES_BASE_COMMIT, GATEWAY_CAPABILITIES_V1_BASE_COMMIT
        root = Path(__file__).resolve().parents[1]
        v1 = (root / "migration-bases/gateway-capabilities-v1.md").read_bytes()
        v2 = (root / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        gateway_source = {"repository": "mojtaba-arvin/github-agent-gateway",
            "commit": GATEWAY_CAPABILITIES_BASE_COMMIT, "repository_id": 1485549376,
            "app_id": 6081322, "visibility": "public", "version": "0.1.0-dev.9"}
        old_locator = {"schema_version": 1, "gateway_repository": gateway_source["repository"],
            "gateway_ref": GATEWAY_CAPABILITIES_V1_BASE_COMMIT, "gateway_repository_id": 1485549376,
            "gateway_app_id": 6081322, "gateway_visibility": "public", "gateway_skill_version": "0.1.0-dev.7"}
        old_lock = {"schema_version": 1, "document_type": "gateway_agent_skill_lock", "skill": "github-agent-gateway",
            "source": {"repository_config": ".github/agent-gateway.json", "repository_field": "gateway_repository",
                "ref_field": "gateway_ref", "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION", "ref": GATEWAY_CAPABILITIES_V1_BASE_COMMIT}, "version": "0.1.0-dev.7"}
        selected, commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={".github/agent-gateway.json": json.dumps(old_locator).encode(),
                ".github/agent-gateway-skill.json": json.dumps(old_lock).encode(),
                ".github/agent-capabilities.md": v1},
            capability_bases={GATEWAY_CAPABILITIES_V1_BASE_COMMIT: v1, GATEWAY_CAPABILITIES_BASE_COMMIT: v2},
        )
        self.assertEqual(selected, v1)
        self.assertEqual(commit, GATEWAY_CAPABILITIES_V1_BASE_COMMIT)

        # The exact three-field legacy locator is safe only when its immutable
        # ref, registered source version, and complete Skill lock agree.
        minimal_locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
        }
        minimal_lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": GATEWAY_CAPABILITIES_V1_BASE_COMMIT,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.1.0-dev.7",
        }
        minimal_destination = {
            ".github/agent-gateway.json": json.dumps(minimal_locator).encode(),
            ".github/agent-gateway-skill.json": json.dumps(minimal_lock).encode(),
            ".github/agent-capabilities.md": v1,
        }
        selected_legacy, commit_legacy = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=minimal_destination,
            capability_bases={
                GATEWAY_CAPABILITIES_V1_BASE_COMMIT: v1,
                GATEWAY_CAPABILITIES_BASE_COMMIT: v2,
            },
        )
        self.assertEqual(selected_legacy, v1)
        self.assertEqual(commit_legacy, GATEWAY_CAPABILITIES_V1_BASE_COMMIT)

        invalid_lock = dict(minimal_lock)
        invalid_lock["version"] = "0.1.0-dev.8"
        with self.assertRaisesRegex(ValueError, "locator and Skill lock disagree"):
            select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=minimal_destination | {
                    ".github/agent-gateway-skill.json": json.dumps(invalid_lock).encode()
                },
                capability_bases={
                    GATEWAY_CAPABILITIES_V1_BASE_COMMIT: v1,
                    GATEWAY_CAPABILITIES_BASE_COMMIT: v2,
                },
            )

        selected_current, commit_current = select_gateway_capability_base(
            gateway_source=gateway_source, destination_files={},
            capability_bases={GATEWAY_CAPABILITIES_V1_BASE_COMMIT: v1, GATEWAY_CAPABILITIES_BASE_COMMIT: v2},
        )
        self.assertEqual(selected_current, v2)
        self.assertEqual(commit_current, GATEWAY_CAPABILITIES_BASE_COMMIT)

    def test_gateway_dev30_capability_base_is_selected_from_destination_lock(self):
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        root = Path(__file__).resolve().parents[1]
        commit = "c62ece165bd211888192e6f3bed0569536b40568"
        base = (root / "migration-bases/gateway-capabilities-dev30.md").read_bytes()
        template_base = (root / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        self.assertEqual(base, template_base)
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "02f80f6c40089e7689b4e470c49b1b3289a13084",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.0-dev.24",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": "public",
            "gateway_ref": commit,
            "gateway_skill_version": "0.1.0-dev.30",
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": commit,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.1.0-dev.30",
        }
        selected, selected_commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-gateway.json": json.dumps(locator).encode(),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                ".github/agent-capabilities.md": base,
            },
            capability_bases={commit: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_commit, commit)
        self.assertEqual(GATEWAY_CAPABILITY_BASES[commit]["sha256"], __import__("hashlib").sha256(base).hexdigest())
        self.assertEqual(GATEWAY_CAPABILITY_BASES[commit]["version"], "0.1.0-dev.30")

    def test_gateway_dev19_capability_base_is_selected_from_destination_lock(self):
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        root = Path(__file__).resolve().parents[1]
        commit = "4e860a14efc0376661e05930d1394481d61162fd"
        base = (root / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        entry = GATEWAY_CAPABILITY_BASES[commit]
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.19")
        self.assertEqual(entry["sha256"], __import__("hashlib").sha256(base).hexdigest())

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.0",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": "public",
            "gateway_ref": commit,
            "gateway_skill_version": "0.1.0-dev.19",
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": commit,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.1.0-dev.19",
        }
        selected, selected_commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-gateway.json": json.dumps(locator).encode(),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                ".github/agent-capabilities.md": base,
            },
            capability_bases={commit: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_commit, commit)

    def test_stale_gateway_lock_resolves_unique_immutable_capability_base_by_exact_bytes(self):
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        root = Path(__file__).resolve().parents[1]
        base_commit = "c62ece165bd211888192e6f3bed0569536b40568"
        stale_commit = "a" * 40
        base = (root / "migration-bases/gateway-capabilities-dev30.md").read_bytes()
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "9fa3901e16c99b66569ca147c78c8c567ef2677c",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.0-dev.31",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": "public",
            "gateway_ref": stale_commit,
            "gateway_skill_version": "0.1.0-dev.24",
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": stale_commit,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.1.0-dev.24",
        }
        selected, selected_commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-gateway.json": json.dumps(locator).encode(),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                ".github/agent-capabilities.md": base,
            },
            capability_bases={base_commit: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_commit, base_commit)
        self.assertEqual(GATEWAY_CAPABILITY_BASES[base_commit]["sha256"], __import__("hashlib").sha256(base).hexdigest())

    def test_stale_gateway_lock_does_not_infer_from_nonmatching_capability_content(self):
        import json

        stale_commit = "b" * 40
        base_commit = "c62ece165bd211888192e6f3bed0569536b40568"
        base = (Path(__file__).resolve().parents[1] / "migration-bases/gateway-capabilities-dev30.md").read_bytes()
        locator = {
            "schema_version": 1, "gateway_repository": "mojtaba-arvin/github-agent-gateway",
            "gateway_repository_id": 1485549376, "gateway_app_id": 6081322,
            "gateway_visibility": "public", "gateway_ref": stale_commit,
            "gateway_skill_version": "0.1.0-dev.24",
        }
        lock = {
            "schema_version": 1, "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway", "version": "0.1.0-dev.24",
            "source": {"repository_config": ".github/agent-gateway.json", "repository_field": "gateway_repository",
                "ref_field": "gateway_ref", "ref": stale_commit, "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION"},
        }
        with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_UNKNOWN"):
            select_gateway_capability_base(
                gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "9fa3901e16c99b66569ca147c78c8c567ef2677c",
                    "repository_id": 1485549376, "app_id": 6081322, "visibility": "public", "version": "0.1.0-dev.31"},
                destination_files={".github/agent-gateway.json": json.dumps(locator).encode(),
                    ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                    ".github/agent-capabilities.md": base + b"unreviewed drift\n"},
                capability_bases={base_commit: base},
            )

    def test_stale_gateway_lock_rejects_ambiguous_content_addressed_bases(self):
        import json
        from unittest.mock import patch
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        base_commit = "c62ece165bd211888192e6f3bed0569536b40568"
        alias_commit = "a" * 40
        stale_commit = "c" * 40
        base = (Path(__file__).resolve().parents[1] / "migration-bases/gateway-capabilities-dev30.md").read_bytes()
        locator = {
            "schema_version": 1, "gateway_repository": "mojtaba-arvin/github-agent-gateway",
            "gateway_repository_id": 1485549376, "gateway_app_id": 6081322,
            "gateway_visibility": "public", "gateway_ref": stale_commit,
            "gateway_skill_version": "0.1.0-dev.24",
        }
        lock = {
            "schema_version": 1, "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway", "version": "0.1.0-dev.24",
            "source": {"repository_config": ".github/agent-gateway.json", "repository_field": "gateway_repository",
                "ref_field": "gateway_ref", "ref": stale_commit, "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION"},
        }
        alias = {
            "sha256": GATEWAY_CAPABILITY_BASES[base_commit]["sha256"],
            "migration_id": GATEWAY_CAPABILITY_BASES[base_commit]["migration_id"],
        }
        with patch.dict(GATEWAY_CAPABILITY_BASES, {alias_commit: alias}):
            selected, selected_commit = select_gateway_capability_base(
                gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "9fa3901e16c99b66569ca147c78c8c567ef2677c",
                    "repository_id": 1485549376, "app_id": 6081322, "visibility": "public", "version": "0.1.0-dev.31"},
                destination_files={".github/agent-gateway.json": json.dumps(locator).encode(),
                    ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                    ".github/agent-capabilities.md": base},
                capability_bases={base_commit: base, alias_commit: base},
            )
            self.assertEqual(selected, base)
            self.assertEqual(selected_commit, min(base_commit, alias_commit))

        # Exact byte matches are still rejected when registered aliases assign
        # incompatible migration semantics to the same content.
        incompatible_alias = {
            "sha256": GATEWAY_CAPABILITY_BASES[base_commit]["sha256"],
            "migration_id": "gateway-capabilities-v1",
        }
        with patch.dict(GATEWAY_CAPABILITY_BASES, {alias_commit: incompatible_alias}):
            with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_AMBIGUOUS"):
                select_gateway_capability_base(
                    gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "9fa3901e16c99b66569ca147c78c8c567ef2677c",
                        "repository_id": 1485549376, "app_id": 6081322, "visibility": "public", "version": "0.1.0-dev.31"},
                    destination_files={".github/agent-gateway.json": json.dumps(locator).encode(),
                        ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                        ".github/agent-capabilities.md": base},
                    capability_bases={base_commit: base, alias_commit: base},
                )

    def test_branch_inventory_classifies_lifecycle_without_numeric_limits(self):
        result = classify_branch_inventory(
            branches=["main", "old/a", "old/b", "old/c", "active/d", "active/e"],
            open_pr_heads=["active/d"],
            active_workflow_heads=["active/e"],
            documented_checkpoints=[],
            inventory_complete=True,
        )
        self.assertEqual(result["raw_branch_count"], 5)
        self.assertEqual(result["active_count"], 2)
        self.assertEqual(result["historical"], ["old/a", "old/b", "old/c"])
        self.assertEqual(result["inventory_status"], "COMPLETE")
        self.assertNotIn("capacity", result)
        self.assertNotIn("active_limit", result)

    def test_incomplete_branch_inventory_preserves_unresolved_refs_without_capacity_blocker(self):
        result = classify_branch_inventory(
            branches=["main", "active/a", "unknown/b"],
            open_pr_heads=["active/a"],
            active_workflow_heads=[],
            documented_checkpoints=[],
            inventory_complete=False,
        )
        self.assertEqual(result["inventory_status"], "INCOMPLETE")
        self.assertEqual(result["unresolved"], ["unknown/b"])
        self.assertNotIn("capacity", result)

    def test_invalid_or_mutable_pins_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "source commit"):
            build_preview_request("example/legacy", "main")
        with self.assertRaisesRegex(ValueError, "destination base SHA"):
            build_apply_request(
                target_repository="example/legacy",
                destination_base_sha="main",
                source_commit="2" * 40,
                digest="a" * 64,
                idempotency_key="adoption-apply-0001",
            )


    def test_destination_issue_title_prefers_explicit_contributing_policy(self):
        agents = (
            "Issue titles: CONTRIBUTING.md.\n"
            "Commit subjects follow [docs/commit-message-policy.md](docs/commit-message-policy.md).\n"
        )
        contributing = (
            "## GitHub Issue title convention\n\n"
            "Use `<type>(<scope>): <short, clear description>` for every Issue title. "
            "The type must be one of `feat`, `fix`, `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `perf`, or `revert`; "
            "scope must be concise lowercase kebab-case.\n\n"
            "## Commit message policy\nCommit subjects use a separate policy.\n"
        )
        title = _destination_issue_title(
            agents, repository="owner/repo", target_tree={}, target_cache={}, contributing_text=contributing
        )
        self.assertEqual(title, "chore(bootstrap): adopt shared repository baseline")

    def test_malformed_explicit_contributing_issue_title_policy_fails_closed(self):
        agents = "Commit subjects follow [docs/commit-message-policy.md](docs/commit-message-policy.md).\n"
        contributing = (
            "## GitHub Issue title convention\n"
            "Use `<type>: <summary>` for every Issue title. "
            "The type must be one of `feat` and `fix`; scope must be concise lowercase kebab-case.\n"
        )
        with self.assertRaisesRegex(ValueError, "DESTINATION_ISSUE_TITLE_CONTRACT_UNSUPPORTED"):
            _destination_issue_title(
                agents, repository="owner/repo", target_tree={}, target_cache={}, contributing_text=contributing
            )

    def test_direct_agents_issue_title_contract_remains_supported(self):
        agents = "Issue titles use `<type>(<scope>): <description>`.\n"
        title = _destination_issue_title(
            agents, repository="owner/repo", target_tree={}, target_cache={}, contributing_text=""
        )
        self.assertEqual(title, "chore(bootstrap): adopt shared repository baseline")

    def test_actor_commit_identity_preserves_trusted_login_and_rejects_bots(self):
        identity = _validate_actor_commit_identity({
            "name": "Mojtaba Arvin",
            "email": "m.arvin@live.com",
            "login": "mojtaba-arvin",
        })
        self.assertEqual(identity, {
            "name": "Mojtaba Arvin",
            "email": "m.arvin@live.com",
            "login": "mojtaba-arvin",
        })
        with self.assertRaisesRegex(ValueError, "COMMIT_IDENTITY_LOGIN_INVALID"):
            _validate_actor_commit_identity({
                "name": "Mojtaba Arvin",
                "email": "m.arvin@live.com",
                "login": "github-actions[bot]",
            })

    def test_destination_commit_identity_supports_inline_and_name_email_fields(self):
        identity = {
            "name": "Mojtaba Arvin",
            "email": "m.arvin@live.com",
            "login": "mojtaba-arvin",
        }
        inline_policy = (
            "<!-- maintainer-directed-ai-work -->\n"
            "Use Git author \x60Mojtaba Arvin <m.arvin@live.com>\x60.\n"
            "This identity was checked against the authenticated GitHub profile "
            "(\x60mojtaba-arvin\x60, matching name and email).\n"
        )
        fields_policy = (
            "<!-- maintainer-directed-ai-work -->\n"
            "- Name: \x60Mojtaba Arvin\x60\n"
            "- Email: \x60m.arvin@live.com\x60\n"
        )
        self.assertEqual(_validate_destination_commit_identity(identity, inline_policy), identity)
        self.assertEqual(_validate_destination_commit_identity(identity, fields_policy), identity)
        self.assertEqual(_destination_expected_author_login(inline_policy, identity), "mojtaba-arvin")
        self.assertEqual(_destination_expected_author_login(fields_policy, identity), "mojtaba-arvin")

    def test_destination_commit_identity_fails_closed_on_mismatch_or_missing_login(self):
        policy = (
            "<!-- maintainer-directed-ai-work -->\n"
            "Use Git author \x60Mojtaba Arvin <m.arvin@live.com>\x60.\n"
        )
        wrong_email = {"name": "Mojtaba Arvin", "email": "wrong@example.com", "login": "mojtaba-arvin"}
        with self.assertRaisesRegex(ValueError, "DESTINATION_COMMIT_IDENTITY_MISMATCH"):
            _validate_destination_commit_identity(wrong_email, policy)
        missing_login = {"name": "Mojtaba Arvin", "email": "m.arvin@live.com"}
        with self.assertRaisesRegex(ValueError, "DESTINATION_COMMIT_IDENTITY_ACTOR_LOGIN_REQUIRED"):
            _validate_destination_commit_identity(missing_login, policy)

    def test_destination_author_email_binding_requires_github_resolved_history(self):
        identity = {"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"}
        response = {
            "repository": {
                "defaultBranchRef": {
                    "target": {
                        "history": {
                            "nodes": [{
                                "oid": "a" * 40,
                                "author": {
                                    "name": "Mojtaba Arvin",
                                    "email": "m.arvin@live.com",
                                    "user": {"login": "mojtaba-arvin"},
                                },
                                "committer": {
                                    "name": "GitHub",
                                    "email": "noreply@github.com",
                                    "user": {"login": "web-flow"},
                                },
                            }]
                        }
                    }
                }
            }
        }
        with patch("adoption_apply.graphql", return_value=response):
            evidence = _verify_destination_author_email_binding(
                "owner/repo", identity, "mojtaba-arvin"
            )
        self.assertEqual(evidence["author_commit_sha"], "a" * 40)

        response["repository"]["defaultBranchRef"]["target"]["history"]["nodes"][0]["author"]["user"]["login"] = "another-user"
        with patch("adoption_apply.graphql", return_value=response):
            with self.assertRaisesRegex(ValueError, "DESTINATION_COMMIT_IDENTITY_EMAIL_UNVERIFIED"):
                _verify_destination_author_email_binding("owner/repo", identity, "mojtaba-arvin")

    def test_commit_readback_checks_author_without_assuming_committer_identity(self):
        identity = {"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"}
        response = {
            "repository": {
                "object": {
                    "author": {
                        "name": "Mojtaba Arvin",
                        "email": "m.arvin@live.com",
                        "user": {"login": "mojtaba-arvin"},
                    },
                    "committer": {
                        "name": "GitHub",
                        "email": "noreply@github.com",
                        "user": {"login": "web-flow"},
                    },
                }
            }
        }
        with patch("adoption_apply.graphql", return_value=response):
            _verify_github_resolved_commit_identity(
                "owner/repo", "b" * 40, identity, "mojtaba-arvin"
            )
        with patch("adoption_apply.graphql", return_value=response):
            with self.assertRaisesRegex(ValueError, "GITHUB_COMMIT_COMMITTER_METADATA_IDENTITY_MISMATCH"):
                _verify_github_resolved_commit_identity(
                    "owner/repo", "b" * 40, identity, "mojtaba-arvin", "mojtaba-arvin"
                )

    def test_destination_committer_contract_is_checked_only_when_explicit(self):
        identity = {"name": "Mojtaba Arvin", "email": "m.arvin@live.com", "login": "mojtaba-arvin"}
        author_only = "<!-- maintainer-directed-ai-work -->\nGit author \x60Mojtaba Arvin <m.arvin@live.com>\x60."
        self.assertIsNone(_destination_expected_committer_login(author_only, identity))
        author_and_committer = (
            author_only
            + "\nGit committer \x60Mojtaba Arvin <m.arvin@live.com>\x60."
            + "\nGitHub-resolved committer is \x60mojtaba-arvin\x60."
        )
        self.assertEqual(
            _destination_expected_committer_login(author_and_committer, identity),
            "mojtaba-arvin",
        )

    def test_existing_pr_binding_and_merge_evidence_are_part_of_canonical_digest(self):
        existing_pr = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption",
            "head_sha": "4" * 40,
            "base_branch": "develop",
            "destination_base_sha": "5" * 40,
            "merge_base_sha": "6" * 40,
            "base_is_ancestor": False,
            "merge_policy": {
                "allowed_merge_methods": ["squash", "rebase"],
                "required_linear_history": True,
                "applicable_ruleset_ids": [123, 456],
            },
            "pr_delta": [
                {"path": "AGENTS.md", "action": "merge_policy_move", "mode": "100644", "sha256": "7" * 64}
            ],
        }
        first = canonical_plan_document(**self.identity, existing_pr=existing_pr)
        changed = copy.deepcopy(existing_pr)
        changed["head_sha"] = "8" * 40
        self.assertNotEqual(
            plan_digest(first),
            plan_digest(canonical_plan_document(**self.identity, existing_pr=changed)),
        )
        changed = copy.deepcopy(existing_pr)
        changed["merge_base_sha"] = "9" * 40
        self.assertNotEqual(
            plan_digest(first),
            plan_digest(canonical_plan_document(**self.identity, existing_pr=changed)),
        )
        changed = copy.deepcopy(existing_pr)
        changed["pr_delta"][0]["sha256"] = "a" * 64
        self.assertNotEqual(
            plan_digest(first),
            plan_digest(canonical_plan_document(**self.identity, existing_pr=changed)),
        )
        changed = copy.deepcopy(existing_pr)
        changed["base_is_ancestor"] = True
        self.assertNotEqual(
            plan_digest(first),
            plan_digest(canonical_plan_document(**self.identity, existing_pr=changed)),
        )
        changed = copy.deepcopy(existing_pr)
        changed["merge_policy"]["required_linear_history"] = False
        self.assertNotEqual(
            plan_digest(first),
            plan_digest(canonical_plan_document(**self.identity, existing_pr=changed)),
        )
        changed = copy.deepcopy(existing_pr)
        changed["merge_policy"]["allowed_merge_methods"] = ["merge"]
        self.assertNotEqual(
            plan_digest(first),
            plan_digest(canonical_plan_document(**self.identity, existing_pr=changed)),
        )

    def test_existing_pr_binding_rejects_invalid_merge_policy_and_ancestry(self):
        existing_pr = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption",
            "head_sha": "4" * 40,
            "base_branch": "develop",
            "destination_base_sha": "5" * 40,
            "merge_base_sha": "6" * 40,
            "base_is_ancestor": False,
            "merge_policy": {
                "allowed_merge_methods": ["squash", "rebase"],
                "required_linear_history": True,
                "applicable_ruleset_ids": [123, 456],
            },
            "pr_delta": [],
        }
        invalid_cases = []
        invalid_ancestry = copy.deepcopy(existing_pr)
        invalid_ancestry["base_is_ancestor"] = "false"
        invalid_cases.append(invalid_ancestry)
        invalid_methods = copy.deepcopy(existing_pr)
        invalid_methods["merge_policy"]["allowed_merge_methods"] = ["squash", {}]
        invalid_cases.append(invalid_methods)
        duplicate_methods = copy.deepcopy(existing_pr)
        duplicate_methods["merge_policy"]["allowed_merge_methods"] = ["squash", "squash"]
        invalid_cases.append(duplicate_methods)
        invalid_rulesets = copy.deepcopy(existing_pr)
        invalid_rulesets["merge_policy"]["applicable_ruleset_ids"] = [123, {}]
        invalid_cases.append(invalid_rulesets)
        for candidate in invalid_cases:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                canonical_plan_document(**self.identity, existing_pr=candidate)




    def test_gateway_rc1_capability_base_is_selected_from_destination_lock(self):
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        root = Path(__file__).resolve().parents[1]
        commit = "8aaf71fd9bdbef1464c23f9057afc19cbfd6e281"
        base = (root / "migration-bases/gateway-capabilities-rc1-8aaf71.md").read_bytes()
        metadata = GATEWAY_CAPABILITY_BASES[commit]
        self.assertEqual(metadata["version"], "0.1.1-rc.1")
        self.assertEqual(metadata["sha256"], hashlib.sha256(base).hexdigest())
        self.assertEqual(metadata["skill_blob_sha"], "4d22631db96e7bffef8ec7e5cb10c30560e030a4")
        self.assertEqual(metadata["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")
        self.assertEqual(metadata["routing_document_source_path"], "migration-bases/gateway-routing-v0.1.0-86ae.md")
        routing_base = (root / metadata["routing_document_source_path"]).read_bytes()
        self.assertEqual(hashlib.sha256(routing_base).hexdigest(), metadata["routing_document_sha256"])
        self.assertEqual(metadata["routing_document_blob_sha"], "6e92c8592ef61228246d98d2040e377e5dd2db1c")

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.0",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": "public",
            "gateway_ref": commit,
            "gateway_skill_version": "0.1.1-rc.1",
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": commit,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.1.1-rc.1",
        }
        selected, selected_commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-gateway.json": json.dumps(locator).encode(),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                ".github/agent-capabilities.md": base + b"\n# destination-local guidance\n",
            },
            capability_bases={commit: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_commit, commit)

    def test_gateway_rc3_capability_base_is_selected_from_destination_lock(self):
        import json
        from adoption_reconciliation import GATEWAY_CAPABILITY_BASES

        root = Path(__file__).resolve().parents[1]
        commit = "ffb4ad06a19341c4f072181ba2191e0209228769"
        base = (root / "migration-bases/gateway-capabilities-rc2-875be.md").read_bytes()
        metadata = GATEWAY_CAPABILITY_BASES[commit]
        self.assertEqual(metadata["version"], "0.1.1-rc.3")
        self.assertEqual(metadata["sha256"], hashlib.sha256(base).hexdigest())
        self.assertEqual(metadata["skill_blob_sha"], "a0514cae514076e849711391f86855068751f2d1")
        self.assertEqual(metadata["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")
        self.assertEqual(metadata["routing_document_source_path"], "migration-bases/gateway-routing-rc2-875be.md")
        routing_base = (root / metadata["routing_document_source_path"]).read_bytes()
        self.assertEqual(hashlib.sha256(routing_base).hexdigest(), metadata["routing_document_sha256"])
        self.assertEqual(metadata["routing_document_blob_sha"], "15a4ff3dc494e0c0838f67dd2218ecf3ad892066")

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "ffb4ad06a19341c4f072181ba2191e0209228769",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "version": "0.1.1-rc.3",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": "public",
            "gateway_ref": commit,
            "gateway_skill_version": "0.1.1-rc.3",
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": commit,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.1.1-rc.3",
        }
        selected, selected_commit = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-gateway.json": json.dumps(locator).encode(),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode(),
                ".github/agent-capabilities.md": base + b"\n# destination-local guidance\n",
            },
            capability_bases={commit: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_commit, commit)

if __name__ == "__main__":
    unittest.main()
