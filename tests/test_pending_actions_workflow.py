from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/pending-actions.yml"
MANUAL_WORKFLOW = ROOT / ".github/workflows/pending-actions-manual.yml"


class PendingActionsWorkflowTests(unittest.TestCase):
    def test_event_and_manual_refresh_jobs_share_latest_pending_wins_concurrency(self):
        for path in (WORKFLOW, MANUAL_WORKFLOW):
            text = path.read_text(encoding="utf-8")
            with self.subTest(workflow=path.name):
                self.assertIn("group: pending-actions-${{ github.repository }}", text)
                self.assertIn("queue: single", text)
                self.assertIn("cancel-in-progress: false", text)
                self.assertNotIn("concurrency:\n  group: pending-actions", text)

    def test_event_workflow_uses_labeled_issue_storage_and_never_writes_a_branch(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("issues: write", text)
        self.assertIn("'bootstrap:state'", text)
        self.assertIn("labeled Issue snapshot", text)
        self.assertNotIn("contents: write", text)
        self.assertNotIn("bootstrap-agent-state", text)
        self.assertNotIn("git/ref", text)

    def test_state_issue_events_are_excluded_to_prevent_refresh_loops(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("github.event.action", text)
        self.assertIn("deleted", text)
        self.assertIn("bootstrap:state", text)
        self.assertIn("issues:", text)
        self.assertNotIn("issue_comment:", text)

    def test_agent_preflight_fails_closed_on_ambiguous_or_unknown_relationships(self):
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        recovery = (ROOT / "docs/architecture/pending-work-recovery.md").read_text(encoding="utf-8")
        for source, text in (("agent guidance", guidance), ("recovery contract", recovery)):
            with self.subTest(source=source):
                self.assertIn("relationship_status", text)
                self.assertIn("ambiguous", text)
                self.assertIn("do not", text.lower())
                self.assertIn("unknown", text)
                self.assertIn("claim_status", text)

    def test_workflow_summaries_use_printf_without_shell_backtick_substitution(self):
        for path in (WORKFLOW, MANUAL_WORKFLOW):
            text = path.read_text(encoding="utf-8")
            with self.subTest(workflow=path.name):
                self.assertIn("printf '%s\\n'", text)
                self.assertNotRegex(text, r'echo \"[^\"]*`')

    def test_pending_action_generator_uses_datetime_utc_alias(self):
        source = (ROOT / "scripts/github-repository-bootstrap/pending_actions.py").read_text(encoding="utf-8")
        self.assertIn("from datetime import UTC, datetime", source)
        self.assertIn("datetime.now(UTC)", source)
        self.assertNotIn("timezone.utc", source)

    def test_event_workflow_has_no_manual_input_context(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("workflow_dispatch:", text)
        self.assertNotIn("inputs.", text)
        self.assertNotIn("run-name:", text)

    def test_event_workflow_rebuilds_from_trusted_default_branch_and_has_repair_triggers(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("pull_request_target:", text)
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", text)
        self.assertNotIn("github.event.pull_request.head.sha", text)
        self.assertIn("pending_actions.py", text)
        self.assertIn("delete:", text)
        self.assertIn("schedule:", text)
        self.assertIn("\n  create:", text)
        self.assertIn("\n  push:", text)
        self.assertIn("contains(github.event.ref, 'issue-')", text)
        self.assertIn('cron: "17,47 * * * *"', text)
        self.assertIn("Pending-work helper is not present", text)
        self.assertIn("paths:", text)

    def test_pending_actions_helper_respects_the_adopter_line_limit(self):
        source = (ROOT / "scripts/github-repository-bootstrap/pending_actions.py").read_text(encoding="utf-8")
        violations = [
            (number, len(line))
            for number, line in enumerate(source.splitlines(), start=1)
            if len(line) > 100
        ]
        self.assertEqual(violations, [])
    def test_manual_workflow_declares_gateway_request_id_and_exact_run_name(self):
        text = MANUAL_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("request_id:", text)
        self.assertIn("required: true", text)
        self.assertIn("run-name: Pending work index refresh ${{ inputs.request_id }}", text)
        self.assertIn("pending_actions.py", text)
        self.assertNotIn("pull_request_target:", text)
        self.assertNotIn("\n  issues:", text)
        self.assertNotIn("\n  push:", text)

    def test_both_workflows_have_minimum_scoped_permissions(self):
        for path in (WORKFLOW, MANUAL_WORKFLOW):
            text = path.read_text(encoding="utf-8")
            permissions = text.split("    permissions:", 1)[1].split("    steps:", 1)[0]
            with self.subTest(workflow=path.name):
                self.assertIn("contents: read", permissions)
                self.assertIn("issues: write", permissions)
                self.assertIn("pull-requests: read", permissions)
                self.assertNotIn("checks:", permissions)
                self.assertNotIn("administration:", permissions)

    def test_agent_preflight_requires_deterministic_atomic_claim_and_pr_reuse(self):
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        recovery = (ROOT / "docs/architecture/pending-work-recovery.md").read_text(encoding="utf-8")
        for source in (guidance, recovery):
            self.assertIn("<type>/issue-N", source)
            self.assertIn("issue-N-recovery-K", source)
            self.assertNotIn("work/issue-N-execution", source)
            self.assertIn("atomic", source.lower())
            self.assertIn("already-exists", source)
            self.assertIn("head/base", source)

    def test_snapshot_query_includes_closed_issues_for_orphan_detection_and_state_reopen(self):
        source = (ROOT / "scripts/github-repository-bootstrap/pending_actions.py").read_text(encoding="utf-8")
        self.assertIn("issues(states:[OPEN,CLOSED]", source)
        self.assertIn('status = "orphaned"', source)
        self.assertIn('patch["state"] = "open"', source)


if __name__ == "__main__":
    unittest.main()
