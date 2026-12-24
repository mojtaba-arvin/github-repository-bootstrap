from __future__ import annotations

import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption_apply import adoption_branch_name  # noqa: E402


class AdoptionBranchNameTests(unittest.TestCase):
    def test_branch_is_stable_across_source_revisions_and_uses_issue_type(self):
        self.assertEqual(
            adoption_branch_name(396, "3171829387b97f2d784034c66874136ba1476c36"),
            "chore/issue-396",
        )
        self.assertEqual(
            adoption_branch_name(396, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
            "chore/issue-396",
        )

    def test_branch_name_rejects_noncanonical_inputs(self):
        with self.assertRaises(ValueError):
            adoption_branch_name(0, "3171829387b97f2d784034c66874136ba1476c36")
        with self.assertRaises(ValueError):
            adoption_branch_name(396, "not-a-full-sha")


class GatewayChildAdapterStateTests(unittest.TestCase):
    def test_missing_child_result_has_explicit_required_state_not_not_run(self):
        source = (ROOT / "scripts/github-repository-bootstrap/adoption.py").read_text(encoding="utf-8")
        skill = (ROOT / ".agents/skills/bootstrap-adoption/SKILL.md").read_text(encoding="utf-8")
        self.assertIn('"status": "MISSING"', source)
        self.assertIn('"reason": "GATEWAY_CHILD_RESULT_REQUIRED"', source)
        self.assertNotIn('"status": "NOT_RUN"', source)
        self.assertNotIn("`NOT_RUN`", skill)
        self.assertIn("pass its exact machine-readable", skill)

    def test_malformed_child_routing_payload_is_handled_as_blocked_preview_input(self):
        source = (ROOT / "scripts/github-repository-bootstrap/adoption.py").read_text(encoding="utf-8")
        self.assertIn("gateway_child_error = str(exc)", source)
        self.assertIn("GATEWAY_CHILD_RESULT_INVALID", source)


if __name__ == "__main__":
    unittest.main()
