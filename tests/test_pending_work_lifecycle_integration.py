from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption import select_adoption_manifest  # noqa: E402

ARTIFACTS = (
    ".github/workflows/pending-actions.yml",
    ".github/workflows/pending-actions-manual.yml",
    "docs/architecture/pending-work-recovery.md",
    "scripts/github-repository-bootstrap/pending_actions.py",
    "schemas/pending-actions-v2.schema.json",
    "scripts/github-repository-bootstrap/configure_auto_merge.py",
)


class PendingWorkLifecycleIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))

    def test_all_lifecycle_artifacts_are_bootstrap_managed_and_digest_pinned(self):
        paths = self.manifest["desired_state"]["managed_paths"]
        for path in ARTIFACTS:
            with self.subTest(path=path):
                entry = paths[path]
                self.assertEqual(entry["owner"], "bootstrap-managed")
                self.assertEqual(entry["source_path"], path)
                actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                self.assertEqual(entry["sha256"], actual)

    def test_standard_adoption_profile_includes_all_lifecycle_artifacts(self):
        selected = select_adoption_manifest(self.manifest, "standard-agent")
        paths = selected["desired_state"]["managed_paths"]
        for path in ARTIFACTS:
            with self.subTest(path=path):
                self.assertEqual(paths[path]["owner"], "bootstrap-managed")
                self.assertEqual(paths[path]["source_path"], path)

    def test_template_update_source_manifest_exposes_the_same_managed_artifacts(self):
        paths = self.manifest["desired_state"]["managed_paths"]
        self.assertTrue(all(paths[path]["owner"] == "bootstrap-managed" for path in ARTIFACTS))
        self.assertTrue(all((ROOT / path).is_file() for path in ARTIFACTS))


if __name__ == "__main__":
    unittest.main()
