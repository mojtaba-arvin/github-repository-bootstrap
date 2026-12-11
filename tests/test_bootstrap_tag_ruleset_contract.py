from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/github-repository-bootstrap/bootstrap.sh"


class VersionTagGovernanceContractTests(unittest.TestCase):
    def test_initializer_uses_manifest_gateway_app_as_integration_bypass(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('TAG_RULESET_NAME = "protected-semver-tags"', source)
        self.assertIn('"actor_type": "Integration"', source)
        self.assertIn('"actor_id": app_id', source)
        self.assertIn('"bypass_mode": "always"', source)
        self.assertIn('"include": ["refs/tags/v*"]', source)

    def test_version_tag_rules_remain_protected_and_are_read_back(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('required_rules = [{"type": "creation"}, {"type": "update"}, {"type": "deletion"}]', source)
        self.assertIn('required_bypass not in final.get("bypass_actors", [])', source)
        self.assertIn('final.get("enforcement") != "active"', source)

    def test_ruleset_write_occurs_only_after_exact_pr_check_validation(self):
        source = SCRIPT.read_text(encoding="utf-8")
        validation = source.index('if latest_check.get("status") != "completed"')
        mutation = source.index("ensure_tag_ruleset(repo, app_id, True)")
        self.assertLess(validation, mutation)


if __name__ == "__main__":
    unittest.main()
