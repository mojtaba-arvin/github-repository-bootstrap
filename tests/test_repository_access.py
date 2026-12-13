from __future__ import annotations
import unittest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))
from repository_access import repository_snapshot, resolve_commit, valid_relative_path, valid_repository
class RepositoryAccessTests(unittest.TestCase):
    def test_repository_snapshot_uses_the_injected_transport(self):
        calls=[]
        def graphql(query,variables):
            calls.append((query,variables)); return {"repository":{"nameWithOwner":"owner/repo"}}
        self.assertEqual(repository_snapshot("owner/repo",graphql_fn=graphql),{"nameWithOwner":"owner/repo"})
        self.assertEqual(calls[0][1],{"owner":"owner","name":"repo"})
    def test_resolve_commit_requires_the_exact_immutable_sha(self):
        sha="a"*40
        self.assertEqual(resolve_commit("owner/repo",sha,graphql_fn=lambda *_:{"repository":{"object":{"oid":sha}}})["oid"],sha)
        with self.assertRaisesRegex(ValueError,"immutable full commit SHA"): resolve_commit("owner/repo","main",graphql_fn=lambda *_:{})
    def test_repository_and_path_validation_remain_bounded(self):
        self.assertTrue(valid_repository("owner/repo")); self.assertFalse(valid_repository("owner/repo/extra"))
        self.assertTrue(valid_relative_path("docs/policy.md")); self.assertFalse(valid_relative_path("../outside"))
        self.assertFalse(valid_relative_path("folder/")); self.assertFalse(valid_relative_path("bad\x00path"))
if __name__=="__main__": unittest.main()
