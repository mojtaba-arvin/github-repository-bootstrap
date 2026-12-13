from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/pending-actions.yml"


class PendingActionsWorkflowTests(unittest.TestCase):
    def test_snapshot_workflow_uses_latest_pending_wins_only_for_its_job(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("group: pending-actions-${{ github.repository }}", text)
        self.assertIn("queue: single", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertNotIn("concurrency:\n  group: pending-actions", text)

    def test_workflow_uses_labeled_issue_storage_and_never_writes_a_branch(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("issues: write", text)
        self.assertIn("'bootstrap:state'", text)
        self.assertIn("labeled Issue snapshot", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("bootstrap-agent-state", text)
        self.assertNotIn("git/ref", text)

    def test_state_issue_events_are_excluded_to_prevent_refresh_loops(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("github.event_name == 'issues' && !contains(github.event.issue.labels.*.name, 'bootstrap:state')", text)
        self.assertIn("issues:", text)
        self.assertNotIn("issue_comment:", text)

    def test_workflow_rebuilds_from_trusted_default_branch_and_has_repair_triggers(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("pull_request_target:", text)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", text)
        self.assertNotIn("github.event.pull_request.head.sha", text)
        self.assertIn("pending_actions.py", text)
        self.assertIn("delete:", text)
        self.assertIn("schedule:", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("request_id:", text)
        self.assertIn("run-name: Pending work index refresh ${{ inputs.request_id }} ${{ github.run_id }}", text)
        self.assertNotIn("\n  push:", text)
        self.assertIn('cron: "17,47 * * * *"', text)

    def test_workflow_has_minimum_scoped_permissions(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        permissions = text.split("    permissions:", 1)[1].split("    steps:", 1)[0]
        self.assertIn("contents: read", permissions)
        self.assertIn("issues: write", permissions)
        self.assertIn("pull-requests: read", permissions)
        self.assertNotIn("checks:", permissions)
        self.assertNotIn("administration:", permissions)


if __name__ == "__main__":
    unittest.main()
