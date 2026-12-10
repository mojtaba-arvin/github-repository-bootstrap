from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from self_adoption import resolve_prior_release_source, select_prior_release_source
from github_api_client import use_github_api_client

CANDIDATE = "f" * 40
OLDER = "a" * 40
NEWER = "b" * 40


class PriorReleaseSelectionTests(unittest.TestCase):
    def setUp(self):
        self.releases = [
            {"tag_name": "v0.2.0", "name": "0.2.0", "draft": False, "published_at": "2026-12-09T10:00:00Z", "html_url": "https://example.test/releases/2"},
            {"tag_name": "v0.1.0", "name": "0.1.0", "draft": False, "published_at": "2026-12-01T10:00:00Z"},
            {"tag_name": "v0.3.0-draft", "draft": True, "published_at": "2026-12-10T10:00:00Z"},
            {"tag_name": "v0.4.0-unpublished", "draft": False, "published_at": None},
        ]
        self.tags = [
            {"name": "v0.2.0", "commit": {"sha": NEWER}},
            {"name": "v0.1.0", "commit": {"sha": OLDER}},
            {"name": "v0.3.0-draft", "commit": {"sha": "c" * 40}},
            {"name": "v0.4.0-unpublished", "commit": {"sha": "d" * 40}},
        ]

    def test_selects_newest_published_release_ancestral_to_candidate(self):
        result = select_prior_release_source(
            self.releases, self.tags, CANDIDATE,
            is_ancestor=lambda source, candidate: source in {OLDER, NEWER} and candidate == CANDIDATE,
        )
        self.assertEqual(result["tag_name"], "v0.2.0")
        self.assertEqual(result["source_commit"], NEWER)

    def test_skips_release_that_is_not_an_ancestor_and_uses_older_release(self):
        result = select_prior_release_source(
            self.releases, self.tags, CANDIDATE,
            is_ancestor=lambda source, candidate: source == OLDER and candidate == CANDIDATE,
        )
        self.assertEqual(result["tag_name"], "v0.1.0")
        self.assertEqual(result["source_commit"], OLDER)


    def test_release_discovery_uses_the_injected_client_and_returns_a_full_sha(self):
        class FakeClient:
            def rest(self, method, endpoint, payload=None):
                self_calls.append((method, endpoint))
                if endpoint.endswith("/releases?per_page=100"):
                    return [{"tag_name": "v0.2.0", "draft": False, "published_at": "2026-12-09T10:00:00Z"}]
                if endpoint.endswith("/tags?per_page=100"):
                    return [{"name": "v0.2.0", "commit": {"sha": NEWER}}]
                raise AssertionError("unexpected endpoint")

            def graphql(self, query, variables):
                raise AssertionError("release selection does not use GraphQL")

        self_calls = []
        with use_github_api_client(FakeClient()):
            result = resolve_prior_release_source(
                "mojtaba-arvin/github-repository-bootstrap",
                CANDIDATE,
                is_ancestor=lambda source, candidate: source == NEWER and candidate == CANDIDATE,
            )
        self.assertEqual(result["source_commit"], NEWER)
        self.assertEqual(self_calls, [
            ("GET", "repos/mojtaba-arvin/github-repository-bootstrap/releases?per_page=100"),
            ("GET", "repos/mojtaba-arvin/github-repository-bootstrap/tags?per_page=100"),
        ])

    def test_rejects_moving_candidate_ref(self):
        with self.assertRaisesRegex(ValueError, "full lowercase immutable commit SHA"):
            select_prior_release_source(self.releases, self.tags, "main", is_ancestor=lambda *_: True)

    def test_never_selects_candidate_commit_as_its_own_source(self):
        releases = [{"tag_name": "candidate", "draft": False, "published_at": "2026-12-10T10:00:00Z"}]
        tags = [{"name": "candidate", "commit": {"sha": CANDIDATE}}]
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source(releases, tags, CANDIDATE, is_ancestor=lambda *_: True)

    def test_rejects_tags_without_a_resolved_full_commit_sha(self):
        releases = [{"tag_name": "moving", "draft": False, "published_at": "2026-12-10T10:00:00Z"}]
        tags = [{"name": "moving", "commit": {"sha": "main"}}]
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source(releases, tags, CANDIDATE, is_ancestor=lambda *_: True)

    def test_rejects_when_no_published_prior_release_is_available(self):
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source([], [], CANDIDATE, is_ancestor=lambda *_: True)


if __name__ == "__main__":
    unittest.main()
