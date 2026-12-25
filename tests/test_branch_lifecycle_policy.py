from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / ".agents/skills/branch-lifecycle/SKILL.md").read_text(encoding="utf-8")
PLAYBOOK = (ROOT / ".agents/skills/branch-lifecycle/references/branch-disposition-playbook.md").read_text(encoding="utf-8")


class BranchLifecyclePolicyTests(unittest.TestCase):
    def test_delete_is_only_for_terminal_branches_without_unique_tree_content(self):
        for content in (SKILL, PLAYBOOK):
            with self.subTest(source="branch lifecycle"):
                self.assertIn("no unique tree content", content.lower())
                self.assertIn("DELETE", content)

    def test_discard_requires_review_explicit_unwanted_decision_and_exact_sha_gateway_guard(self):
        for content in (SKILL, PLAYBOOK):
            with self.subTest(source="branch lifecycle"):
                self.assertIn("DISCARD", content)
                self.assertIn("confirm_unique_content_discard=true", content)
                self.assertIn("expected_default_branch_sha", content)
                self.assertIn("expected_sha", content)
                self.assertIn("explicitly determined unwanted", content)

    def test_archive_requires_explicit_user_preservation_request(self):
        for content in (SKILL, PLAYBOOK):
            with self.subTest(source="branch lifecycle"):
                self.assertIn("ARCHIVE_THEN_DELETE", content)
                self.assertIn("user explicitly requires", content.lower())
                self.assertIn("not a default", content.lower())

    def test_active_dependencies_and_incomplete_inventory_block_mutation(self):
        for content in (SKILL, PLAYBOOK):
            with self.subTest(source="branch lifecycle"):
                self.assertIn("PRESERVE_ACTIVE", content)
                self.assertIn("INVENTORY_INCOMPLETE", content)
                self.assertIn("UNRESOLVED", content)
                self.assertIn("do not", content.lower())

    def test_merged_pr_auto_delete_is_verified_separately_from_merge_completion(self):
        self.assertIn("Automatic deletion is not the same as merge completion", SKILL)
        self.assertIn("Prefer GitHub auto-delete", SKILL)
        self.assertIn("verify", SKILL.lower())
        self.assertIn("source ref deleted", PLAYBOOK.lower())

    def test_inventory_and_reconciliation_stages_remain_separate(self):
        for phrase in ("branch inventory", "pr inventory", "direct-ref", "classification"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, SKILL.lower())
        self.assertIn("pagination", SKILL.lower())

    def test_reuse_existing_work_before_creating_or_recovering_a_branch(self):
        section = SKILL.split("## Branch creation preflight", 1)[1].split("\\n## ", 1)[0].lower()
        self.assertIn("do not create a branch when a suitable issue-linked branch or open pr already exists", section)
        for reason in ("ci failures", "a behind base", "agent/session change", "unavailable local workspace", "cleanup intent"):
            with self.subTest(reason=reason):
                self.assertIn(reason, section)
        self.assertIn("only under the existing atomic issue work claims rule", section)
        self.assertIn("naming skill and validator", section)

    def test_issue_branch_claim_follows_target_repository_validator(self):
        section = " ".join(SKILL.split("## Atomic Issue work claims", 1)[1].split("\\n## ", 1)[0].split())
        self.assertIn("target repository's own branch-naming policy", section)
        self.assertIn("validator", section)
        self.assertIn("Never weaken a validator", section)
        self.assertIn("For this Bootstrap repository", section)
        self.assertIn("<type>/issue-N", section)
        self.assertIn("issue-N-recovery-K", section)
        self.assertIn("slugs are prohibited", section.lower())
        self.assertIn("For consumers, inspect their own policy", section)
        self.assertNotIn("use exactly `work/issue-N-execution`", section)


if __name__ == "__main__":
    unittest.main()
