from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/github-repository-bootstrap/release_metadata.py"
sys.path.insert(0, str(SCRIPT.parent))
from release_metadata import validate_release_metadata


class ReleaseMetadataTests(unittest.TestCase):
    def test_accepts_exact_tag_and_release_title(self):
        validate_release_metadata({"tag_name": "v1.2.3-rc.1", "name": "v1.2.3-rc.1"})

    def test_rejects_product_prefix_and_other_title_decoration(self):
        invalid_titles = [
            "Bootstrap-v1.2.3",
            "github-repository-bootstrap-v1.2.3",
            "v1.2.3 (stable)",
            "v1.2.3 ",
        ]
        for name in invalid_titles:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "exactly equal"):
                validate_release_metadata({"tag_name": "v1.2.3", "name": name})

    def test_rejects_missing_or_malformed_identity_fields(self):
        invalid_payloads = [
            None,
            [],
            {},
            {"tag_name": "", "name": ""},
            {"tag_name": "v1.2.3"},
            {"tag_name": "v1.2.3", "name": None},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                validate_release_metadata(payload)

    def test_cli_accepts_valid_payload_and_rejects_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            payload = Path(directory) / "release.json"
            payload.write_text(json.dumps({"tag_name": "v1.2.3", "name": "v1.2.3"}), encoding="utf-8")
            valid = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(payload)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(valid.returncode, 0, valid.stderr)
            self.assertIn("Release title matches tag", valid.stdout)

            payload.write_text(json.dumps({"tag_name": "v1.2.3", "name": "Bootstrap-v1.2.3"}), encoding="utf-8")
            invalid = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(payload)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(invalid.returncode, 1)
            self.assertIn("must exactly equal", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
