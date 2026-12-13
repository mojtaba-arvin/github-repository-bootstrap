from __future__ import annotations

import hashlib
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))
import hash_validation as hv

class HashValidationTests(unittest.TestCase):
    def test_known_answers_and_edge_payloads(self):
        payloads = [b"", b"abc", b"\x00\xff\x80binary", "متن فارسی".encode()]
        payloads += [bytes((i % 256 for i in range(size))) for size in (1, 55, 56, 63, 64, 65, 4096, 1024 * 1024)]
        for payload in payloads:
            with self.subTest(length=len(payload)):
                self.assertEqual(hv.verified_sha256(payload), hashlib.sha256(payload).hexdigest())

    def test_all_bootstrap_managed_manifest_entries_verify(self):
        import json
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        entries = manifest["desired_state"]["managed_paths"]
        self.assertGreater(len(entries), 0)
        managed = [(path, item) for path, item in entries.items() if item.get("owner") == "bootstrap-managed"]
        self.assertGreater(len(managed), 0)
        verified = 0
        for path, item in managed:
            source_path = item.get("source_path", path)
            content = (ROOT / source_path).read_bytes()
            with self.subTest(path=path):
                self.assertEqual(hv.verified_sha256(content), item["sha256"])
                verified += 1
        self.assertEqual(verified, len(managed))

    def test_broken_primary_hash_is_validation_error_not_conflict(self):
        with patch.object(hv, "_primary_sha256", return_value="0" * 64):
            with self.assertRaises(hv.HashValidationError):
                hv.verified_sha256(b"healthy file")
    
    def test_missing_independent_verifier_fails_closed(self):
        with patch.object(hv, "_verifier_command", side_effect=hv.HashValidationError("missing")):
            with self.assertRaises(hv.HashValidationError):
                hv.verified_sha256(b"healthy file")

    def test_external_verifier_nonzero_exit_fails_closed(self):
        def failed(*args, **kwargs):
            return subprocess.CompletedProcess(args[0], 1, b"", b"failure")
        with patch.object(hv, "_verifier_command", return_value=["fake"]), self.assertRaises(hv.HashValidationError):
            hv._external_sha256(b"x", runner=failed)

    def test_external_verifier_malformed_output_fails_closed(self):
        def malformed(*args, **kwargs):
            return subprocess.CompletedProcess(args[0], 0, b"not-a-digest  -\n", b"")
        with patch.object(hv, "_verifier_command", return_value=["fake"]), self.assertRaises(hv.HashValidationError):
            hv._external_sha256(b"x", runner=malformed)

    def test_path_aware_digest_wrapper_preserves_validation_context(self):
        with patch.object(hv, "verified_sha256", side_effect=hv.HashValidationError("injected verifier failure")):
            with self.assertRaises(hv.HashValidationError) as raised:
                hv.sha256(b"payload", path="docs/policy.md")
        self.assertEqual(raised.exception.path, "docs/policy.md")

if __name__ == "__main__":
    unittest.main()
