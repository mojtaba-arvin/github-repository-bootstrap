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

    def test_classifies_privileged_operations_before_connector_capability_discovery(self):
        skill = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text()
        docs = self.routing
        agents = self.agents
        for text in (skill, docs, agents):
            with self.subTest(source="routing-contract"):
                self.assertIn("before inspecting", text.lower())
                self.assertIn("missing direct connector action", text.lower())
                self.assertIn("not evidence", text.lower())
                self.assertIn("configured Gateway", text)
        self.assertIn("do not claim an operation is impossible", skill.lower())

    def test_gateway_inbox_does_not_require_a_dedicated_tool(self):
        skill = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text()
        for source in (self.agents, self.readme, self.routing, skill):
            with self.subTest(source="gateway-inbox-transport"):
                self.assertIn("dedicated Gateway", source)
                self.assertIn("Issue", source)
                self.assertIn("authenticated GitHub integration", source)
                self.assertIn("not a tooling blocker", source.lower())
        self.assertIn("Only the absence of the required Issue transport itself", self.agents)
        self.assertIn("genuinely cannot create or read Issues", self.routing)
        self.assertNotIn("not automatically exposed as a ChatGPT tool/MCP server", self.agents)
        self.assertNotIn("not automatically exposed as a ChatGPT tool or MCP server", self.readme)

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

    def test_gateway_request_preflight_is_mandatory_for_every_gateway_operation(self):
        skill = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text()
        section = skill.split("## Gateway request construction and preflight validation", 1)[1].split("## Execution rules", 1)[0]
        for required in (
            "every central Gateway Issue Inbox operation",
            "exact immutable pin",
            "gateway-request:v1",
            "Draft 2020-12",
            "stop without creating an Inbox Issue",
            "Do not repair an invalid ID by deleting characters",
            "terminal `gateway-result:v1`",
            "independently read back the target resource",
        ):
            with self.subTest(required=required):
                self.assertIn(required, section)

    def test_separates_consumer_pin_live_source_and_deployed_runtime(self):
        skill = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text()
        section = skill.split("### 3. Resolve the immutable consumer pin and the live Gateway runtime separately", 1)[1].split("### 4. Construct the exact request envelope", 1)[0]
        for required in (
            "Consumer identity and procedure",
            "Live implementation",
            "Deployed runtime",
            "exact deployed SHA",
            "A read-only operation introduced after the consumer pin",
            "A mutation absent from the pinned Skill",
            "fresh target qualification",
        ):
            with self.subTest(required=required):
                self.assertIn(required, section)

    def test_documents_zero_job_startup_failure_without_inventing_job_logs(self):
        skill = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text()
        section = skill.split("## Workflow startup diagnostics", 1)[1].split("## Verification", 1)[0]
        for required in (
            "`startup_failure`",
            "`total_count: 0`",
            "check-suite",
            "no job-level logs to inspect",
            "exact run IDs/attempts",
            "GitHub Support",
        ):
            with self.subTest(required=required):
                self.assertIn(required, section)

    def test_keeps_gateway_credentials_out_of_targets(self):
        self.assertIn("GATEWAY_APP_PRIVATE_KEY", self.routing)
        self.assertIn("only in the Gateway repository", self.routing)
        self.assertIn("no Gateway token", self.routing)
        self.assertNotIn("target secret", self.routing.lower())

    def test_entry_points_link_to_the_operating_contract(self):
        self.assertIn("docs/gateway-operation-routing.md", self.agents)
        self.assertIn("Required operation routing", self.capabilities)
        self.assertIn("gateway.instance.qualify", self.capabilities)
        self.assertIn("GH-026", self.routing)
        self.assertIn("rest.repository.default_branch.update", self.routing)
        self.assertIn("docs/gateway-operation-routing.md", self.readme)


if __name__ == "__main__":
    unittest.main()
