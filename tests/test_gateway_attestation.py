from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "gateway_attestation", ROOT / "scripts/github-repository-bootstrap/gateway_attestation.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
validate_attestation = MODULE.validate_attestation

GATEWAY = "mojtaba-arvin/github-agent-gateway"
TARGET = "mojtaba-arvin/github-repository-bootstrap"
ACTOR = "mojtaba-arvin"
ACTOR_ID = 6056661
APP_SLUG = "example-gateway"
APP_LOGIN = APP_SLUG + "[bot]"
APP_ID = 987654
REQUEST_ID = "gateway-20261209-bootstrap-owner-role-01"
SHA = "a" * 40


def fixture(permission="admin", *, actor_id=ACTOR_ID, actor_login=ACTOR, dispatcher=APP_LOGIN,
            dispatcher_id=APP_ID, target=TARGET, fork=False, current_sha=SHA, run_conclusion="success"):
    envelope = {
        "schema_version": 1,
        "request_id": REQUEST_ID,
        "operation": "rest.request",
        "target": {"repository": TARGET},
        "params": {"method": "GET", "path": f"/collaborators/{ACTOR}/permission"},
    }
    result = {
        "protocol_version": 1,
        "request_id": REQUEST_ID,
        "operation": "rest.request",
        "repository": TARGET,
        "capability_id": "GH-003",
        "status": "ok",
        "data": {
            "method": "GET",
            "path": f"/collaborators/{ACTOR}/permission",
            "data": {
                "permission": permission,
                "role_name": permission,
                "user": {"login": ACTOR, "id": ACTOR_ID},
            },
        },
    }
    comment = (
        "gateway-result:v1\n\n"
        f"Request: {REQUEST_ID}\n"
        f"Actor ID: {ACTOR_ID}\n"
        f"Gateway App: {APP_LOGIN}\n"
        "Status: ok\n"
        f"Workflow run: https://github.com/{GATEWAY}/actions/runs/123\n\n"
        "JSON result:\n" + json.dumps(result)
    )
    return {
        "gateway_repository": GATEWAY,
        "gateway_repo": {"full_name": GATEWAY, "visibility": "public", "default_branch": "main"},
        "issue": {
            "number": 588,
            "state": "closed",
            "repository_url": f"https://api.github.com/repos/{GATEWAY}",
            "user": {"login": actor_login, "id": actor_id, "type": "User"},
            "body": "gateway-request:v1\n" + json.dumps(envelope),
        },
        "comments": [{
            "user": {"login": "github-actions[bot]", "type": "Bot"},
            "body": comment,
        }],
        "policy": {"owner": "mojtaba-arvin", "trusted_actor_ids": [ACTOR_ID]},
        "apply_run": {
            "id": 123,
            "path": ".github/workflows/gateway-inbox-apply.yml",
            "event": "workflow_dispatch",
            "status": "completed",
            "conclusion": run_conclusion,
        },
        "app_user": {"login": APP_LOGIN, "id": APP_ID, "type": "Bot"},
        "target_repo": {
            "full_name": target,
            "visibility": "public",
            "fork": fork,
            "default_branch": "main",
            "owner": {"type": "Organization", "login": "example-org"},
        },
        "target_repository": TARGET,
        "default_branch": "main",
        "current_default_sha": current_sha,
        "ref": "refs/heads/main",
        "workflow_sha": SHA,
        "actor_login": ACTOR,
        "actor_id": ACTOR_ID,
        "workflow_actor": dispatcher,
        "workflow_actor_id": dispatcher_id,
    }


class GatewayInitializationAttestationTests(unittest.TestCase):
    def validate(self, **overrides):
        data = fixture(**overrides)
        return validate_attestation(**data)

    def test_accepts_verified_organization_admin_from_exact_gateway_app(self):
        self.assertEqual(self.validate(), ACTOR_ID)

    def test_rejects_non_admin_effective_permission(self):
        with self.assertRaisesRegex(ValueError, "does not prove admin permission"):
            self.validate(permission="write")

    def test_rejects_untrusted_gateway_request_author(self):
        with self.assertRaisesRegex(ValueError, "not currently trusted"):
            data = fixture()
            data["policy"]["trusted_actor_ids"] = [999]
            validate_attestation(**data)

    def test_rejects_dispatch_from_a_different_app(self):
        with self.assertRaisesRegex(ValueError, "exact Gateway App"):
            self.validate(dispatcher="other-app[bot]", dispatcher_id=111)

    def test_rejects_forged_or_mismatched_permission_identity(self):
        with self.assertRaisesRegex(ValueError, "initiating human"):
            data = fixture()
            data["issue"]["user"]["id"] = 999
            validate_attestation(**data)

    def test_rejects_private_or_fork_targets_on_public_gateway(self):
        with self.assertRaisesRegex(ValueError, "public target"):
            data = fixture()
            data["target_repo"]["visibility"] = "private"
            validate_attestation(**data)
        with self.assertRaisesRegex(ValueError, "fork"):
            self.validate(fork=True)

    def test_rejects_stale_default_branch_sha(self):
        with self.assertRaisesRegex(ValueError, "exact current default-branch SHA"):
            self.validate(current_sha="b" * 40)

    def test_rejects_failed_or_wrong_gateway_apply_run(self):
        with self.assertRaisesRegex(ValueError, "did not complete successfully"):
            self.validate(run_conclusion="failure")
        with self.assertRaisesRegex(ValueError, "did not complete successfully"):
            data = fixture()
            data["apply_run"]["path"] = ".github/workflows/other.yml"
            validate_attestation(**data)

    def test_rejects_duplicate_result_attestations(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            data = fixture()
            data["comments"].append(dict(data["comments"][0]))
            validate_attestation(**data)


if __name__ == "__main__":
    unittest.main()
