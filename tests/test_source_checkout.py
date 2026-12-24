from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from template_update import SourceCheckoutError, read_source_version, verify_source_checkout
from source_checkout import local_source_tree_map

ORIGIN = "https://github.com/mojtaba-arvin/github-repository-bootstrap"


class SourceCheckoutVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "checkout"
        self.root.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Bootstrap test")
        self.git("config", "user.email", "bootstrap-test@example.invalid")
        (self.root / "source.txt").write_text("source\n", encoding="utf-8")
        self.git("add", "source.txt")
        self.git("commit", "-m", "initial source")
        self.source_sha = self.git("rev-parse", "HEAD")
        self.git("remote", "add", "origin", ORIGIN)
        self.git("update-ref", "refs/remotes/origin/main", self.source_sha)

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    def assert_code(self, code: str, *, branch: str = "main", sha: str | None = None):
        with self.assertRaises(SourceCheckoutError) as caught:
            verify_source_checkout(self.root, "mojtaba-arvin/github-repository-bootstrap", sha or self.source_sha, branch)
        self.assertEqual(caught.exception.code, code)

    def test_reads_version_from_exact_prior_source_tree_not_candidate_checkout(self):
        (self.root / "VERSION").write_text("1.0.4\n", encoding="utf-8")
        self.git("add", "VERSION")
        self.git("commit", "-m", "prior release version")
        prior_source_sha = self.git("rev-parse", "HEAD")

        (self.root / "VERSION").write_text("1.0.5\n", encoding="utf-8")
        self.git("add", "VERSION")
        self.git("commit", "-m", "candidate release version")
        candidate_sha = self.git("rev-parse", "HEAD")
        self.assertNotEqual(prior_source_sha, candidate_sha)

        _tree_sha, prior_source_tree = local_source_tree_map(self.root, prior_source_sha)
        self.assertEqual(self.git("rev-parse", "HEAD"), candidate_sha)
        self.assertEqual(read_source_version(self.root, prior_source_tree, {}), "1.0.4\n")

    def test_rejects_missing_version_in_immutable_source_tree(self):
        with self.assertRaisesRegex(SourceCheckoutError, "VERSION file is missing"):
            read_source_version(self.root, {}, {})

    def test_accepts_origin_head_when_present(self):
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.assertEqual(
            verify_source_checkout(self.root, "mojtaba-arvin/github-repository-bootstrap", self.source_sha, "main"),
            self.root.resolve(),
        )

    def test_accepts_valid_default_branch_without_origin_head(self):
        self.assertEqual(
            verify_source_checkout(self.root, "mojtaba-arvin/github-repository-bootstrap", self.source_sha, "main"),
            self.root.resolve(),
        )

    def test_uses_master_when_github_reports_master(self):
        self.git("update-ref", "refs/remotes/origin/master", self.source_sha)
        self.assertEqual(
            verify_source_checkout(self.root, "mojtaba-arvin/github-repository-bootstrap", self.source_sha, "master"),
            self.root.resolve(),
        )

    def test_accepts_default_branch_name_with_slash(self):
        self.git("update-ref", "refs/remotes/origin/release/2026", self.source_sha)
        self.assertEqual(
            verify_source_checkout(
                self.root, "mojtaba-arvin/github-repository-bootstrap", self.source_sha, "release/2026"
            ),
            self.root.resolve(),
        )

    def test_rejects_commit_outside_default_branch_history(self):
        self.git("checkout", "--orphan", "unrelated")
        (self.root / "unrelated.txt").write_text("unrelated\n", encoding="utf-8")
        self.git("add", "unrelated.txt")
        self.git("commit", "-m", "unrelated history")
        unrelated_sha = self.git("rev-parse", "HEAD")
        self.assert_code("SOURCE_COMMIT_NOT_ANCESTOR", sha=unrelated_sha)

    def test_rejects_head_that_differs_from_requested_sha(self):
        self.assert_code("SOURCE_CHECKOUT_INVALID", sha="0" * 40)

    def test_rejects_wrong_origin(self):
        self.git("remote", "set-url", "origin", "https://github.com/someone/else")
        self.assert_code("SOURCE_CHECKOUT_INVALID")

    def test_reports_missing_default_branch_ref_with_stable_code(self):
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.assert_code("SOURCE_DEFAULT_BRANCH_REF_MISSING")


if __name__ == "__main__":
    unittest.main()
