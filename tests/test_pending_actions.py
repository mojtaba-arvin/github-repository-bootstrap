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
    TRACKING_ONLY_MARKER,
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
                "title": "feat(feature): add feature",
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
            "task_identity": "example/project#issue-12",
            "claim_branch": "feat/issue-12-add-feature",
            "claim_status": "claimed",
            "status": "active",
            "relationship_status": "matched",
            "last_activity_at": "2026-12-13T10:00:00Z",
            "branches": [],
            "pull_requests": [17],
        }])
        self.assertEqual(set(snapshot), {
            "schema_version", "repository", "generated_at", "coverage",
            "open_pull_requests", "active_issues", "unlinked_branches",
        })

    def test_includes_assigned_and_issue_branch_work_but_not_backlog_or_state_issue(self):
        issues = [
            {"number": 2, "title": "feat(example): assigned work",
             "assignees": {"nodes": [{"login": "maintainer"}]}, "labels": {"nodes": []}},
            {"number": 3, "title": "feat(example): add branch",
             "assignees": {"nodes": []}, "labels": {"nodes": []}},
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
        self.assertEqual(snapshot["active_issues"][0]["status"], "unknown")
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "unclaimed")
        self.assertEqual(snapshot["active_issues"][0]["task_identity"], "example/project#issue-2")
        self.assertEqual(snapshot["active_issues"][1]["claim_branch"], "feat/issue-3-add-branch")
        self.assertEqual(snapshot["active_issues"][1]["claim_status"], "claimed")
        self.assertEqual(snapshot["active_issues"][1]["relationship_status"], "matched")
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
            [{"number": 19, "title": "fix(state): recover state",
              "assignees": {"nodes": []}, "labels": {"nodes": []}}],
            [], self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["open_pull_requests"][0]["linked_issues"], [19])
        self.assertEqual(snapshot["active_issues"][0]["pull_requests"], [22])
        self.assertEqual(snapshot["active_issues"][0]["task_identity"], "example/project#issue-19")
        self.assertEqual(snapshot["active_issues"][0]["claim_branch"], "fix/issue-19-recover-state")
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "claimed")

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
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "claimed")
        self.assertEqual(snapshot["active_issues"][0]["last_activity_at"], "2026-10-01T10:00:00Z")

    def test_activity_uses_snapshot_time_and_future_timestamps_are_unknown(self):
        issues = [{"number": 32, "assignees": {"nodes": []}, "labels": {"nodes": []}}]
        refs = [{"name": "fix/issue-32-work", "target": {
            "oid": "a" * 40, "committedDate": "2026-12-01T10:00:00Z",
        }}]
        recent = build_snapshot(
            "example/project", self.repo, [], issues, refs, self.coverage,
            generated_at="2026-12-13T10:00:00Z",
        )
        self.assertEqual(recent["active_issues"][0]["status"], "active")
        future_refs = [{"name": "fix/issue-32-work", "target": {
            "oid": "a" * 40, "committedDate": "2026-12-14T10:00:00Z",
        }}]
        future = build_snapshot(
            "example/project", self.repo, [], issues, future_refs, self.coverage,
            generated_at="2026-12-13T10:00:00Z",
        )
        self.assertEqual(future["active_issues"][0]["status"], "unknown")

    def test_timezone_free_activity_timestamp_is_unknown(self):
        issues = [{"number": 33, "assignees": {"nodes": []}, "labels": {"nodes": []}}]
        refs = [{"name": "fix/issue-33-work", "target": {
            "oid": "e" * 40, "committedDate": "2026-12-13T10:00:00",
        }}]
        snapshot = build_snapshot(
            "example/project", self.repo, [], issues, refs, self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["active_issues"][0]["status"], "unknown")

    def test_rejects_timezone_free_snapshot_time(self):
        with self.assertRaisesRegex(SnapshotError, "timezone"):
            build_snapshot(
                "example/project", self.repo, [], [], [], self.coverage,
                generated_at="2026-12-13T10:00:00",
            )

    def test_conflicting_pr_links_mark_every_affected_issue_ambiguous(self):
        issues = [
            {"number": 40, "assignees": {"nodes": []}, "labels": {"nodes": []}},
            {"number": 41, "assignees": {"nodes": []}, "labels": {"nodes": []}},
        ]
        prs = [{
            "number": 42,
            "headRefName": "fix/issue-40-work",
            "headRefOid": "b" * 40,
            "updatedAt": "2026-12-13T10:00:00Z",
            "closingIssuesReferences": {"nodes": [{"number": 41}]},
        }]
        snapshot = build_snapshot(
            "example/project", self.repo, prs, issues, [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertTrue(snapshot["open_pull_requests"][0]["link_conflict"])
        self.assertEqual(
            [item["relationship_status"] for item in snapshot["active_issues"]],
            ["ambiguous", "ambiguous"],
        )
        self.assertEqual([item["claim_status"] for item in snapshot["active_issues"]], ["ambiguous", "ambiguous"])

    def test_multiple_issue_branches_are_ambiguous(self):
        issues = [{"number": 43, "assignees": {"nodes": []}, "labels": {"nodes": []}}]
        refs = [
            {"name": "fix/issue-43-first", "target": {"oid": "c" * 40, "committedDate": "2026-12-13T10:00:00Z"}},
            {"name": "fix/issue-43-second", "target": {"oid": "d" * 40, "committedDate": "2026-12-13T10:00:00Z"}},
        ]
        snapshot = build_snapshot(
            "example/project", self.repo, [], issues, refs, self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["active_issues"][0]["relationship_status"], "ambiguous")
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "ambiguous")

    def test_reserved_state_issue_with_marker_removed_is_repaired_only_when_labeled(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        body = STATE_MARKER + "\n" + __import__("json").dumps(snapshot, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        existing = {
            "number": 91,
            "title": "chore: bootstrap pending-work state",
            "state": "open",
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
        self.assertEqual(snapshot["active_issues"], [])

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

    def test_missing_state_issue_is_recreated_labeled_and_read_back_verified(self):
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

    def test_reserved_title_without_marker_or_label_is_not_overwritten(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        unrelated = [{
            "number": 92,
            "title": "chore: bootstrap pending-work state",
            "body": "human-owned content",
            "labels": {"nodes": []},
        }]
        with patch("pending_actions.request_json") as request:
            request.side_effect = [{"name": STATE_LABEL}]
            with self.assertRaisesRegex(SnapshotError, "ambiguous"):
                publish_snapshot("example/project", "token", snapshot, unrelated)
        self.assertEqual(request.call_count, 1)

    def test_duplicate_state_issues_fail_closed(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        duplicate = [
            {"number": 1, "title": "chore: bootstrap pending-work state", "body": STATE_MARKER},
            {"number": 2, "title": "chore: bootstrap pending-work state", "body": STATE_MARKER},
        ]
        with self.assertRaisesRegex(SnapshotError, "Multiple"):
            publish_snapshot("example/project", "token", snapshot, duplicate)

    def test_assignment_alone_is_not_active_execution_or_a_claim(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [],
            [{"number": 50, "title": "feat(example): assigned work",
              "assignees": {"nodes": [{"login": "maintainer"}]}, "labels": {"nodes": []}}],
            [], self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        issue = snapshot["active_issues"][0]
        self.assertEqual(issue["status"], "unknown")
        self.assertEqual(issue["claim_status"], "unclaimed")
        self.assertEqual(issue["task_identity"], "example/project#issue-50")
        self.assertEqual(issue["claim_branch"], "feat/issue-50")

    def test_closed_issue_with_surviving_branch_is_orphaned_not_deleted(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [],
            [{"number": 51, "state": "CLOSED", "assignees": {"nodes": []}, "labels": {"nodes": []}}],
            [{"name": "work/issue-51-execution", "target": {"oid": "a" * 40, "committedDate": "2026-12-13T10:00:00Z"}}],
            self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        issue = snapshot["active_issues"][0]
        self.assertEqual(issue["status"], "orphaned")
        self.assertEqual(issue["claim_status"], "claimed")
        self.assertEqual(issue["relationship_status"], "matched")

    def test_multiple_open_prs_for_one_issue_are_ambiguous(self):
        prs = [
            {"number": 52, "headRefName": "work/issue-52-execution", "headRefOid": "a" * 40, "updatedAt": "2026-12-13T10:00:00Z", "closingIssuesReferences": {"nodes": []}},
            {"number": 53, "headRefName": "work/issue-52-execution", "headRefOid": "b" * 40, "updatedAt": "2026-12-13T10:00:00Z", "closingIssuesReferences": {"nodes": []}},
        ]
        snapshot = build_snapshot(
            "example/project", self.repo, prs,
            [{"number": 52, "assignees": {"nodes": []}, "labels": {"nodes": []}}],
            [], self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["active_issues"][0]["relationship_status"], "ambiguous")
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "ambiguous")

    def test_canonical_issue_branch_is_stable_and_validates_positive_numbers(self):
        from pending_actions import canonical_issue_branch
        self.assertEqual(canonical_issue_branch(539, "feat"), "feat/issue-539")
        with self.assertRaisesRegex(ValueError, "positive integer"):
            canonical_issue_branch(0, "feat")

    def test_recovery_refs_keep_issue_type_and_select_highest_number(self):
        from pending_actions import claim_branch_for_issue, canonical_recovery_branch
        names = {
            "feat/issue-539",
            "feat/issue-539-recovery-1",
            "feat/issue-539-recovery-2",
        }
        self.assertEqual(
            claim_branch_for_issue(539, "feat(runtime): add runtime", names, []),
            "feat/issue-539-recovery-2",
        )
        self.assertEqual(
            canonical_recovery_branch(539, "feat", 2),
            "feat/issue-539-recovery-2",
        )
        self.assertEqual(
            claim_branch_for_issue(
                539, "feat(runtime): add runtime", names,
                [{"branch": "feat/issue-539-recovery-1"}],
            ),
            "feat/issue-539-recovery-1",
        )
        self.assertIsNone(
            claim_branch_for_issue(
                539, "feat(runtime): add runtime", names,
                [{"branch": "feat/issue-539"}, {"branch": "feat/issue-539-recovery-1"}],
            )
        )

    def test_closed_state_issue_is_reopened_only_after_identity_match(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        body = STATE_MARKER + "\n" + __import__("json").dumps(snapshot, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        existing = {
            "number": 93, "title": "chore: bootstrap pending-work state", "state": "CLOSED",
            "body": "malformed old snapshot", "labels": {"nodes": [{"name": STATE_LABEL}]},
        }
        read_back = {
            "number": 93, "title": "chore: bootstrap pending-work state", "state": "open",
            "body": body, "labels": [{"name": STATE_LABEL}],
        }
        with patch("pending_actions.request_json") as request:
            request.side_effect = [{"name": STATE_LABEL}, None, read_back]
            self.assertEqual(publish_snapshot("example/project", "token", snapshot, [existing]), 93)
        self.assertEqual(request.call_args_list[1].args[0], "PATCH")
        self.assertEqual(request.call_args_list[1].args[3], {
            "title": "chore: bootstrap pending-work state", "body": body, "state": "open",
        })

    def test_retry_reuses_existing_state_issue_without_creating_a_second_one(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [], [], [], self.coverage,
            generated_at="2026-12-13T10:01:00Z",
        )
        body = STATE_MARKER + "\n" + __import__("json").dumps(snapshot, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        existing = {
            "number": 94, "title": "chore: bootstrap pending-work state", "state": "open",
            "body": body, "labels": {"nodes": [{"name": STATE_LABEL}]},
        }
        read_back = {
            "number": 94, "title": "chore: bootstrap pending-work state", "state": "open",
            "body": body, "labels": [{"name": STATE_LABEL}],
        }
        with patch("pending_actions.request_json") as request:
            request.side_effect = [{"name": STATE_LABEL}, read_back]
            self.assertEqual(publish_snapshot("example/project", "token", snapshot, [existing]), 94)
        self.assertEqual(request.call_count, 2)
        self.assertEqual([call.args[0] for call in request.call_args_list], ["GET", "GET"])


    def test_tracking_only_coordinator_branch_is_unlinked_and_not_claimed(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [],
            [{
                "number": 232,
                "body": "Tracking-only coordinator. " + TRACKING_ONLY_MARKER,
                "assignees": {"nodes": []},
                "labels": {"nodes": []},
            }],
            [{
                "name": "docs/issue-232-refresh-progress",
                "target": {"oid": "a" * 40, "committedDate": "2026-12-13T10:00:00Z"},
            }],
            self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["active_issues"], [])
        self.assertEqual(snapshot["unlinked_branches"], [{
            "name": "docs/issue-232-refresh-progress",
            "sha": "a" * 40,
            "last_activity_at": "2026-12-13T10:00:00Z",
        }])

    def test_tracking_only_marker_does_not_change_ordinary_issue_branch_matching(self):
        snapshot = build_snapshot(
            "example/project", self.repo, [],
            [{"number": 233, "body": "Implementation Issue", "assignees": {"nodes": []}, "labels": {"nodes": []}}],
            [{
                "name": "docs/issue-233-update-docs",
                "target": {"oid": "b" * 40, "committedDate": "2026-12-13T10:00:00Z"},
            }],
            self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "claimed")
        self.assertEqual(snapshot["active_issues"][0]["branches"][0]["name"], "docs/issue-233-update-docs")
        self.assertEqual(snapshot["unlinked_branches"], [])


    def test_tracking_only_marker_suppresses_pr_head_name_inference(self):
        snapshot = build_snapshot(
            "example/project", self.repo,
            [{
                "number": 235,
                "headRefName": "docs/issue-234-progress",
                "headRefOid": "d" * 40,
                "updatedAt": "2026-12-13T10:00:00Z",
                "closingIssuesReferences": {"nodes": []},
            }],
            [{
                "number": 234,
                "body": "Tracking-only coordinator. " + TRACKING_ONLY_MARKER,
                "assignees": {"nodes": []},
                "labels": {"nodes": []},
            }],
            [],
            self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["open_pull_requests"][0]["linked_issues"], [])
        self.assertEqual(snapshot["active_issues"], [])


    def test_explicit_pr_closing_reference_is_preserved_for_tracking_only_issue(self):
        snapshot = build_snapshot(
            "example/project", self.repo,
            [{
                "number": 234,
                "headRefName": "docs/issue-234-progress",
                "headRefOid": "c" * 40,
                "updatedAt": "2026-12-13T10:00:00Z",
                "closingIssuesReferences": {"nodes": [{"number": 234}]},
            }],
            [{
                "number": 234,
                "body": "Tracking-only coordinator. " + TRACKING_ONLY_MARKER,
                "assignees": {"nodes": []},
                "labels": {"nodes": []},
            }],
            [],
            self.coverage, generated_at="2026-12-13T10:01:00Z",
        )
        self.assertEqual(snapshot["open_pull_requests"][0]["linked_issues"], [234])
        self.assertEqual(snapshot["active_issues"][0]["pull_requests"], [234])
        self.assertEqual(snapshot["active_issues"][0]["claim_status"], "claimed")
        self.assertEqual(snapshot["active_issues"][0]["branches"], [])


if __name__ == "__main__":
    unittest.main()
