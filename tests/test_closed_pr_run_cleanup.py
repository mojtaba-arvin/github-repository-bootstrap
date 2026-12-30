from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/bootstrap-cancel-closed-pr-runs.yml"


class ClosedPullRequestRunCleanupTests(unittest.TestCase):
    def test_cleanup_is_triggered_only_by_closed_pull_requests(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("pull_request:", text)
        self.assertIn("types: [closed]", text)
        self.assertNotIn("push:", text)
        self.assertNotIn("schedule:", text)

    def test_cleanup_has_minimal_permissions_and_paginates_run_metadata(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("actions: write", text)
        self.assertIn("pull-requests: read", text)
        self.assertIn("github.paginate(", text)
        self.assertIn('event: "pull_request"', text)
        self.assertIn("(run.pull_requests || []).some((pull) => pull.number === pullNumber)", text)

    def test_cleanup_excludes_itself_and_only_cancels_active_runs(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("run.id !== context.runId", text)
        self.assertIn('new Set(["queued", "in_progress", "waiting", "pending"])', text)
        self.assertIn("github.rest.actions.cancelWorkflowRun", text)

    def test_cleanup_rechecks_live_pr_state_before_each_cancellation(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("const getPull = async () =>", text)
        self.assertIn('if (currentPull.state !== "closed")', text)
        self.assertIn("currentPull = await getPull();", text)
        self.assertIn("Stopping cancellation; PR #", text)

    def test_cleanup_refreshes_run_metadata_and_counts_actual_cancellations(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("github.rest.actions.getWorkflowRun", text)
        self.assertIn("const stillTargetsPull =", text)
        self.assertIn("if (!active.has(currentRun.status) || !stillTargetsPull)", text)
        self.assertIn("cancelled += 1", text)
        self.assertIn("Cancelled ${cancelled} active validation run(s)", text)


if __name__ == "__main__":
    unittest.main()
