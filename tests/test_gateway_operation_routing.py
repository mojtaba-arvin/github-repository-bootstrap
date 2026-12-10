"""Contract tests for the documented central Gateway routing boundary."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class GatewayOperationRoutingContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routing = (ROOT / "docs/gateway-operation-routing.md").read_text()
        cls.agents = (ROOT / "AGENTS.md").read_text()
        cls.capabilities = (ROOT / ".github/agent-capabilities.md").read_text()
        cls.readme = (ROOT / "README.md").read_text()

    def test_distinguishes_task_runner_from_central_control_plane(self):
        for text in (self.routing, self.agents, self.capabilities):
            self.assertIn("task-v1", text)
            self.assertIn("central Gateway", text)
        self.assertIn("inspect", self.routing)
        self.assertIn("test", self.routing)
        self.assertIn("build", self.routing)

    def test_requires_explicit_gateway_locator_and_pre_submission_visibility(self):
        self.assertIn("GATEWAY_REPOSITORY=OWNER/REPOSITORY", self.routing)
        self.assertIn("Never guess", self.routing)
        self.assertIn("visibility", self.routing)
        self.assertIn("before submission", self.routing)
        self.assertIn("public Gateway", self.routing)
        self.assertIn("private", self.routing)

    def test_documents_gh022_instance_qualification_for_bootstrap(self):
        for required in (
            "gateway.instance.qualify",
            "GATEWAY_INSTANCE_QUALIFIED",
            "gateway_repository_id",
            "gateway_app_id",
            "installation ID",
            "required_permissions",
            "GET requests only",
        ):
            self.assertIn(required, self.routing)

    def test_documents_exact_gh005_contract(self):
        for required in (
            "rest.refs.delete",
            "Contents: write",
            "Administration: read",
            "Pull requests: read",
            '"ref": "heads/branch-name"',
            '"expected_sha": "FULL_40_CHARACTER_BRANCH_HEAD_SHA"',
            "atomic compare-and-delete",
            "open PR",
            "ruleset",
        ):
            self.assertIn(required, self.routing)

    def test_keeps_gateway_credentials_out_of_targets(self):
        self.assertIn("GATEWAY_APP_PRIVATE_KEY", self.routing)
        self.assertIn("only in the Gateway repository", self.routing)
        self.assertIn("no Gateway token", self.routing)
        self.assertNotIn("target secret", self.routing.lower())

    def test_entry_points_link_to_the_operating_contract(self):
        self.assertIn("docs/gateway-operation-routing.md", self.agents)
        self.assertIn("Required operation routing", self.capabilities)
        self.assertIn("gateway.instance.qualify", self.capabilities)
        self.assertIn("docs/gateway-operation-routing.md", self.readme)


if __name__ == "__main__":
    unittest.main()
