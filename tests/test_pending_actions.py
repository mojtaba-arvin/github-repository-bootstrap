from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from pending_actions import (  # noqa: E402
    STATE_LABEL,
    STATE_MARKER,
    SnapshotError,
    build_snapshot,
    publish_snapshot,
)


class PendingActionsSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.repo = {"nameWithOwner": "example/project"}
        self.coverage = {"pull_requests": True, "issues": True, "branches": True}

    def test_records_only_pr_identity_and_issue_links_needed_for_resume(self):
        snapshot = build_snapshot(
            "example/project",
            self.repo,
            [{
                "number": 17,
                "headRefName": "feat/issue-12-add-feature",
                "headRefOid": "b" * 40,
                "updatedAt": "2026-12-13T10:00:00Z",
                "closingIssuesReferences": {"nodes": [{"number": 12}]},
            }],
            [{
                "number": 12,
                "title": "Add feature",
                "body": "",
                "assignees": {"nodes": []},
                "labels": {"nodes": []},
            }],
            [],
            self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["schema_version"], 2)
        self.assertEqual(snapshot["open_pull_requests"], [{
            "number": 17,
            "branch": "feat/issue-12-add-feature",
            "head_sha": "b" * 40,
            "updated_at": "2026-12-13T10:00:00Z",
            "linked_issues": [12],
            "link_conflict": False,
        }])
        self.assertEqual(snapshot["active_issues"], [{
            "number": 12,
            "status": "active",
            "last_activity_at": "2026-12-13T10:00:00Z",
            "branches": [],
            "pull_requests": [17],
        }])
        self.assertEqual(set(snapshot), {
            "schema_version", "repository", "generated_at", "coverage",
            "open_pull_requests", "active_issues",
        })

    def test_includes_assigned_and_issue_branch_work_but_not_backlog_or_state_issue(self):
        issues = [
            {"number": 2, "assignees": {"nodes": [{"login": "maintainer"}]}, "labels": {"nodes": []}},
            {"number": 3, "assignees": {"nodes": []}, "labels": {"nodes": []}},
            {"number": 4, "assignees": {"nodes": []}, "labels": {"nodes": []}},
            {"number": 5, "assignees": {"nodes": [{"login": "bot"}]},
             "labels": {"nodes": [{"name": STATE_LABEL}]}, "body": STATE_MARKER},
        ]
        refs = [{"name": "feat/issue-3-add-branch", "target": {"oid": "c" * 40, "committedDate": "2026-12-13T10:00:00Z"}}]
        snapshot = build_snapshot(
            "example/project", self.repo, [], issues, refs, self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual([item["number"] for item in snapshot["active_issues"]], [2, 3])
        self.assertEqual(snapshot["active_issues"][1]["branches"], [{
            "name": "feat/issue-3-add-branch", "sha": "c" * 40, "last_activity_at": "2026-12-13T10:00:00Z",
        }])

    def test_pr_head_branch_links_issue_without_closing_keyword(self):
        snapshot = build_snapshot(
            "example/project", self.repo,
            [{
                "number": 22,
                "headRefName": "fix/issue-19-recover-state",
                "headRefOid": "d" * 40,
                "updatedAt": "2026-12-13T10:00:00Z",
                "closingIssuesReferences": {"nodes": []},
            }],
            [{"number": 19, "assignees": {"nodes": []}, "labels": {"nodes": []}}],
            [], self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["open_pull_requests"][0]["linked_issues"], [19])
        self.assertEqual(snapshot["active_issues"][0]["pull_requests"], [22])

    def test_old_branch_activity_is_classified_as_stale(self):
        issues = [{"number": 31, "assignees": {"nodes": []}, "labels": {"nodes": []}}]
        refs = [{"name": "fix/issue-31-old-work", "target": {
            "oid": "f" * 40, "committedDate": "2026-10-01T10:00:00Z",
        }}]
        snapshot = build_snapshot(
            "example/project", self.repo, [], issues, refs, self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["active_issues"][0]["status"], "stale")
        self.assertEqual(snapshot["active_issues"][0]["last_activity_at"], "2026-10-01T10:00:00Z")

    def test_reserved_state_issue_with_marker_removed_is_repaired_only_when_labeled(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        body = STATE_MARKER + "\n" + __import__("json").dumps(snapshot, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        existing = {
            "number": 91,
            "title": "chore: bootstrap pending-work state",
            "body": "malformed body",
            "labels": {"nodes": [{"name": STATE_LABEL}]},
        }
        read_back = {
            "number": 91, "title": "chore: bootstrap pending-work state", "state": "open",
            "body": body, "labels": [{"name": STATE_LABEL}],
        }
        with patch("pending_actions.request_json") as request:
            request.side_effect = [{"name": STATE_LABEL}, None, read_back]
            self.assertEqual(publish_snapshot("example/project", "token", snapshot, [existing]), 91)
        self.assertEqual(request.call_args_list[1].args[0], "PATCH")
        self.assertEqual(request.call_args_list[1].args[3], {"title": "chore: bootstrap pending-work state", "body": body})

    def test_partial_coverage_is_explicit_and_never_claims_absence(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [],
            {"pull_requests": False, "issues": True, "branches": False},
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertFalse(snapshot["coverage"]["pull_requests"])
        self.assertFalse(snapshot["coverage"]["branches"])

    def test_rejects_mismatched_repository_or_coverage(self):
        with self.assertRaisesRegex(SnapshotError, "identity"):
            build_snapshot(
                "example/project", {"nameWithOwner": "other/repo"}, [], [], [],
                self.coverage, generated_at="2026-12-13T10:01:00Z",
            )
        with self.assertRaisesRegex(SnapshotError, "coverage"):
            build_snapshot(
                "example/project", self.repo, [], [], [],
                {"issues": True}, generated_at="2026-12-13T10:01:00Z",
            )

    def test_state_issue_creation_is_labeled_and_read_back_verified(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        created = {"number": 91}
        read_back = {
            "number": 91,
            "title": "chore: bootstrap pending-work state",
            "state": "open",
            "body": STATE_MARKER + "\n" + __import__("json").dumps(snapshot, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
            "labels": [{"name": STATE_LABEL}],
        }
        with patch("pending_actions.request_json") as request:
            request.side_effect = [
                {"name": STATE_LABEL},
                created,
                read_back,
            ]
            self.assertEqual(publish_snapshot("example/project", "token", snapshot, []), 91)
        self.assertEqual(request.call_args_list[1].args[0], "POST")
        self.assertIn("/issues", request.call_args_list[1].args[1])
        self.assertEqual(request.call_args_list[1].args[3]["labels"], [STATE_LABEL])

    def test_duplicate_state_issues_fail_closed(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        duplicate = [
            {"number": 1, "title": "chore: Bootstrap pending-work state", "body": STATE_MARKER},
            {"number": 2, "title": "chore: Bootstrap pending-work state", "body": STATE_MARKER},
        ]
        with self.assertRaisesRegex(SnapshotError, "Multiple"):
            publish_snapshot("example/project", "token", snapshot, duplicate)


if __name__ == "__main__":
    unittest.main()
