from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "bootstrap-manifest.json"


class ManifestMigrationBaseIntegrityTests(unittest.TestCase):
    def test_every_declared_reconciliation_base_matches_its_sha256(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        managed_paths = manifest["desired_state"]["managed_paths"]
        entries = [
            (managed_path, metadata["reconciliation"])
            for managed_path, metadata in managed_paths.items()
            if isinstance(metadata, dict) and isinstance(metadata.get("reconciliation"), dict)
        ]

        self.assertTrue(entries, "the current manifest should declare reconciliation bases")
        for managed_path, reconciliation in entries:
            with self.subTest(managed_path=managed_path):
                source_path = Path(reconciliation["base_source_path"])
                self.assertFalse(source_path.is_absolute())
                self.assertNotIn("..", source_path.parts)
                base_path = ROOT / source_path
                self.assertTrue(base_path.is_file(), f"missing migration base: {source_path}")
                expected = reconciliation["base_sha256"]
                self.assertRegex(expected, r"^[0-9a-f]{64}$")
                actual = hashlib.sha256(base_path.read_bytes()).hexdigest()
                self.assertEqual(
                    actual,
                    expected,
                    f"migration base digest mismatch for {managed_path}: {source_path}",
                )


if __name__ == "__main__":
    unittest.main()
