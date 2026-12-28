from __future__ import annotations

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/github-repository-bootstrap/bootstrap.sh"
TARGET = "mojtaba-arvin/github-repository-bootstrap"
GATEWAY = "mojtaba-arvin/github-agent-gateway"


def load_bootstrap_namespace():
    source = SCRIPT.read_text(encoding="utf-8")
    marker = "python3 - \"$@\" <<'PY'\n"
    start = source.index(marker) + len(marker)
    end = source.rfind("\nPY\n")
    if end <= start:
        raise AssertionError("could not locate the embedded Bootstrap Python program")
    namespace = {"__name__": "bootstrap_script_test", "__file__": str(SCRIPT)}
    exec(compile(source[start:end], str(SCRIPT), "exec"), namespace)
    return namespace


def gateway_result(method: str, data: dict):
    return {
        "capability_id": "GH-003",
        "data": {
            "data": data,
            "method": method,
            "path": "/actions/permissions/workflow",
        },
        "operation": "rest.request",
        "protocol_version": 1,
        "repository": TARGET,
        "request_id": "test-request-12345678",
        "status": "ok",
    }


class BootstrapActionsPermissionTests(unittest.TestCase):
    def manifest(self):
        return {"gateway": {"repository": GATEWAY, "visibility": "public"}}

    def test_gateway_request_uses_exact_gh003_request_and_terminal_result(self):
        namespace = load_bootstrap_namespace()
        calls = []
        comments = []

        def fake_api(method, path, payload=None, paginate=False):
            calls.append((method, path, payload, paginate))
            if method == "POST":
                self.assertEqual(path, f"repos/{GATEWAY}/issues")
                self.assertEqual(payload["title"].startswith("[Gateway Request] rest.request"), True)
                self.assertEqual(payload["labels"], ["gateway-request"])
                marker, encoded = payload["body"].split("\n", 1)
                self.assertEqual(marker, "gateway-request:v1")
                envelope = json.loads(encoded)
                self.assertEqual(envelope["schema_version"], 1)
                self.assertEqual(envelope["operation"], "rest.request")
                self.assertEqual(envelope["target"], {"repository": TARGET})
                self.assertEqual(envelope["params"], {
                    "method": "PUT",
                    "path": "/actions/permissions/workflow",
                    "body": {"can_approve_pull_request_reviews": True},
                })
                terminal = {
                    "capability_id": "GH-003",
                    "data": {
                        "data": {"can_approve_pull_request_reviews": True, "default_workflow_permissions": "read"},
                        "method": "PUT",
                        "path": "/actions/permissions/workflow",
                    },
                    "operation": "rest.request",
                    "protocol_version": 1,
                    "repository": TARGET,
                    "request_id": envelope["request_id"],
                    "status": "ok",
                }
                comments.append({
                    "body": (
                        "gateway-result:v1\n\n"
                        f"Request: {envelope['request_id']}\n"
                        "Status: ok\n\nJSON result:\n"
                        + json.dumps(terminal)
                    )
                })
                return {"number": 18699, "html_url": f"https://github.com/{GATEWAY}/issues/18699"}
            self.assertEqual(method, "GET")
            self.assertEqual(path, f"repos/{GATEWAY}/issues/18699/comments?per_page=100")
            self.assertTrue(paginate)
            return comments

        namespace["api"] = fake_api
        result = namespace["gateway_actions_permissions_request"](
            GATEWAY,
            TARGET,
            "public",
            "PUT",
            is_private=False,
            body={"can_approve_pull_request_reviews": True},
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual([call[0] for call in calls], ["POST", "GET"])

    def test_disabled_setting_is_enabled_and_read_back_without_broadening(self):
        namespace = load_bootstrap_namespace()
        calls = []
        states = [
            {"can_approve_pull_request_reviews": False, "default_workflow_permissions": "read"},
            {},
            {"can_approve_pull_request_reviews": True, "default_workflow_permissions": "read"},
        ]

        def fake_request(_gateway, _target, _visibility, method, *, is_private, body=None):
            calls.append((method, body, is_private))
            data = states.pop(0)
            return gateway_result(method, data)

        namespace["gateway_actions_permissions_request"] = fake_request
        result = namespace["ensure_actions_pr_creation_permission"](TARGET, self.manifest(), False)
        self.assertTrue(result["can_approve_pull_request_reviews"])
        self.assertEqual(result["default_workflow_permissions"], "read")
        self.assertEqual([call[0] for call in calls], ["GET", "PUT", "GET"])
        self.assertEqual(calls[1][1], {"can_approve_pull_request_reviews": True})
        self.assertTrue(all(call[2] is False for call in calls))

    def test_already_enabled_setting_is_a_noop(self):
        namespace = load_bootstrap_namespace()
        calls = []

        def fake_request(_gateway, _target, _visibility, method, *, is_private, body=None):
            calls.append((method, body))
            return gateway_result(method, {
                "can_approve_pull_request_reviews": True,
                "default_workflow_permissions": "read",
            })

        namespace["gateway_actions_permissions_request"] = fake_request
        result = namespace["ensure_actions_pr_creation_permission"](TARGET, self.manifest(), False)
        self.assertTrue(result["can_approve_pull_request_reviews"])
        self.assertEqual(calls, [("GET", None)])

    def test_missing_administration_write_fails_closed_with_manual_action(self):
        namespace = load_bootstrap_namespace()

        def fake_request(_gateway, _target, _visibility, method, *, is_private, body=None):
            if method == "PUT":
                raise RuntimeError("HTTP 403: Resource not accessible by integration")
            return gateway_result(method, {
                "can_approve_pull_request_reviews": False,
                "default_workflow_permissions": "read",
            })

        namespace["gateway_actions_permissions_request"] = fake_request
        with self.assertRaisesRegex(RuntimeError, "Administration:write") as caught:
            namespace["ensure_actions_pr_creation_permission"](TARGET, self.manifest(), False)
        self.assertIn("Settings > Actions > General > Workflow permissions", str(caught.exception))
        self.assertIn("Allow GitHub Actions to create and approve pull requests", str(caught.exception))

    def test_missing_administration_read_fails_closed_with_exact_permission(self):
        namespace = load_bootstrap_namespace()

        def fake_request(*_args, **_kwargs):
            raise RuntimeError("HTTP 403: Resource not accessible by integration")

        namespace["gateway_actions_permissions_request"] = fake_request
        with self.assertRaisesRegex(RuntimeError, "Administration:read"):
            namespace["ensure_actions_pr_creation_permission"](TARGET, self.manifest(), False)

    def test_readback_mismatch_fails_closed(self):
        namespace = load_bootstrap_namespace()
        reads = 0

        def fake_request(_gateway, _target, _visibility, method, *, is_private, body=None):
            nonlocal reads
            if method == "PUT":
                return gateway_result(method, {})
            reads += 1
            return gateway_result(method, {
                "can_approve_pull_request_reviews": False,
                "default_workflow_permissions": "read",
            })

        namespace["gateway_actions_permissions_request"] = fake_request
        with self.assertRaisesRegex(RuntimeError, "read-back mismatch"):
            namespace["ensure_actions_pr_creation_permission"](TARGET, self.manifest(), False)
        self.assertEqual(reads, 2)

    def test_unrelated_default_workflow_permission_is_never_changed(self):
        namespace = load_bootstrap_namespace()
        reads = 0

        def fake_request(_gateway, _target, _visibility, method, *, is_private, body=None):
            nonlocal reads
            if method == "PUT":
                return gateway_result(method, {})
            reads += 1
            return gateway_result(method, {
                "can_approve_pull_request_reviews": reads > 1,
                "default_workflow_permissions": "read" if reads == 1 else "write",
            })

        namespace["gateway_actions_permissions_request"] = fake_request
        with self.assertRaisesRegex(RuntimeError, "changed default_workflow_permissions"):
            namespace["ensure_actions_pr_creation_permission"](TARGET, self.manifest(), False)

    def test_private_target_is_never_sent_to_public_gateway(self):
        namespace = load_bootstrap_namespace()
        calls = []

        def fake_api(*_args, **_kwargs):
            calls.append(True)
            raise AssertionError("Gateway must not receive private target identifiers")

        namespace["api"] = fake_api
        with self.assertRaisesRegex(RuntimeError, "refusing to disclose a private target repository"):
            namespace["gateway_actions_permissions_request"](
                GATEWAY, TARGET, "public", "GET", is_private=True
            )
        self.assertEqual(calls, [])

    def test_apply_reconciles_actions_permission_before_other_admin_writes(self):
        source = SCRIPT.read_text(encoding="utf-8")
        apply = source.split("if not args.apply:", 1)[1]
        apply = apply.split('if __name__ == "__main__":', 1)[0]
        self.assertLess(
            apply.index("ensure_actions_pr_creation_permission(repo, manifest, target_private)"),
            apply.index("ensure_tag_ruleset(repo, app_id, True)"),
        )
        self.assertNotIn('api("PUT", f"repos/{repo}/actions/permissions/workflow"', source)
        self.assertNotIn('"can_approve_pull_request_reviews": False', source)
        self.assertIn('"can_approve_pull_request_reviews": True', source)
        self.assertIn('final_actions.get("can_approve_pull_request_reviews") is True', source)


if __name__ == "__main__":
    unittest.main()
