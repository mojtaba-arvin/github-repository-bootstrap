from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/github-repository-bootstrap/manifest_state.py"
MANIFEST = ROOT / "bootstrap-manifest.json"


class RepositoryAdministrationContractTests(unittest.TestCase):
    def validate(self, document: dict) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(CLI), "validate", "--manifest", str(path)],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )

    def test_current_manifest_declares_separate_admin_desired_and_observed_state(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        admin = manifest["repository_administration"]
        self.assertEqual(admin["contract_version"], 1)
        self.assertIs(admin["desired"]["allow_auto_merge"], True)
        self.assertIs(admin["desired"]["delete_branch_on_merge"], True)
        self.assertEqual(admin["desired"]["merge_methods"], "PRESERVE_EXISTING")
        self.assertEqual(admin["desired"]["rulesets"], "PRESERVE_EXISTING")
        self.assertEqual(admin["observed"]["status"], "NOT_OBSERVED")
        self.assertEqual(admin["reconciliation"]["status"], "NOT_REQUESTED")

    def test_manifest_validation_accepts_admin_contract(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        result = self.validate(manifest)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_admin_contract_rejects_disabled_auto_merge_desired_state(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        manifest["repository_administration"]["desired"]["allow_auto_merge"] = False
        result = self.validate(manifest)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("repository_administration", result.stderr)

    def test_admin_contract_accepts_both_branch_deletion_policy_values(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for value in (True, False):
            with self.subTest(delete_branch_on_merge=value):
                candidate = json.loads(json.dumps(manifest))
                candidate["repository_administration"]["desired"]["delete_branch_on_merge"] = value
                result = self.validate(candidate)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_admin_contract_rejects_non_boolean_branch_deletion_policy_values(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for value in (None, "false", 0, 1, []):
            with self.subTest(delete_branch_on_merge=value):
                candidate = json.loads(json.dumps(manifest))
                candidate["repository_administration"]["desired"]["delete_branch_on_merge"] = value
                result = self.validate(candidate)
                self.assertNotEqual(result.returncode, 0)

    def test_legacy_manifest_without_admin_contract_remains_valid(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        manifest.pop("repository_administration")
        result = self.validate(manifest)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
