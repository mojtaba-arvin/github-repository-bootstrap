from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib
from types import ModuleType, SimpleNamespace import Path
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
            "workflow": ".github/workflows/trusted-bootstrap-repair.yml",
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
            "workflow_path": ".github/workflows/trusted-bootstrap-repair.yml",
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

    def test_candidate_pr_must_reference_exactly_one_tracking_issue(self):
        body = "Candidate-only evidence.\n\nRefs #1177\n\nDo not merge this candidate."
        self.assertTrue(repair.candidate_pr_references_tracking_issue(body, 1177))
        self.assertFalse(repair.candidate_pr_references_tracking_issue("Refs #1178", 1177))
        self.assertFalse(repair.candidate_pr_references_tracking_issue("No issue reference", 1177))
        self.assertFalse(repair.candidate_pr_references_tracking_issue("Refs #1177\nRefs #1178", 1177))

    def test_candidate_pr_is_discovered_by_exact_base_head_and_actor(self):
        candidate = {
            "number": 1181,
            "state": "open",
            "draft": False,
            "head": {"sha": "a" * 40, "repo": {"full_name": "mojtaba-arvin/github-repository-bootstrap"}},
            "base": {"ref": "main", "sha": "b" * 40},
            "user": {"id": 6056661, "login": "mojtaba-arvin"},
            "body": "Refs #1177",
        }
        with patch.object(repair, "gh_api_list", return_value=[candidate]):
            result = repair.find_candidate_pr(
                "mojtaba-arvin/github-repository-bootstrap",
                "main",
                "b" * 40,
                "a" * 40,
                6056661,
                "mojtaba-arvin",
            )
        self.assertEqual(result["number"], 1181)

    def test_candidate_pr_discovery_rejects_missing_or_ambiguous_match(self):
        candidate = {
            "number": 1181,
            "state": "open",
            "draft": False,
            "head": {"sha": "a" * 40, "repo": {"full_name": "mojtaba-arvin/github-repository-bootstrap"}},
            "base": {"ref": "main", "sha": "b" * 40},
            "user": {"id": 6056661, "login": "mojtaba-arvin"},
            "body": "Refs #1177",
        }
        args = (
            "mojtaba-arvin/github-repository-bootstrap",
            "main",
            "b" * 40,
            "a" * 40,
            6056661,
            "mojtaba-arvin",
        )
        for candidates in ([], [candidate, dict(candidate, number=1182)]):
            with self.subTest(count=len(candidates)), patch.object(repair, "gh_api_list", return_value=candidates):
                with self.assertRaises(repair.TrustedBootstrapRepairError):
                    repair.find_candidate_pr(*args)

    def test_tracking_issue_resolves_to_canonical_fix_branch(self):
        issue = {
            "number": 1177,
            "state": "open",
            "title": "fix(bootstrap): exercise protected trusted repair workflow",
            "user": {"id": 365439602, "login": "mojtaba-repository-automation[bot]"},
        }
        with patch.object(repair, "gh_api", return_value=issue):
            resolved, branch = repair.resolve_tracking_issue(
                "mojtaba-arvin/github-repository-bootstrap", 1177
            )
        self.assertEqual(resolved, issue)
        self.assertEqual(branch, "fix/issue-1177")

    def test_tracking_issue_must_be_open_issue_and_fix_typed(self):
        invalid_issues = [
            {"number": 1177, "state": "closed", "title": "fix(bootstrap): closed"},
            {
                "number": 1177,
                "state": "open",
                "title": "fix(bootstrap): pull request",
                "pull_request": {"url": "https://api.github.com/repos/example/repo/pulls/1177"},
            },
            {"number": 1177, "state": "open", "title": "feat(bootstrap): not a repair issue"},
        ]
        for issue in invalid_issues:
            with self.subTest(issue=issue), patch.object(repair, "gh_api", return_value=issue):
                with self.assertRaises(repair.TrustedBootstrapRepairError):
                    repair.resolve_tracking_issue(
                        "mojtaba-arvin/github-repository-bootstrap", 1177
                    )

    def test_workflow_is_app_dispatched_from_protected_default_branch(self):
        workflow = (ROOT / ".github/workflows/trusted-bootstrap-repair.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("github.actor == 'mojtaba-repository-automation[bot]'", workflow)
        self.assertIn("gateway_ref", workflow)
        self.assertIn("gateway_installation_id:", workflow)
        self.assertIn("installation_id_input", (ROOT / "scripts/github-repository-bootstrap/trusted_bootstrap_repair.py").read_text())
        self.assertIn("repository: mojtaba-arvin/github-agent-gateway", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("pull_request_target:", workflow)
        self.assertNotIn("issue_comment:", workflow)

    def test_self_test_fixture_is_present_and_regular_file(self):
        fixture = ROOT / "tests/fixtures/trusted-bootstrap-repair-test.txt"
        self.assertTrue(fixture.is_file())
        self.assertFalse(fixture.is_symlink())


    def test_gh_api_reports_sanitized_http_error_without_credentials(self):
        stderr = (
            "gh: HTTP 422: Validation Failed (https://api.github.com/repos/example/repo/pulls)\n"
            "Authorization: Bearer secret-header-value\n"
            "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
        )
        result = SimpleNamespace(returncode=1, stderr=stderr, stdout="")
        with patch.object(repair.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "HTTP 422: Validation Failed") as caught:
                repair.gh_api("repos/example/repo/pulls", method="POST")
        message = str(caught.exception)
        self.assertNotIn("Authorization", message)
        self.assertNotIn("secret-header-value", message)
        self.assertNotIn("ghp_", message)

    def test_gh_api_list_reports_sanitized_forbidden_error(self):
        result = SimpleNamespace(
            returncode=1,
            stderr="gh: HTTP 403: Resource not accessible by integration",
            stdout="",
        )
        with patch.object(repair.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "HTTP 403: Resource not accessible by integration"):
                repair.gh_api_list("repos/example/repo/pulls?state=open")

    def test_sanitized_api_error_redacts_secrets_and_bounds_output(self):
        detail = repair.sanitize_api_error(
            "gh: HTTP 500: token=super-secret " + ("diagnostic " * 2000)
        )
        self.assertTrue(detail.startswith("HTTP 500:"))
        self.assertNotIn("super-secret", detail)
        self.assertLessEqual(len(detail), 812)

    def test_stale_default_branch_stops_before_repair_writes(self):
        gateway_package = ModuleType("gateway")
        gateway_package.__path__ = []
        gateway_module = ModuleType("gateway.trusted_bootstrap_repair")
        gateway_module.TrustedBootstrapRepairError = repair.TrustedBootstrapRepairError
        gateway_module.parse_trusted_bootstrap_repair = lambda _body: SimpleNamespace(source_issue_number=1177)
        gateway_module.validate_trusted_bootstrap_repair = lambda *_args, **_kwargs: "unused"
        gateway_package.trusted_bootstrap_repair = gateway_module

        base_sha = "b" * 40
        with tempfile.TemporaryDirectory() as directory:
            event_path = Path(directory) / "event.json"
            event_path.write_text("{}", encoding="utf-8")
            env = {
                "GITHUB_ACTOR": repair.GATEWAY_APP_LOGIN,
                "GITHUB_REF": "refs/heads/main",
                "GITHUB_SHA": base_sha,
            }
            with (
                patch.dict(sys.modules, {
                    "gateway": gateway_package,
                    "gateway.trusted_bootstrap_repair": gateway_module,
                }),
                patch.dict(os.environ, env),
                patch.object(repair, "verify_gateway_dispatch"),
                patch.object(repair, "gh_api", return_value={"object": {"sha": "a" * 40}}) as gh_api,
                patch.object(repair, "gh_api_list") as gh_api_list,
            ):
                with self.assertRaisesRegex(ValueError, "default branch moved before repair validation"):
                    repair.prepare_repair(
                        repository="mojtaba-arvin/github-repository-bootstrap",
                        default_branch="main",
                        base_sha=base_sha,
                        request_body="trusted-bootstrap-repair:v1\n{}",
                        gateway_source_issue_number=18500,
                        gateway_request_id="stale-base-regression-20261228",
                        gateway_requester_id=6056661,
                        gateway_requester_login="mojtaba-arvin",
                        gateway_installation_id=189590100,
                        workflow_path=".github/workflows/trusted-bootstrap-repair.yml",
                        workflow_ref="main",
                        event_path=event_path,
                    )
            gh_api.assert_called_once_with(
                "repos/mojtaba-arvin/github-repository-bootstrap/git/ref/heads/main"
            )
            gh_api_list.assert_not_called()


if __name__ == "__main__":
    unittest.main()
