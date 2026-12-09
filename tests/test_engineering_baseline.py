from __future__ import annotations

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / "policies" / "engineering-baseline" / "v1"


class EngineeringBaselinePackageTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads((POLICY_DIR / "engineering-policy.json").read_text(encoding="utf-8"))
        self.schema = json.loads((POLICY_DIR / "engineering-policy.schema.json").read_text(encoding="utf-8"))
        self.standard = (POLICY_DIR / "STANDARD.md").read_text(encoding="utf-8")
        self.issue_policy = (POLICY_DIR / "ISSUE-LIFECYCLE.md").read_text(encoding="utf-8")

    def test_policy_matches_versioned_schema_contract(self):
        self.assertEqual(self.policy["schema_version"], 1)
        self.assertEqual(self.policy["policy_id"], "engineering-baseline")
        self.assertRegex(self.policy["policy_version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(self.schema["properties"]["schema_version"]["const"], 1)
        self.assertEqual(self.schema["properties"]["dataset_readiness"]["properties"]["merge_gate"]["const"], False)
        self.assertEqual(self.schema["properties"]["inheritance"]["properties"]["private_tooling_dependency"]["const"], False)
        self.assertFalse(self.schema["additionalProperties"])

    def test_dataset_readiness_is_advisory_and_disabled_by_default(self):
        readiness = self.policy["dataset_readiness"]
        self.assertFalse(readiness["enabled"])
        self.assertFalse(readiness["merge_gate"])
        self.assertTrue(readiness["commercial_export_requires_explicit_authorization"])
        self.assertIn("must not be a required check", self.standard)

    def test_provenance_privacy_and_commercial_rights_are_separate(self):
        security = self.policy["security_and_licensing"]
        self.assertTrue(security["exclude_secrets_by_default"])
        self.assertTrue(security["exclude_personal_and_customer_data_by_default"])
        self.assertTrue(security["require_rights_review_for_third_party_contributions"])
        self.assertTrue(security["public_visibility_is_not_commercial_training_authorization"])
        self.assertIn("explicit rights-holder authorization", self.standard)

    def test_policy_preserves_stronger_controls_and_has_no_private_dependency(self):
        inheritance = self.policy["inheritance"]
        self.assertTrue(inheritance["preserve_stronger_target_controls"])
        self.assertTrue(inheritance["conflicts_fail_closed"])
        self.assertFalse(inheritance["private_tooling_dependency"])
        self.assertIn("never overwrite repository-owned files", self.standard.lower())

    def test_traceability_requires_exact_head_evidence(self):
        evidence = self.policy["evidence"]
        self.assertTrue(evidence["preserve_requirement_to_pr_to_commit_traceability"])
        self.assertTrue(evidence["ci_evidence_must_match_exact_head_sha"])
        self.assertTrue(evidence["never_infer_external_acceptance_from_merge"])

    def test_issue_lifecycle_policy_is_public_and_covers_all_primary_classes(self):
        for work_class in (
            "CORE_IMPLEMENTATION",
            "AGENT_SOLVABLE_INVESTIGATION",
            "AUTOMATED_ACCEPTANCE",
            "OWNER_ONLY_ACTION",
            "THIRD_PARTY_ACTION",
            "POST_COMPLETION_REAL_WORLD_ACCEPTANCE",
            "FUTURE_CONTINGENCY_OR_HYPOTHETICAL",
        ):
            self.assertIn(work_class, self.issue_policy)
        self.assertIn("## Capability and access preflight", self.issue_policy)
        self.assertIn("## Separate lifecycle outcomes", self.issue_policy)
        self.assertIn("## False-blocker audit and dependency hygiene", self.issue_policy)
        self.assertIn("## Preserve history and verify mutations", self.issue_policy)
        self.assertIn("portable decision contract", self.issue_policy)
        self.assertIn("never create an issue merely to request access", self.issue_policy.lower())

    def test_issue_lifecycle_policy_is_included_in_the_bootstrap_managed_set(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        entry = manifest["desired_state"]["managed_paths"]["policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md"]
        self.assertEqual(entry["owner"], "bootstrap-managed")
        self.assertEqual(entry["source_path"], "policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md")
        self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
        import hashlib
        self.assertEqual(entry["sha256"], hashlib.sha256((ROOT / "policies/engineering-baseline/v1/ISSUE-LIFECYCLE.md").read_bytes()).hexdigest())
        for managed_path in (
            "policies/engineering-baseline/v1/README.md",
            "policies/engineering-baseline/v1/STANDARD.md",
            "policies/engineering-baseline/v1/engineering-policy.json",
            "policies/engineering-baseline/v1/engineering-policy.schema.json",
        ):
            managed = manifest["desired_state"]["managed_paths"][managed_path]
            self.assertEqual(managed["owner"], "bootstrap-managed")
            self.assertEqual(managed["sha256"], hashlib.sha256((ROOT / managed_path).read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
