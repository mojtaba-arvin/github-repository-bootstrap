from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from actionlint_compat import (  # noqa: E402
    EXPECTED_FILES,
    EXPECTED_MESSAGE,
    is_expected_queue_diagnostic,
    partition_diagnostics,
)


class ActionlintCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.expected = {
            "kind": "syntax-check",
            "message": EXPECTED_MESSAGE,
            "filepath": ".github/workflows/pending-actions.yml",
            "snippet": "      queue: single\\n      ^~~~~",
        }

    def test_accepts_only_the_managed_queue_false_positive(self):
        self.assertEqual(EXPECTED_FILES, {
            ".github/workflows/pending-actions.yml",
            ".github/workflows/pending-actions-manual.yml",
        })
        self.assertTrue(is_expected_queue_diagnostic(self.expected))

    def test_rejects_other_files_rules_messages_and_queue_values(self):
        variants = [
            {**self.expected, "filepath": ".github/workflows/agent-task.yml"},
            {**self.expected, "kind": "expression"},
            {**self.expected, "message": "unexpected key queue"},
            {**self.expected, "snippet": "      queue: max\\n      ^~~~~"},
            {**self.expected, "snippet": "      queue: ${{ inputs.queue }}\\n      ^~~~~"},
        ]
        for diagnostic in variants:
            with self.subTest(diagnostic=diagnostic):
                self.assertFalse(is_expected_queue_diagnostic(diagnostic))

    def test_partitions_only_exact_compatibility_diagnostics(self):
        unexpected_item = {**self.expected, "filepath": ".github/workflows/other.yml"}
        unexpected, ignored = partition_diagnostics([self.expected, unexpected_item])
        self.assertEqual(ignored, [self.expected])
        self.assertEqual(unexpected, [unexpected_item])

    def test_managed_workflows_keep_the_queue_contract(self):
        for name in ("pending-actions.yml", "pending-actions-manual.yml"):
            content = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
            with self.subTest(workflow=name):
                self.assertIn("queue: single", content)
                self.assertIn("cancel-in-progress: false", content)


if __name__ == "__main__":
    unittest.main()
