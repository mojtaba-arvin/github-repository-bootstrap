from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "gateway_attestation", ROOT / "scripts/github-repository-bootstrap/gateway_attestation.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
validate_attestation = MODULE.validate_attestation

GATEWAY = "example/gateway"
TARGET = "example/project"
ACTOR = "org-admin"
ACTOR_ID = 1234
APP_SLUG = "example-gateway"
APP_LOGIN = APP_SLUG + "[bot]"
APP_ID = 987654
PERMISSION_REQUEST_ID = "gateway-20261209-permission-01"
DISPATCH_REQUEST_ID = "gateway-20261209-dispatch-01"
SHA = "a" * 40


def issue(number, operation, request_id, params, *, state, created_at):
    envelope = {
        "schema_version": 1,
        "request_id": request_id,
        "operation": operation,
        "target": {"repository": TARGET},
        "params": params,
    }
    return {
        "number": number,
        "state": state,
        "created_at": created_at,
        "repository_url": f"https://api.github.com/repos/{GATEWAY}",
        "user": {"login": ACTOR, "id": ACTOR_ID, "type": "User"},
        "body": "gateway-request:v1\n" + json.dumps(envelope),
    }


def result_comment(request_id, status, run_id, result):
    return {
        "user": {"login": APP_LOGIN, "type": "Bot"},
        "body": (
            "gateway-result:v1\n\n"
            f"Request: {request_id}\n"
            f"Actor ID: {ACTOR_ID}\n"
            f"Gateway App: {APP_LOGIN}\n"
            f"Status: {status}\n"
            f"Workflow run: https://github.com/{GATEWAY}/actions/runs/{run_id}\n\n"
            "JSON result:\n" + json.dumps(result)
        ),
    }


def fixture(permission="admin", *, actor_id=ACTOR_ID, actor_login=ACTOR,
            dispatcher=APP_LOGIN, dispatcher_id=APP_ID, target=TARGET,
            fork=False, current_sha=SHA, permission_age_seconds=60,
            permission_apply_conclusion="success", dispatch_apply_conclusion="success",
            dispatched_run_id=456):
    permission_result = {
        "protocol_version": 1, "request_id": PERMISSION_REQUEST_ID,
        "operation": "rest.request", "repository": TARGET, "capability_id": "GH-003", "status": "ok",
        "data": {
            "method": "GET", "path": f"/collaborators/{ACTOR}/permission",
            "data": {"permission": permission, "role_name": permission,
                     "user": {"login": ACTOR, "id": ACTOR_ID}},
        },
    }
    dispatch_result = {
        "protocol_version": 1, "request_id": DISPATCH_REQUEST_ID,
        "operation": "workflow.dispatch", "repository": TARGET, "capability_id": "GH-001",
        "status": "dispatched",
        "data": {
            "run_id": dispatched_run_id, "head_sha": SHA, "head_branch": "main",
            "repository": TARGET, "request_id": DISPATCH_REQUEST_ID,
            "workflow_path": ".github/workflows/initialize-template.yml",
        },
    }
    permission_issue = issue(
        588, "rest.request", PERMISSION_REQUEST_ID,
        {"method": "GET", "path": f"/collaborators/{ACTOR}/permission"},
        state="closed", created_at="2026-12-09T01:00:00Z",
    )
    dispatch_issue = issue(
        600, "workflow.dispatch", DISPATCH_REQUEST_ID,
        {
            "workflow": "initialize-template.yml", "ref": "main",
            "inputs": {"gateway_permission_issue_number": "588", "preview_only": "false"},
            "request_id_input": "gateway_request_id",
            "source_issue_number_input": "gateway_source_issue_number",
            "actor_id_input": "gateway_requester_id",
            "actor_login_input": "gateway_requester_login",
        },
        state="open", created_at=f"2026-12-09T01:{(permission_age_seconds // 60):02d}:00Z",
    )
    return {
        "gateway_repository": GATEWAY,
        "gateway_repo": {"full_name": GATEWAY, "visibility": "public", "default_branch": "main"},
        "permission_issue": permission_issue,
        "permission_comments": [result_comment(PERMISSION_REQUEST_ID, "ok", 123, permission_result)],
        "dispatch_issue": dispatch_issue,
        "dispatch_comments": [result_comment(DISPATCH_REQUEST_ID, "dispatched", 124, dispatch_result)],
        "policy": {"owner": "example", "trusted_actor_ids": [ACTOR_ID]},
        "target_repo": {
            "full_name": target, "visibility": "public", "fork": fork,
            "default_branch": "main", "owner": {"type": "Organization", "login": "example-org"},
        },
        "target_repository": TARGET,
        "permission_issue_number": 588,
        "dispatch_issue_number": 600,
        "default_branch": "main",
        "current_default_sha": current_sha,
        "ref": "refs/heads/main",
        "workflow_sha": SHA,
        "workflow_request_id": DISPATCH_REQUEST_ID,
        "workflow_run_id": 456,
        "workflow_run_branch": "main",
        "actor_login": actor_login,
        "actor_id": actor_id,
        "workflow_actor": dispatcher,
        "workflow_actor_id": dispatcher_id,
    }


class GatewayAttestationRequestTests(unittest.TestCase):
    def test_json_request_uses_workflow_token_for_public_gateway_reads(self):
        captured = {}

        class Response:
            headers = {}
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def read(self, _limit):
                return b'{"ok": true}'

        def fake_urlopen(request, timeout):
            captured["authorization"] = request.get_header("Authorization")
            captured["timeout"] = timeout
            return Response()

        with patch.dict("os.environ", {"GH_TOKEN": "workflow-token"}, clear=False), patch.object(
            MODULE.urllib.request, "urlopen", side_effect=fake_urlopen
        ):
            payload, _ = MODULE._json_request("https://api.github.com/repos/example/gateway")

        self.assertEqual(payload, {"ok": True})
        self.assertEqual(captured["authorization"], "Bearer workflow-token")
        self.assertEqual(captured["timeout"], 15)


class GatewayInitializationAttestationTests(unittest.TestCase):
    def validate(self, **overrides):
        return validate_attestation(**fixture(**overrides))

    def test_accepts_verified_organization_admin_from_exact_gateway_app(self):
        self.assertEqual(self.validate(), ACTOR_ID)

    def test_rejects_non_admin_effective_permission(self):
        with self.assertRaisesRegex(ValueError, "does not prove admin access"):
            self.validate(permission="write")

    def test_rejects_untrusted_gateway_request_author(self):
        data = fixture()
        data["policy"]["trusted_actor_ids"] = [999]
        with self.assertRaisesRegex(ValueError, "not currently trusted"):
            validate_attestation(**data)

    def test_rejects_dispatch_from_a_different_app(self):
        with self.assertRaisesRegex(ValueError, "exact Gateway App"):
            self.validate(dispatcher="other-app[bot]", dispatcher_id=111)

    def test_rejects_permission_or_dispatch_issue_author_mismatch(self):
        data = fixture()
        data["dispatch_issue"]["user"]["id"] = 999
        with self.assertRaisesRegex(ValueError, "authenticated human"):
            validate_attestation(**data)

    def test_rejects_private_or_fork_targets_on_public_gateway(self):
        data = fixture()
        data["target_repo"]["visibility"] = "private"
        with self.assertRaisesRegex(ValueError, "public target"):
            validate_attestation(**data)
        with self.assertRaisesRegex(ValueError, "fork"):
            self.validate(fork=True)

    def test_rejects_stale_default_branch_sha(self):
        with self.assertRaisesRegex(ValueError, "exact current default-branch SHA"):
            self.validate(current_sha="b" * 40)

    def test_accepts_closed_dispatch_issue_after_gateway_terminal_result(self):
        data = fixture()
        data["dispatch_issue"]["state"] = "closed"
        self.assertEqual(validate_attestation(**data), ACTOR_ID)

    def test_rejects_permission_result_without_admin_evidence(self):
        data = fixture()
        data["permission_comments"][0]["body"] = data["permission_comments"][0]["body"].replace('"permission": "admin"', '"permission": "write"')
        with self.assertRaisesRegex(ValueError, "does not prove admin access"):
            validate_attestation(**data)

    def test_rejects_dispatch_result_for_wrong_workflow_path(self):
        data = fixture()
        data["dispatch_comments"][0]["body"] = data["dispatch_comments"][0]["body"].replace(
            ".github/workflows/initialize-template.yml", ".github/workflows/other.yml"
        )
        with self.assertRaisesRegex(ValueError, "exact initialization workflow"):
            validate_attestation(**data)

    def test_rejects_dispatch_result_for_another_target_run(self):
        with self.assertRaisesRegex(ValueError, "exact initialization workflow run and SHA"):
            self.validate(dispatched_run_id=999)

    def test_rejects_stale_permission_issue(self):
        data = fixture(permission_age_seconds=960)
        with self.assertRaisesRegex(ValueError, "15-minute freshness"):
            validate_attestation(**data)

    def test_rejects_result_comment_authored_by_a_different_bot(self):
        data = fixture()
        data["permission_comments"][0]["user"]["login"] = "another-app[bot]"
        with self.assertRaisesRegex(ValueError, "author does not match"):
            validate_attestation(**data)

    def test_rejects_github_actions_bot_as_gateway_result_author(self):
        data = fixture()
        data["permission_comments"][0]["user"]["login"] = "github-actions[bot]"
        with self.assertRaisesRegex(ValueError, "author does not match"):
            validate_attestation(**data)

    def test_rejects_duplicate_result_attestations(self):
        data = fixture()
        data["dispatch_comments"].append(dict(data["dispatch_comments"][0]))
        with self.assertRaisesRegex(ValueError, "exactly one"):
            validate_attestation(**data)


class GatewayIssueResultPollingTests(unittest.TestCase):
    def test_accepts_terminal_dispatch_result_while_dispatch_issue_is_open(self):
        open_issue = {"number": 600, "state": "open"}
        comments = [result_comment(
            DISPATCH_REQUEST_ID, "dispatched", 124,
            {
                "protocol_version": 1,
                "request_id": DISPATCH_REQUEST_ID,
                "operation": "workflow.dispatch",
                "repository": TARGET,
                "capability_id": "GH-001",
                "status": "dispatched",
                "data": {"run_id": 124},
            },
        )]
        with patch.object(MODULE, "_json_request", side_effect=[
            (open_issue, {}), (comments, {}),
        ]):
            issue_result, observed_comments, run_id = MODULE._wait_for_issue_result(
                GATEWAY, 600, DISPATCH_REQUEST_ID, ACTOR_ID, "dispatched",
                require_closed=False,
            )
        self.assertEqual(issue_result["state"], "open")
        self.assertEqual(observed_comments, comments)
        self.assertEqual(run_id, 124)

    def test_permission_result_waits_until_permission_issue_is_closed(self):
        open_issue = {"number": 588, "state": "open"}
        closed_issue = {"number": 588, "state": "closed"}
        comments = [result_comment(
            PERMISSION_REQUEST_ID, "ok", 123,
            {
                "protocol_version": 1,
                "request_id": PERMISSION_REQUEST_ID,
                "operation": "rest.request",
                "repository": TARGET,
                "capability_id": "GH-003",
                "status": "ok",
                "data": {"permission": "admin"},
            },
        )]
        with patch.object(MODULE, "_json_request", side_effect=[
            (open_issue, {}), (comments, {}),
            (closed_issue, {}), (comments, {}),
        ]), patch.object(MODULE.time, "sleep"):
            issue_result, observed_comments, run_id = MODULE._wait_for_issue_result(
                GATEWAY, 588, PERMISSION_REQUEST_ID, ACTOR_ID, "ok",
                require_closed=True,
            )
        self.assertEqual(issue_result["state"], "closed")
        self.assertEqual(observed_comments, comments)
        self.assertEqual(run_id, 123)


if __name__ == "__main__":
    unittest.main()
