from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINNED_ACTION = re.compile(r"^uses:\s+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\s*$", re.MULTILINE)


class WorkflowSecurityTests(unittest.TestCase):
    def test_every_shipped_workflow_declares_top_level_permissions(self):
        for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
            content = path.read_text(encoding="utf-8")
            with self.subTest(workflow=path.name):
                self.assertRegex(content, r"(?m)^permissions:\s*$")

    def test_branch_name_enforcement_is_serialized_and_bounded(self):
        content = (ROOT / ".github/workflows/branch-name-enforcement.yml").read_text(encoding="utf-8")
        self.assertIn("concurrency:", content)
        self.assertIn("github.event.pull_request.head.ref || github.ref", content)
        self.assertIn("cancel-in-progress: false", content)
        self.assertIn("timeout-minutes: 5", content)

    def test_all_third_party_action_references_are_immutable_full_shas(self):
        for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
            content = path.read_text(encoding="utf-8")
            action_lines = [line for line in content.splitlines() if re.match(r"\s*-?\s*uses:", line)]
            with self.subTest(workflow=path.name):
                for line in action_lines:
                    self.assertRegex(line.strip(), r"^-?\s*uses:\s+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\s*$")

    def test_policy_workflow_uses_read_only_token_and_pinned_actions(self):
        content = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", content)
        self.assertNotIn("contents: write", content)
        self.assertIn("  publish-pr-gate-status:", content)
        self.assertIn("      statuses: write", content)
        self.assertIn("HEAD_SHA: ${{ github.event.pull_request.head.sha }}", content)
        self.assertIn('if: always() && github.event_name == \'pull_request\'', content)
        self.assertIn('gh api --method POST "repos/${REPO}/statuses/${HEAD_SHA}"', content)
        self.assertNotIn("issues: write", content)
        self.assertNotIn("pull-requests: write", content)
        self.assertNotIn("actions/checkout@v4", content)
        self.assertNotIn("actions/setup-python@v5", content)

    def test_task_workflow_uses_ephemeral_personal_owner_policy_overlay(self):
        content = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        self.assertIn("Build ephemeral Task-v1 policy for the authenticated Personal repository owner", content)
        self.assertEqual(content.count("BEGIN BOOTSTRAP-MANAGED TASK OWNER OVERLAY"), 1)
        self.assertEqual(content.count("END BOOTSTRAP-MANAGED TASK OWNER OVERLAY"), 1)
        self.assertIn("REPOSITORY_OWNER_ID: ${{ github.event.repository.owner.id }}", content)
        self.assertIn("REPOSITORY_OWNER_TYPE: ${{ github.event.repository.owner.type }}", content)
        self.assertIn("--policy policy/.github/agent-policy.json", content)
        self.assertIn("--output \"$RUNNER_TEMP/agent-policy.runtime.json\"", content)
        self.assertIn("GATEWAY_POLICY_PATH: ${{ steps.policy-path.outputs.path }}", content)
        self.assertNotIn("GATEWAY_POLICY_PATH: policy/.github/agent-policy.json", content)
        self.assertLess(
            content.index("Verify central Gateway dispatch provenance"),
            content.index("Build ephemeral Task-v1 policy for the authenticated Personal repository owner"),
        )
        self.assertLess(
            content.index("Build ephemeral Task-v1 policy for the authenticated Personal repository owner"),
            content.index("Resolve Task-v1 policy path after optional Bootstrap overlay"),
        )
        self.assertLess(
            content.index("Resolve Task-v1 policy path after optional Bootstrap overlay"),
            content.index("Authenticate actor, validate task, and require a merged source commit"),
        )
        self.assertIn("Capture canonical Task-v1 policy digest before any runtime overlay", content)
        self.assertIn("python gateway-src/scripts/resolve_task_policy_path.py resolve", content)
        import json
        policy = json.loads((ROOT / ".github/agent-policy.json").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["trusted_actor_ids"], [])
        self.assertEqual(manifest["identity"]["trusted_actor_ids"], [])

    def test_task_workflow_keeps_gateway_requester_separate_from_gateway_app_actor(self):
        content = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        self.assertIn("GATEWAY_ACTOR_ID: ${{ github.event_name == 'workflow_dispatch' && inputs.gateway_requester_id || github.actor_id }}", content)
        helper = (ROOT / "scripts/github-repository-bootstrap/task_owner_authorization.py").read_text(encoding="utf-8")
        self.assertIn('if event_name == "workflow_dispatch":', helper)
        self.assertIn("actor_id = positive_id(gateway_requester_id)", helper)
        self.assertNotIn("TASK_BODY", helper)

    def test_task_workflow_never_receives_write_permissions(self):
        content = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        self.assertNotIn("contents: write", content)
        self.assertNotIn("pull-requests: write", content)
        self.assertNotIn("issues: write", content)
        self.assertNotIn("id-token: write", content)

    def test_task_workflow_excludes_gateway_inbox_requests(self):
        content = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        guard = "!startsWith(github.event.issue.body || '', 'gateway-request:v1')"
        self.assertEqual(content.count(guard), 2)

    def test_task_workflow_does_not_receive_repository_secrets(self):
        content = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        self.assertNotIn("secrets.", content)
        self.assertNotIn("pull_request_target", content)

    def test_only_initialization_and_snapshot_jobs_have_repository_write_permissions(self):
        initialization = (ROOT / ".github/workflows/initialize-template.yml").read_text(encoding="utf-8")
        self.assertEqual(initialization.count("contents: write"), 1)
        self.assertEqual(initialization.count("issues: write"), 1)
        self.assertEqual(initialization.count("pull-requests: write"), 1)
        self.assertIn("persist-credentials: false", initialization)

        for workflow_name in ("pending-actions.yml", "pending-actions-manual.yml"):
            snapshot = (ROOT / ".github/workflows" / workflow_name).read_text(encoding="utf-8")
            with self.subTest(workflow=workflow_name):
                self.assertNotIn("contents: write", snapshot)
                self.assertEqual(snapshot.count("issues: write"), 1)
                self.assertNotIn("pull-requests: write", snapshot)
                self.assertNotIn("administration: write", snapshot)
                self.assertIn("contents: read", snapshot)
                self.assertIn("queue: single", snapshot)
                self.assertIn("cancel-in-progress: false", snapshot)
        event_workflow = (ROOT / ".github/workflows/pending-actions.yml").read_text(encoding="utf-8")
        self.assertNotIn("pull_request_target:", event_workflow)
        self.assertNotIn("pull_request:", event_workflow)
        self.assertNotIn("github.event.pull_request.head.sha", event_workflow)
        manual_workflow = (ROOT / ".github/workflows/pending-actions-manual.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", manual_workflow)
        self.assertNotIn("pull_request_target:", manual_workflow)


if __name__ == "__main__":
    unittest.main()
