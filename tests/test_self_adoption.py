from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from self_adoption import (
    prepare_self_adoption_manifest,
    resolve_prior_release_source,
    select_prior_release_source,
    self_adoption_plan_digest,
    validate_self_adoption_apply,
    validate_self_adoption_base,
)
from github_api_client import use_github_api_client

CANDIDATE = "f" * 40
CANDIDATE_CREATED_AT = "2026-12-10T12:00:00Z"
OLDER = "a" * 40
NEWER = "b" * 40


class PriorReleaseSelectionTests(unittest.TestCase):
    def setUp(self):
        self.releases = [
            {"tag_name": "v0.2.0", "name": "0.2.0", "draft": False, "immutable": True, "published_at": "2026-12-09T10:00:00Z", "html_url": "https://example.test/releases/2"},
            {"tag_name": "v0.1.0", "name": "0.1.0", "draft": False, "immutable": True, "published_at": "2026-12-01T10:00:00Z"},
            {"tag_name": "v0.3.0-draft", "draft": True, "immutable": False, "published_at": "2026-12-10T10:00:00Z"},
            {"tag_name": "v0.4.0-unpublished", "draft": False, "immutable": True, "published_at": None},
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
            candidate_created_at=CANDIDATE_CREATED_AT,
            is_ancestor=lambda source, candidate: source in {OLDER, NEWER} and candidate == CANDIDATE,
        )
        self.assertEqual(result["tag_name"], "v0.2.0")
        self.assertEqual(result["source_commit"], NEWER)

    def test_skips_release_that_is_not_an_ancestor_and_uses_older_release(self):
        result = select_prior_release_source(
            self.releases, self.tags, CANDIDATE,
            candidate_created_at=CANDIDATE_CREATED_AT,
            is_ancestor=lambda source, candidate: source == OLDER and candidate == CANDIDATE,
        )
        self.assertEqual(result["tag_name"], "v0.1.0")
        self.assertEqual(result["source_commit"], OLDER)


    def test_release_discovery_uses_the_injected_client_and_returns_a_full_sha(self):
        class FakeClient:
            def rest(self, method, endpoint, payload=None):
                self_calls.append((method, endpoint))
                if endpoint.endswith("/releases?per_page=100"):
                    return [{"tag_name": "v0.2.0", "draft": False, "immutable": True, "published_at": "2026-12-09T10:00:00Z"}]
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
                candidate_created_at=CANDIDATE_CREATED_AT,
                is_ancestor=lambda source, candidate: source == NEWER and candidate == CANDIDATE,
            )
        self.assertEqual(result["source_commit"], NEWER)
        self.assertEqual(self_calls, [
            ("GET", "repos/mojtaba-arvin/github-repository-bootstrap/releases?per_page=100"),
            ("GET", "repos/mojtaba-arvin/github-repository-bootstrap/tags?per_page=100"),
        ])


    def test_self_adoption_manifest_records_release_and_preserves_every_owned_path(self):
        manifest = {
            "desired_state": {"managed_paths": {
                "scripts/shared.py": {"owner": "bootstrap-managed", "sha256": "1" * 64, "reconciliation": {"status": "accepted", "evidence": "issue-123"}},
                "README.md": {"owner": "repository-owned"},
                "scripts/owner.sh": {"owner": "owner-managed"},
                ".github/agent-gateway.json": {"owner": "externally-managed"},
            }},
            "template_provenance": {"used": False, "status": "OWNER_CREATED"},
            "template_distribution": {"source": "repository-root"},
            "applied_state": {
                "status": "APPLIED",
                "source_commit": "0" * 40,
                "destination_base_sha": "0" * 40,
                "operations": ["preserved-operation"],
            },
        }
        release = {
            "tag_name": "v0.1.0-dev.1",
            "source_commit": OLDER,
            "published_at": "2026-12-01T10:00:00Z",
            "release_name": "0.1.0-dev.1",
            "release_url": "",
        }
        updated = prepare_self_adoption_manifest(
            manifest,
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            release=release,
            destination_base_sha=OLDER,
            candidate_sha=CANDIDATE,
        )
        self.assertEqual(updated["desired_state"], manifest["desired_state"])
        self.assertEqual(updated["template_provenance"]["status"], "SELF_ADOPTED")
        self.assertEqual(updated["template_provenance"]["source_release_tag"], "v0.1.0-dev.1")
        self.assertEqual(updated["applied_state"]["status"], "APPLIED")
        self.assertEqual(updated["applied_state"]["source_commit"], OLDER)
        self.assertEqual(updated["applied_state"]["destination_base_sha"], OLDER)
        self.assertEqual(updated["applied_state"]["operations"], ["preserved-operation"])
        self.assertEqual(manifest["template_provenance"]["used"], False)

    def test_self_adoption_accepts_prior_release_ancestor_of_newer_destination(self):
        # The prior release is selected by immutable tag and ancestry checks;
        # manifest-only adoption preserves destination managed-file contents.
        validate_self_adoption_base(OLDER, NEWER, CANDIDATE)


    def test_self_adoption_rejects_candidate_as_its_own_source(self):
        with self.assertRaisesRegex(ValueError, "SELF_ADOPTION_SOURCE_IS_CANDIDATE"):
            validate_self_adoption_base(CANDIDATE, CANDIDATE, CANDIDATE)


    def test_self_adoption_plan_digest_is_deterministic_and_binds_all_snapshots(self):
        release = {
            "tag_name": "v0.1.0-dev.1",
            "source_commit": OLDER,
            "published_at": "2026-12-01T10:00:00Z",
            "release_name": "0.1.0-dev.1",
            "release_url": "",
        }
        args = {
            "repository": "mojtaba-arvin/github-repository-bootstrap",
            "release": release,
            "candidate_sha": CANDIDATE,
            "destination_base_sha": OLDER,
            "manifest_bytes": b'{"template_provenance":{"used":true}}\n',
        }
        first = self_adoption_plan_digest(**args)
        second = self_adoption_plan_digest(**args)
        self.assertEqual(first, second)
        changed = dict(args, manifest_bytes=b'{"template_provenance":{"used":false}}\n')
        self.assertNotEqual(first, self_adoption_plan_digest(**changed))

    def test_self_adoption_apply_requires_exact_preview_digest_and_base(self):
        digest = "a" * 64
        validate_self_adoption_apply(digest, OLDER, digest, OLDER)
        with self.assertRaisesRegex(ValueError, "SELF_ADOPTION_PREVIEW_REQUIRED"):
            validate_self_adoption_apply(None, OLDER, digest, OLDER)
        with self.assertRaisesRegex(ValueError, "SELF_ADOPTION_STALE_BASE"):
            validate_self_adoption_apply(digest, OLDER, digest, NEWER)
        with self.assertRaisesRegex(ValueError, "SELF_ADOPTION_STALE_PLAN"):
            validate_self_adoption_apply("b" * 64, OLDER, digest, OLDER)

    def test_rejects_moving_candidate_ref(self):
        with self.assertRaisesRegex(ValueError, "full lowercase immutable commit SHA"):
            select_prior_release_source(self.releases, self.tags, "main", candidate_created_at=CANDIDATE_CREATED_AT, is_ancestor=lambda *_: True)


    def test_release_published_after_candidate_commit_is_not_prior(self):
        releases = [{"tag_name": "too-late", "draft": False, "immutable": True, "published_at": "2026-12-10T12:30:00Z"}]
        tags = [{"name": "too-late", "commit": {"sha": OLDER}}]
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source(
                releases, tags, CANDIDATE,
                candidate_created_at=CANDIDATE_CREATED_AT,
                is_ancestor=lambda *_: True,
            )

    def test_never_selects_candidate_commit_as_its_own_source(self):
        releases = [{"tag_name": "candidate", "draft": False, "immutable": True, "published_at": "2026-12-10T10:00:00Z"}]
        tags = [{"name": "candidate", "commit": {"sha": CANDIDATE}}]
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source(releases, tags, CANDIDATE, candidate_created_at=CANDIDATE_CREATED_AT, is_ancestor=lambda *_: True)

    def test_rejects_tags_without_a_resolved_full_commit_sha(self):
        releases = [{"tag_name": "moving", "draft": False, "published_at": "2026-12-10T10:00:00Z"}]
        tags = [{"name": "moving", "commit": {"sha": "main"}}]
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source(releases, tags, CANDIDATE, candidate_created_at=CANDIDATE_CREATED_AT, is_ancestor=lambda *_: True)

    def test_rejects_when_no_published_prior_release_is_available(self):
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source([], [], CANDIDATE, candidate_created_at=CANDIDATE_CREATED_AT, is_ancestor=lambda *_: True)


    def test_skips_newer_mutable_release_and_selects_older_immutable_release(self):
        releases = [
            {"tag_name": "v0.3.0-mutable", "draft": False, "immutable": False, "published_at": "2026-12-10T11:00:00Z"},
            {"tag_name": "v0.2.0", "draft": False, "immutable": True, "published_at": "2026-12-09T10:00:00Z"},
        ]
        tags = [
            {"name": "v0.3.0-mutable", "commit": {"sha": NEWER}},
            {"name": "v0.2.0", "commit": {"sha": OLDER}},
        ]
        result = select_prior_release_source(
            releases, tags, CANDIDATE,
            candidate_created_at=CANDIDATE_CREATED_AT,
            is_ancestor=lambda source, candidate: candidate == CANDIDATE and source in {OLDER, NEWER},
        )
        self.assertEqual(result["tag_name"], "v0.2.0")
        self.assertEqual(result["source_commit"], OLDER)

    def test_rejects_mutable_only_release_as_self_adoption_source(self):
        releases = [
            {"tag_name": "mutable-only", "draft": False, "immutable": False, "published_at": "2026-12-09T10:00:00Z"},
        ]
        tags = [{"name": "mutable-only", "commit": {"sha": OLDER}}]
        with self.assertRaisesRegex(ValueError, "NO_PRIOR_RELEASE_SOURCE"):
            select_prior_release_source(
                releases, tags, CANDIDATE,
                candidate_created_at=CANDIDATE_CREATED_AT,
                is_ancestor=lambda *_: True,
            )

if __name__ == "__main__":
    unittest.main()
