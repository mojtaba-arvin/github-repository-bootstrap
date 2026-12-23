import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/branch-lifecycle/SKILL.md"
PLAYBOOK = ROOT / ".agents/skills/branch-lifecycle/references/branch-disposition-playbook.md"


class BranchLifecycleGh005EvidenceContractTests(unittest.TestCase):
    def test_skill_requires_literal_ref_and_full_expected_sha_in_evidence(self):
        content = SKILL.read_text(encoding="utf-8")
        self.assertIn("Required GH-005 child evidence", content)
        self.assertIn("complete target ref including the `heads/` prefix", content)
        self.assertIn("complete 40-character `expected_sha`", content)
        self.assertIn("expected_default_branch_sha", content)
        self.assertIn("Generic statements", content)
        self.assertIn("replacement_pr_number", content)
        self.assertIn("PR #N", content)
        self.assertIn("blob SHA", content)

    def test_skill_prefers_gateway_v032_single_run_batch_for_eligible_bulk_cleanup(self):
        content = SKILL.read_text(encoding="utf-8")
        self.assertIn("Preferred GH-005 batch workflow (Gateway v0.3.2+)", content)
        self.assertIn("one Gateway `workflow.dispatch` request", content)
        self.assertIn("gateway-branch-cleanup-batch.yml", content)
        self.assertIn("authorization_sha256", content)
        self.assertIn("deleted_verified", content)
        self.assertIn("Do not create one child Issue or one Apply dispatch per branch", content)
    def test_playbook_rejects_generic_evidence_and_requires_discard_path_review(self):
        content = PLAYBOOK.read_text(encoding="utf-8")
        self.assertIn("Required per-ref `lifecycle_evidence` payload", content)
        self.assertIn("reviewed obsolete working ref", content)
        self.assertIn("exact unique paths", content)
        self.assertIn("UNRESOLVED", content)
        self.assertIn("replacement_pr_number", content)
        self.assertIn("replacement PR", content)


    def test_skill_treats_admitted_gateway_request_as_immutable_and_requires_new_issue(self):
        content = SKILL.read_text(encoding="utf-8")
        self.assertIn("Gateway request immutability and replacement", content)
        self.assertIn("A Gateway request Issue is an immutable transport envelope once it has been admitted", content)
        self.assertIn("never edit the Issue body", content)
        self.assertIn("new unique request_id", content)
        self.assertIn("already absent", content)


if __name__ == "__main__":
    unittest.main()
