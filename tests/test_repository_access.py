from __future__ import annotations

import unittest
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from github_api_client import use_github_api_client
from repository_access import (
    api_get_repository_ruleset,
    api_get_repository_rulesets,
    repository_snapshot,
    resolve_commit,
    valid_relative_path,
    valid_repository,
)


class RepositoryAccessTests(unittest.TestCase):
    def test_repository_snapshot_uses_the_injected_transport_and_reads_merge_methods(self):
        calls = []

        def graphql(query, variables):
            calls.append((query, variables))
            return {"repository": {"nameWithOwner": "owner/repo"}}

        self.assertEqual(
            repository_snapshot("owner/repo", graphql_fn=graphql),
            {"nameWithOwner": "owner/repo"},
        )
        self.assertEqual(calls[0][1], {"owner": "owner", "name": "repo"})
        self.assertIn("mergeCommitAllowed", calls[0][0])
        self.assertIn("squashMergeAllowed", calls[0][0])
        self.assertIn("rebaseMergeAllowed", calls[0][0])

    def test_ruleset_inventory_and_detail_use_only_exact_scoped_get_routes(self):
        class FakeClient:
            def __init__(self):
                self.calls = []

            def graphql(self, query, variables):
                return {}

            def rest(self, method, endpoint, payload=None):
                self.calls.append((method, endpoint, payload))
                if endpoint.endswith("/rulesets?per_page=100"):
                    return [{"id": 27708604, "target": "branch", "enforcement": "active"}]
                if endpoint.endswith("/rulesets/27708604"):
                    return {"id": 27708604, "rules": []}
                raise AssertionError(f"unexpected route: {method} {endpoint}")

        client = FakeClient()
        with use_github_api_client(client):
            self.assertEqual(
                api_get_repository_rulesets("owner/repo"),
                [{"id": 27708604, "target": "branch", "enforcement": "active"}],
            )
            self.assertEqual(
                api_get_repository_ruleset("owner/repo", 27708604),
                {"id": 27708604, "rules": []},
            )
        self.assertEqual(
            client.calls,
            [
                ("GET", "repos/owner/repo/rulesets?per_page=100", None),
                ("GET", "repos/owner/repo/rulesets/27708604", None),
            ],
        )

    def test_ruleset_inventory_fails_closed_when_the_100_item_bound_is_exhausted(self):
        with patch(
            "repository_access.current_github_api_client",
            return_value=type("Client", (), {"rest": lambda self, *args: [{}] * 100})(),
        ):
            with self.assertRaisesRegex(ValueError, "complete 100-item bound"):
                api_get_repository_rulesets("owner/repo")

    def test_resolve_commit_requires_the_exact_immutable_sha(self):
        sha = "a" * 40
        self.assertEqual(
            resolve_commit("owner/repo", sha, graphql_fn=lambda *_: {"repository": {"object": {"oid": sha}}})["oid"],
            sha,
        )
        with self.assertRaisesRegex(ValueError, "immutable full commit SHA"):
            resolve_commit("owner/repo", "main", graphql_fn=lambda *_: {})

    def test_repository_and_path_validation_remain_bounded(self):
        self.assertTrue(valid_repository("owner/repo"))
        self.assertFalse(valid_repository("owner/repo/extra"))
        self.assertTrue(valid_relative_path("docs/policy.md"))
        self.assertFalse(valid_relative_path("../outside"))
        self.assertFalse(valid_relative_path("folder/"))
        self.assertFalse(valid_relative_path("bad\x00path"))


if __name__ == "__main__":
    unittest.main()
