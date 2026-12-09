from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas/package-integrity-v1.schema.json"
FIXTURE_PATH = ROOT / "tests/fixtures/package-integrity/contract-v1.json"


class PackageIntegrityContractTests(unittest.TestCase):
    def test_schema_and_fixture_are_valid_json_and_versioned(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        contract = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(contract["contract_version"], 1)
        self.assertGreaterEqual(len(contract["packages"]), 1)

    def test_package_membership_is_independent_of_ownership(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        package = schema["$defs"]["package"]
        self.assertIn("members", package["required"])
        self.assertIn("dependencies", package["required"])
        self.assertNotIn("owner", package["properties"])
        self.assertNotIn("owner", schema["$defs"]["member"]["properties"])

    def test_required_architecture_dependencies_are_explicit(self):
        contract = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        dependencies = {
            item["path"]: item["requirement"]
            for package in contract["packages"]
            for item in package["dependencies"]
            if item["kind"] == "path"
        }
        expected = {
            "docs/architecture/agent-skill-host-compatibility.md",
            "docs/architecture/bootstrap-adoption-architecture.md",
            "docs/architecture/adoption-execution-contract.md",
        }
        self.assertTrue(expected.issubset(dependencies))
        self.assertTrue(all(dependencies[path] == "required" for path in expected))

    def test_path_schema_rejects_traversal_and_non_posix_forms(self):
        pattern = re.compile(json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]["repository_path"]["pattern"])
        for unsafe in ("../outside.md", "/absolute.md", "a/../b.md", r"a\\b.md", "a//b.md"):
            with self.subTest(path=unsafe):
                self.assertIsNone(pattern.fullmatch(unsafe))
        for safe in ("README.md", "docs/architecture/overview.md"):
            with self.subTest(path=safe):
                self.assertIsNotNone(pattern.fullmatch(safe))


if __name__ == "__main__":
    unittest.main()
