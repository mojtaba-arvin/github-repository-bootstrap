from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption_apply import adoption_branch_name  # noqa: E402


class AdoptionApplyBranchNameTests(unittest.TestCase):
    def test_branch_uses_supported_semantic_feature_prefix(self):
        branch = adoption_branch_name(
            396,
            "3171829387b97f2d784034c66874136ba1476c36",
        )
        self.assertEqual(
            branch,
            "feat/issue-396-bootstrap-adoption-3171829387b9",
        )
        self.assertFalse(branch.startswith("chore/"))

    def test_branch_name_rejects_noncanonical_inputs(self):
        with self.assertRaises(ValueError):
            adoption_branch_name(0, "3171829387b97f2d784034c66874136ba1476c36")
        with self.assertRaises(ValueError):
            adoption_branch_name(396, "not-a-full-sha")


if __name__ == "__main__":
    unittest.main()
