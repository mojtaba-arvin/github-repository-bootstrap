from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills/issue-naming/scripts"))

from check_issue_title import validate


class IssueTitleTests(unittest.TestCase):
    def test_valid_conventional_issue_titles(self):
        valid = [
            "feat(api): add request validation",
            "fix(inbox): handle missing branch references",
            "enhancement(execution): support pull request branch updates",
            "security(auth): enforce operation-scoped authorization",
            "test(qualification): verify child execution attestation",
            "docs(operations): explain failure recovery",
            "research(execution): evaluate isolated child execution",
            "ci(workflow): validate issue titles",
            "audit(policy): reconcile branch lifecycle controls",
            "quality(validation): enforce deterministic issue refs",
        ]
        for title in valid:
            with self.subTest(title=title):
                self.assertEqual(validate(title), [])

    def test_scope_is_open_ended_but_kebab_case(self):
        self.assertEqual(validate("feat(new-subsystem): add stable identifiers"), [])
        self.assertTrue(validate("feat(NewSubsystem): add stable identifiers"))

    def test_machine_transport_titles_are_not_generic_exceptions(self):
        self.assertTrue(validate("[Gateway Request] workflow.dispatch - owner/repository"))
        self.assertTrue(validate("[Gateway Protocol] request-20261210-0001"))

    def test_invalid_titles(self):
        invalid = [
            "", "Add request validation", "feature(api): add request validation",
            "feat(API): add request validation", "feat(api): Add request validation",
            "feat(api): updates", "feat(api): add request validation.",
            "feat(api): ", "feat(api): " + "x" * 100,
        ]
        for title in invalid:
            with self.subTest(title=title):
                self.assertTrue(validate(title))

    def test_cli_exit_codes_and_diagnostics(self):
        script = ROOT / ".agents" / "skills" / "issue-naming" / "scripts" / "check_issue_title.py"
        valid = subprocess.run(
            [sys.executable, str(script), "--title", "feat(api): add request validation"],
            capture_output=True, text=True, check=False,
        )
        invalid = subprocess.run(
            [sys.executable, str(script), "--title", "WIP"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(valid.returncode, 0)
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("Invalid Issue title", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
