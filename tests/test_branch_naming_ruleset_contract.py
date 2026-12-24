from pathlib import Path
import re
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

    def test_personal_accounts_use_post_create_cleanup_instead_of_metadata_rules(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('account.get("type") == "User"', source)
        self.assertIn("branch_name_metadata_supported(repo)", source)
        self.assertIn("POST_CREATE_CLEANUP_APPLIED_VERIFIED", source)
        self.assertIn("base64.b64encode(content)", source)
        self.assertIn('api("PUT", f"repos/{repo}/contents/{destination}", payload)', source)
        self.assertIn("refusing to overwrite an unverified local customization", source)
        self.assertIn("audit only; would install create-event cleanup workflow and validator", source)
        self.assertIn(".github/workflows/branch-name-enforcement.yml", source)
        self.assertIn("scripts/enforce_branch_name.py", source)

    def test_initializer_uses_canonical_issue_branch_without_slug(self):
        source = INITIALIZER.read_text(encoding="utf-8")
        self.assertIn('branch="chore/issue-${issue_number}"', source)
        self.assertNotIn("initialize-template\"", source)

    def test_ruleset_regex_matches_only_the_canonical_contract(self):
        source = SCRIPT.read_text(encoding="utf-8")
        match = re.search(r'BRANCH_NAME_PATTERN = r"([^"]+)"', source)
        self.assertIsNotNone(match)
        policy = (ROOT / "docs/branch-naming-policy.md").read_text(encoding="utf-8")
        policy_patterns = [line for line in policy.splitlines() if line.startswith("^(main|") and line.endswith(r"\n?$")]
        self.assertEqual(len(policy_patterns), 1)
        self.assertEqual(match.group(1), policy_patterns[0])
        pattern = re.compile(match.group(1))
        for valid in ("main", "feat/issue-123", "docs/issue-1005", "fix/issue-7-recovery-1"):
            self.assertRegex(valid, pattern)
        for invalid in (
            "docs/issue-1005-automatic-rollout",
            "feat/issue-123-add-login",
            "work/issue-123-execution",
            "feat/issue-0",
            "feat/issue-123-recovery-0",
        ):
            self.assertIsNone(pattern.fullmatch(invalid), invalid)


if __name__ == "__main__":
    unittest.main()
