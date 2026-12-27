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

    def test_http_errors_expose_safe_status_and_rate_limit_diagnostics(self):
        error = MODULE.urllib.error.HTTPError(
            "https://api.github.com/repos/example/gateway", 403, "Forbidden",
            {"X-RateLimit-Remaining": "0", "Retry-After": "30", "X-GitHub-Request-Id": "safe-request-id"},
            None,
        )
        with patch.object(MODULE.urllib.request, "urlopen", side_effect=error):
            with self.assertRaisesRegex(ValueError, "http_status=403; rate_limit_remaining=0; retry_after=30; request_id=safe-request-id"):
                MODULE._json_request("https://api.github.com/repos/example/gateway")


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

    def test_rejects_result_comment_from_a_different_bot(self):
        data = fixture()
        data["dispatch_comments"][0]["user"]["login"] = "github-actions[bot]"
        with self.assertRaisesRegex(ValueError, "author does not match its exact attested App identity"):
            validate_attestation(**data)

    def test_rejects_duplicate_result_attestations(self):
        data = fixture()
        data["dispatch_comments"].append(dict(data["dispatch_comments"][0]))
        with self.assertRaisesRegex(ValueError, "exactly one"):
            validate_attestation(**data)


class GatewayTerminalEvidenceTests(unittest.TestCase):
    def test_wait_for_issue_result_waits_until_permission_issue_is_closed(self):
        data = fixture()
        open_issue = dict(data["permission_issue"], state="open")
        with patch.object(MODULE, "_json_request", side_effect=[
            (open_issue, {}), (data["permission_comments"], {}),
            (data["permission_issue"], {}), (data["permission_comments"], {}),
        ]), patch.object(MODULE.time, "sleep") as sleep:
            issue_result, comments, run_id = MODULE._wait_for_issue_result(
                GATEWAY, 588, PERMISSION_REQUEST_ID, ACTOR_ID, "ok", require_closed=True
            )
        self.assertEqual(issue_result["state"], "closed")
        self.assertEqual(comments, data["permission_comments"])
        self.assertEqual(run_id, 123)
        sleep.assert_called_once_with(2)

    def test_wait_for_apply_run_waits_until_terminal(self):
        pending = {"id": 123, "status": "in_progress"}
        completed = {
            "id": 123, "path": ".github/workflows/gateway-inbox-apply.yml",
            "event": "workflow_dispatch", "status": "completed", "conclusion": "success",
        }
        with patch.object(MODULE, "_json_request", side_effect=[(pending, {}), (completed, {})]), patch.object(MODULE.time, "sleep") as sleep:
            result = MODULE._wait_for_apply_run(GATEWAY, 123)
        self.assertEqual(result, completed)
        sleep.assert_called_once_with(2)

    def test_apply_run_requires_exact_id_path_event_and_successful_terminal_state(self):
        valid = {
            "id": 123, "path": ".github/workflows/gateway-inbox-apply.yml",
            "event": "workflow_dispatch", "status": "completed", "conclusion": "success",
        }
        self.assertTrue(MODULE._valid_apply_run(valid, 123))
        for field, value in (
            ("id", 124), ("path", ".github/workflows/other.yml"),
            ("event", "push"), ("status", "in_progress"), ("conclusion", "failure"),
        ):
            with self.subTest(field=field):
                invalid = dict(valid)
                invalid[field] = value
                self.assertFalse(MODULE._valid_apply_run(invalid, 123))

    def test_gateway_app_identity_requires_exact_bot_login_and_numeric_id(self):
        app_user = {"login": APP_LOGIN, "id": APP_ID, "type": "Bot"}
        self.assertTrue(MODULE._valid_gateway_app_identity(app_user, APP_SLUG, APP_ID))
        self.assertFalse(MODULE._valid_gateway_app_identity(app_user, APP_SLUG, APP_ID + 1))
        self.assertFalse(MODULE._valid_gateway_app_identity(
            {"login": APP_LOGIN, "id": APP_ID, "type": "User"}, APP_SLUG, APP_ID
        ))


if __name__ == "__main__":
    unittest.main()
