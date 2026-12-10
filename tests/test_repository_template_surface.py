from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RepositoryTemplateSurfaceTests(unittest.TestCase):
    def test_root_level_contribution_templates_exist(self):
        required = [
            ".github/PULL_REQUEST_TEMPLATE.md",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            "SECURITY.md",
            "LICENSE",
        ]
        for relative in required:
            with self.subTest(path=relative):
                self.assertTrue((ROOT / relative).is_file())

    def test_pull_request_template_requires_linkage_and_exact_validation(self):
        content = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
        for heading in ("Related issue", "Validation evidence", "Security and data impact", "Rollout and recovery"):
            self.assertIn(heading, content)
        self.assertIn("exact PR head", content)

    def test_issue_forms_capture_reproducible_context_and_acceptance(self):
        bug = (ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml").read_text(encoding="utf-8")
        feature = (ROOT / ".github/ISSUE_TEMPLATE/feature_request.yml").read_text(encoding="utf-8")
        for field in ("problem", "reproduction", "acceptance", "validation"):
            self.assertIn("id: " + field, bug)
        for field in ("problem", "context", "outcome", "acceptance", "validation"):
            self.assertIn("id: " + field, feature)

    def test_security_policy_uses_private_reporting_and_no_fabricated_contact(self):
        content = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("private vulnerability reporting", content)
        self.assertIn("contact method shown on their GitHub profile", content)
        self.assertNotIn("@example.com", content)

    def test_agent_guidance_routes_privileged_administration_through_gateway(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        capabilities = (ROOT / ".github/agent-capabilities.md").read_text(encoding="utf-8")
        self.assertIn("Privileged repository administration", agents)
        self.assertIn("use the central Gateway Issue Inbox", agents)
        self.assertIn("Do not silently substitute a direct connector mutation", agents)
        self.assertIn("The task allowlist is exactly", agents)
        self.assertIn("positively verified public targets", agents)
        self.assertIn("Privileged repository administration", capabilities)
        self.assertIn("It is not a generic shell, arbitrary REST/GraphQL proxy, or target-local privileged workflow", capabilities)
        self.assertIn("Task-v1 is not the privileged Gateway", capabilities)


if __name__ == "__main__":
    unittest.main()
