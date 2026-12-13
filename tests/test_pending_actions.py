from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from pending_actions import SnapshotError, build_snapshot  # noqa: E402


class PendingActionsSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.repo = {"defaultBranchRef": {"name": "main", "target": {"oid": "a" * 40}}}

    def test_includes_open_prs_and_summarizes_checks_and_review_state(self):
        snapshot = build_snapshot(
            "example/project",
            self.repo,
            [{
                "number": 17, "title": "Add feature",
                "url": "https://github.com/example/project/pull/17",
                "updatedAt": "2026-12-13T10:00:00Z", "isDraft": False,
                "headRefName": "feat/issue-12-add-feature", "headRefOid": "b" * 40,
                "baseRefName": "main", "baseRefOid": "a" * 40,
                "mergeStateStatus": "BLOCKED", "reviewDecision": "REVIEW_REQUIRED",
                "statusCheckRollup": {"state": "PENDING"},
                "autoMergeRequest": {"enabledAt": "2026-12-13T10:00:30Z", "mergeMethod": "SQUASH"},
                "closingIssuesReferences": {"nodes": [{"number": 12}]},
            }],
            [{"number": 12, "title": "Add feature",
              "url": "https://github.com/example/project/issues/12",
              "updatedAt": "2026-12-13T09:00:00Z", "assignees": {"nodes": []}}],
            [],
            {"pull_requests": True, "issues": True, "branches": True},
            generated_at="2026-12-13T10:01:00Z", run_id="123", run_attempt="1",
            event_name="pull_request_target", event_action="opened",
        )
        self.assertEqual(len(snapshot["open_pull_requests"]), 1)
        pr = snapshot["open_pull_requests"][0]
        self.assertEqual(pr["checks_state"], "PENDING")
        self.assertEqual(pr["review_decision"], "REVIEW_REQUIRED")
        self.assertEqual(pr["auto_merge"], {"enabled_at": "2026-12-13T10:00:30Z", "merge_method": "SQUASH"})
        self.assertEqual(snapshot["active_issues"][0]["number"], 12)
        self.assertEqual(snapshot["source"]["default_branch_sha"], "a" * 40)

    def test_active_issue_is_included_when_assigned_or_has_issue_branch(self):
        issues = [
            {"number": 2, "title": "Assigned", "url": "u2", "updatedAt": "2026-12-13T09:00:00Z",
             "assignees": {"nodes": [{"login": "maintainer"}]}},
            {"number": 3, "title": "Branch work", "url": "u3", "updatedAt": "2026-12-13T08:00:00Z",
             "assignees": {"nodes": []}},
            {"number": 4, "title": "Unstarted backlog", "url": "u4", "updatedAt": "2026-12-13T07:00:00Z",
             "assignees": {"nodes": []}},
        ]
        refs = [{"name": "feat/issue-3-add-branch", "target": {"oid": "c" * 40}}]
        snapshot = build_snapshot(
            "example/project", self.repo, [], issues, refs,
            {"pull_requests": True, "issues": True, "branches": True},
            generated_at="2026-12-13T10:01:00Z", run_id=None, run_attempt=None,
            event_name="schedule", event_action=None,
        )
        self.assertEqual({item["number"] for item in snapshot["active_issues"]}, {2, 3})

    def test_partial_coverage_is_explicit_and_does_not_create_global_complete_flag(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [],
            {"pull_requests": False, "issues": True, "branches": False},
            generated_at="2026-12-13T10:01:00Z", run_id=None, run_attempt=None,
            event_name="schedule", event_action=None,
        )
        self.assertFalse(snapshot["consistency"]["coverage"]["pull_requests"]["complete"])
        self.assertFalse(snapshot["consistency"]["coverage"]["branches"]["complete"])
        self.assertNotIn("complete", snapshot)
        self.assertIn("Missing entries are not proof", " ".join(snapshot["consistency"]["limitations"]))

    def test_rejects_missing_default_branch_evidence(self):
        with self.assertRaisesRegex(SnapshotError, "Default branch"):
            build_snapshot(
                "example/project", {"defaultBranchRef": None}, [], [], [],
                {"pull_requests": True, "issues": True, "branches": True},
                generated_at="2026-12-13T10:01:00Z", run_id=None, run_attempt=None,
                event_name="schedule", event_action=None,
            )


if __name__ == "__main__":
    unittest.main()
