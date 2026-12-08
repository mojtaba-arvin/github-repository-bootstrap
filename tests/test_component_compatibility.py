from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_component_compatibility import (  # noqa: E402
    COMPONENTS,
    is_compatible,
    validate_commit_ref,
    validate_matrix,
)

MATRIX = json.loads((ROOT / "component-compatibility.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "component-compatibility.schema.json").read_text(encoding="utf-8"))


class ComponentCompatibilityTests(unittest.TestCase):
    def test_current_development_matrix_is_valid(self):
        self.assertEqual(validate_matrix(MATRIX, SCHEMA), [])

    def test_bootstrap_version_marker_matches_matrix(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(version, MATRIX["components"]["github-repository-bootstrap"]["version"])

    def test_supported_exact_version_combination_is_accepted(self):
        combo = MATRIX["supported_combinations"][0]
        self.assertTrue(is_compatible(combo, MATRIX["components"]))

    def test_installed_task_workflow_matches_pinned_gateway_template_blob(self):
        workflow = (ROOT / ".github/workflows/agent-task.yml").read_bytes().replace(b"\\r\\n", b"\\n")
        header = f"blob {len(workflow)}\\0".encode("ascii")
        digest = hashlib.sha1(header + workflow).hexdigest()
        expected = MATRIX["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"]
        self.assertEqual(digest, expected)

    def test_unknown_manifest_schema_and_task_contract_are_rejected(self):
        combo = dict(MATRIX["supported_combinations"][0])
        combo["manifest_schema"] = 2
        self.assertFalse(is_compatible(combo, MATRIX["components"]))
        combo = dict(MATRIX["supported_combinations"][0])
        combo["task_contract"] = "task-v2"
        self.assertFalse(is_compatible(combo, MATRIX["components"]))

    def test_intentionally_incompatible_protocol_is_rejected(self):
        combo = MATRIX["unsupported_combinations"][0]
        self.assertFalse(is_compatible(combo, MATRIX["components"]))

    def test_install_refs_require_full_immutable_commit_sha(self):
        self.assertTrue(validate_commit_ref("0" * 40))
        for value in ("main", "v1.0.0", "abc1234", "0" * 39, "A" * 40):
            with self.subTest(value=value):
                self.assertFalse(validate_commit_ref(value))

    def test_invalid_component_sha_fails_matrix_validation(self):
        matrix = json.loads(json.dumps(MATRIX))
        matrix["components"]["github-repository-bootstrap"]["commit"] = "main"
        errors = validate_matrix(matrix, SCHEMA)
        self.assertTrue(any("components.github-repository-bootstrap.commit" in error and "does not match pattern" in error for error in errors))

    def test_unsupported_combination_cannot_be_mislabeled_as_supported(self):
        matrix = json.loads(json.dumps(MATRIX))
        incompatible = matrix["unsupported_combinations"][0]
        matrix["supported_combinations"].append(incompatible)
        errors = validate_matrix(matrix, SCHEMA)
        self.assertTrue(any("supported_combinations contains an incompatible" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
