from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/github-repository-bootstrap/bootstrap.sh"
INITIALIZER = ROOT / "scripts/github-repository-bootstrap/initialize-template-ci.sh"


class BranchNamingRulesetContractTests(unittest.TestCase):
    def test_ruleset_is_repository_wide_active_and_has_no_bypass(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('BRANCH_RULESET_NAME = "canonical-branch-naming"', source)
        self.assertIn('"include": ["~ALL"]', source)
        self.assertIn('"enforcement": "active"', source)
        self.assertIn('"type": "branch_name_pattern"', source)
        self.assertIn('"operator": "regex"', source)
        self.assertIn('"negate": False', source)
        self.assertIn('"bypass_actors": []', source)
        self.assertIn('final.get("bypass_actors", []) != []', source)

    def test_ruleset_is_created_only_after_exact_head_check_passes(self):
        source = SCRIPT.read_text(encoding="utf-8")
        validation = source.index('if latest_check.get("status") != "completed"')
        mutation = source.index("ensure_branch_naming_ruleset(repo, True)")
        self.assertLess(validation, mutation)

    def test_audit_and_apply_both_reconcile_branch_ruleset(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("ensure_branch_naming_ruleset(repo, False)", source)
        self.assertIn("ensure_branch_naming_ruleset(repo, True)", source)

    def test_initializer_uses_canonical_issue_branch_without_slug(self):
        source = INITIALIZER.read_text(encoding="utf-8")
        self.assertIn('branch="chore/issue-${issue_number}"', source)
        self.assertNotIn("initialize-template\"", source)


if __name__ == "__main__":
    unittest.main()
