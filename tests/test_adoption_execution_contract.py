from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption_contract import (  # noqa: E402
    build_apply_request,
    build_preview_request,
    canonical_plan_document,
    classify_branch_inventory,
    combine_composite_plan,
    plan_digest,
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
            "gateway_child_validation": {"status": "READY", "source_commit": "3" * 40},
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
                "version": "0.1.0-dev.9",
            },
            "profile": "standard-agent",
            "plan": self.plan,
        }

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
        changed["gateway_source"]["version"] = "0.1.0-dev.9"
        self.assertNotEqual(plan_digest(first), plan_digest(canonical_plan_document(**changed)))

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
        result = combine_composite_plan(bootstrap, gateway)
        self.assertEqual(result["status"], "READY")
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
        gateway["source_verification"] = []
        gateway["destination_verification"] = []
        result = combine_composite_plan(bootstrap, gateway)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["ownership"]["overlaps"], [".agents/skills/a/SKILL.md"])
        self.assertIn("BOOTSTRAP_GATEWAY_OWNERSHIP_OVERLAP", [item["reason"] for item in result["conflicts"]])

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


if __name__ == "__main__":
    unittest.main()
