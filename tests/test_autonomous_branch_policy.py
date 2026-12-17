from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AutonomousBranchPolicyPropagationTests(unittest.TestCase):
    def test_policy_prohibits_repeated_confirmation_and_keeps_gateway_authoritative(self):
        policy = (ROOT / "docs/owner-standing-branch-lifecycle-authorization.md").read_text(encoding="utf-8")
        skill = (ROOT / ".agents/skills/branch-lifecycle/SKILL.md").read_text(encoding="utf-8")
        playbook = (ROOT / ".agents/skills/branch-lifecycle/references/branch-disposition-playbook.md").read_text(encoding="utf-8")
        for text in (policy, skill, playbook):
            self.assertIn("owner-branch-lifecycle-authorization:v1", text)
            self.assertIn("per-branch", text)
            self.assertIn("non-atomic", text.lower())
        self.assertIn("Gateway creates internal authorization", policy)

    def test_policy_retains_safety_and_continues_independent_work(self):
        policy = (ROOT / "docs/owner-standing-branch-lifecycle-authorization.md").read_text(encoding="utf-8")
        for phrase in ("protected branches", "expected SHA", "active dependency", "continue", "Archive/provenance retention is not a default"):
            self.assertIn(phrase, policy)


if __name__ == "__main__":
    unittest.main()
