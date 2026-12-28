from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/github-repository-bootstrap/trusted_bootstrap_repair.py"
spec = importlib.util.spec_from_file_location("trusted_bootstrap_repair", MODULE)
repair = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(repair)
REQUEST_ID = "repair-dispatch-20261228-01"
TASK_BODY = "trusted-bootstrap-repair:v1\n{}"
SOURCE_ISSUE = {
    "number": 18460,
    "user": {"id": 6056661, "login": "mojtaba-arvin"},
    "body": "gateway-request:v1\n" + json.dumps({
        "schema_version": 1,
        "request_id": REQUEST_ID,
        "operation": "workflow.dispatch",
        "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
        "params": {
            "workflow": "trusted-bootstrap-repair.yml",
            "ref": "main",
            "request_id_input": "gateway_request_id",
            "source_issue_number_input": "gateway_source_issue_number",
            "actor_id_input": "gateway_requester_id",
            "actor_login_input": "gateway_requester_login",
            "installation_id_input": "gateway_installation_id",
            "inputs": {"task_body": TASK_BODY},
        },
    }),
}


class TrustedBootstrapRepairWorkflowTests(unittest.TestCase):
    def verify(self, issue=None, **overrides):
        args = {
            "source_issue_number": 18460,
            "request_id": REQUEST_ID,
            "requester_id": 6056661,
            "requester_login": "mojtaba-arvin",
            "task_body": TASK_BODY,
            "target_repository": "mojtaba-arvin/github-repository-bootstrap",
            "workflow_path": "trusted-bootstrap-repair.yml",
            "workflow_ref": "main",
        }
        args.update(overrides)
        with patch.object(repair, "public_gateway_issue", return_value=issue or SOURCE_ISSUE):
            return repair.verify_gateway_dispatch(**args)

    def test_accepts_exact_gateway_workflow_dispatch(self):
        self.assertEqual(self.verify(), (6056661, "mojtaba-arvin"))

    def test_rejects_wrong_author_request_id_target_workflow_or_task_body(self):
        cases = [
            ({"user": {"id": 7, "login": "attacker"}}, {}),
            ({}, {"request_id": "different-request-123"}),
            ({}, {"target_repository": "attacker/repo"}),
            ({}, {"workflow_path": ".github/workflows/agent-task.yml"}),
            ({}, {"task_body": "trusted-bootstrap-repair:v1\n{\"bad\":true}"}),
        ]
        for issue_patch, arg_patch in cases:
            with self.subTest(arg_patch=arg_patch), patch.object(repair, "public_gateway_issue") as fetch:
                issue = json.loads(json.dumps(SOURCE_ISSUE))
                issue.update(issue_patch)
                fetch.return_value = issue
                with self.assertRaises(repair.TrustedBootstrapRepairError):
                    self.verify(issue=issue, **arg_patch)

    def test_rejects_pull_request_as_gateway_source(self):
        issue = json.loads(json.dumps(SOURCE_ISSUE))
        issue["pull_request"] = {"url": "https://api.github.com/repos/example/repo/pulls/1"}
        with self.assertRaisesRegex(repair.TrustedBootstrapRepairError, "not a pull request"):
            self.verify(issue=issue)

    def test_workflow_is_app_dispatched_from_protected_default_branch(self):
        workflow = (ROOT / ".github/workflows/trusted-bootstrap-repair.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("github.actor == 'mojtaba-repository-automation[bot]'", workflow)
        self.assertIn("gateway_ref", workflow)
        self.assertIn("gateway_installation_id:", workflow)
        self.assertIn("WORKFLOW_PATH: trusted-bootstrap-repair.yml", workflow)
        self.assertIn("installation_id_input", (ROOT / "scripts/github-repository-bootstrap/trusted_bootstrap_repair.py").read_text())
        self.assertIn("repository: mojtaba-arvin/github-agent-gateway", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("pull_request_target:", workflow)
        self.assertNotIn("issue_comment:", workflow)

    def test_self_test_fixture_is_present_and_regular_file(self):
        fixture = ROOT / "tests/fixtures/trusted-bootstrap-repair-test.txt"
        self.assertTrue(fixture.is_file())
        self.assertFalse(fixture.is_symlink())


if __name__ == "__main__":
    unittest.main()
