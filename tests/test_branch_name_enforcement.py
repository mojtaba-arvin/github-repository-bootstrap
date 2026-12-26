from __future__ import annotations

import sys
import urllib.error
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from enforce_branch_name import enforce_created_ref, github_request, valid_branch_name


class BranchNameValidationTests(unittest.TestCase):
    def test_accepts_only_issue_linked_primary_and_recovery_names(self):
        for name in ("main", "feat/issue-123", "docs/issue-1005", "fix/issue-7-recovery-1"):
            with self.subTest(name=name):
                self.assertTrue(valid_branch_name(name))
        for name in (
            "docs/issue-1005-automatic-rollout",
            "feat/issue-0",
            "feat/issue-01",
            "feat/issue-123-extra",
            "fix/issue-123-recovery-0",
            "fix/issue-123-recovery-1-extra",
            "feature/issue-123",
        ):
            with self.subTest(name=name):
                self.assertFalse(valid_branch_name(name))

    def test_tags_are_ignored(self):
        calls = []
        def request(method, path, repository, token):
            calls.append((method, path))
        event = {"ref_type": "tag", "ref": "v1.0", "repository": {"default_branch": "main"}}
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 0)
        self.assertEqual(calls, [])

    def test_default_branch_is_accepted_when_policy_accepts_it(self):
        calls = []

        def request(method, path, repository, token):
            calls.append((method, path))

        event = {
            "ref_type": "branch",
            "ref": "main",
            "repository": {"default_branch": "main"},
        }
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 0)
        self.assertEqual(calls, [])

    def test_valid_branch_is_kept_without_api_calls(self):
        calls = []
        def request(method, path, repository, token):
            calls.append((method, path))
        event = {"ref_type": "branch", "ref": "feat/issue-123", "repository": {"default_branch": "main"}}
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 0)
        self.assertEqual(calls, [])

    def test_invalid_branch_is_reported_without_mutation(self):
        calls = []
        def request(method, path, repository, token):
            calls.append((method, path, repository, token))
            if method == "GET":
                raise urllib.error.HTTPError("url", 404, "not found", {}, None)
        event = {
            "ref_type": "branch",
            "ref": "docs/issue-1005-automatic-rollout",
            "repository": {"default_branch": "main"},
        }
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 2)
        self.assertEqual(calls, [
            ("GET", "git/ref/heads/docs/issue-1005-automatic-rollout", "owner/repo", "token"),
        ])
    def test_invalid_branch_missing_during_readback_is_reported(self):
        calls = []
        def request(method, path, repository, token):
            calls.append((method, path))
            raise urllib.error.HTTPError("url", 404, "not found", {}, None)
        event = {
            "ref_type": "branch",
            "ref": "docs/issue-1005-automatic-rollout",
            "repository": {"default_branch": "main"},
        }
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 2)
        self.assertEqual(calls, [("GET", "git/ref/heads/docs/issue-1005-automatic-rollout")])
    def test_invalid_default_branch_is_never_deleted(self):
        calls = []
        def request(method, path, repository, token):
            calls.append(method)
        event = {"ref_type": "branch", "ref": "master", "repository": {"default_branch": "master"}}
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 2)
        self.assertEqual(calls, [])

    def test_failed_ref_read_is_not_reported_as_valid(self):
        def request(method, path, repository, token):
            raise urllib.error.HTTPError("url", 403, "forbidden", {}, None)
        event = {
            "ref_type": "branch",
            "ref": "docs/issue-1005-automatic-rollout",
            "repository": {"default_branch": "main"},
        }
        with self.assertRaises(urllib.error.HTTPError):
            enforce_created_ref(event, "owner/repo", "token", request)

    def test_unverifiable_branch_ref_fails_closed(self):
        def request(method, path, repository, token):
            if method == "GET":
                return {"ref": "refs/heads/docs/issue-1005-automatic-rollout"}
            return None
        event = {
            "ref_type": "branch",
            "ref": "docs/issue-1005-automatic-rollout",
            "repository": {"default_branch": "main"},
        }
        self.assertEqual(enforce_created_ref(event, "owner/repo", "token", request), 2)

    def test_write_methods_are_rejected_without_network_access(self):
        with self.assertRaisesRegex(ValueError, "read-only"):
            github_request("DELETE", "git/refs/heads/invalid", "owner/repo", "token")


if __name__ == "__main__":
    unittest.main()
