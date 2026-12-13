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

    def test_workflow_rebuilds_from_trusted_default_branch_and_not_pr_head(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("pull_request_target:", text)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", text)
        self.assertNotIn("github.event.pull_request.head.sha", text)
        self.assertIn("pending_actions.py", text)
        self.assertIn("github.event.ref_type == 'branch'", text)
        self.assertIn("paths-ignore:", text)
        self.assertIn(".github/agent-state/**", text)

    def test_workflow_has_event_and_scheduled_repair_triggers(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        for event in ("pull_request_review:", "check_suite:", "issues:", "issue_comment:", "delete:", "schedule:", "workflow_dispatch:"):
            self.assertIn(event, text)
        self.assertIn('cron: "17,47 * * * *"', text)

    def test_workflow_has_minimum_scoped_permissions(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        permissions = text.split("    permissions:", 1)[1].split("    steps:", 1)[0]
        self.assertIn("contents: write", permissions)
        self.assertIn("issues: read", permissions)
        self.assertIn("pull-requests: read", permissions)
        self.assertIn("checks: read", permissions)
        self.assertNotIn("administration:", permissions)


if __name__ == "__main__":
    unittest.main()
