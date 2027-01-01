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
    validate_manifest_compatibility,
    validate_matrix,
)

MATRIX = json.loads((ROOT / "component-compatibility.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "component-compatibility.schema.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))


class ComponentCompatibilityTests(unittest.TestCase):
    def test_current_stable_matrix_is_valid(self):
        self.assertEqual(validate_matrix(MATRIX, SCHEMA), [])

    def test_bootstrap_version_marker_matches_matrix(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(version, MATRIX["components"]["github-repository-bootstrap"]["version"])

    def test_supported_combinations_retain_historical_and_current_exact_pairs(self):
        expected = [
            {
                "github-repository-bootstrap": "0.1.0-dev.18",
                "github-agent-gateway": "0.1.0-dev.31"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.19",
                "github-agent-gateway": "0.1.0-dev.39"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.20",
                "github-agent-gateway": "0.1.0-dev.39"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.21",
                "github-agent-gateway": "0.1.0-dev.39"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.22",
                "github-agent-gateway": "0.1.0-dev.39"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.23",
                "github-agent-gateway": "0.1.0-dev.39"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.24",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.26",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.27",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.28",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.29",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.30",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.31",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.32",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.33",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.34",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.35",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.36",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.37",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.38",
                "github-agent-gateway": "0.1.0-rc.5"
            },
            {
                "github-repository-bootstrap": "0.1.0-dev.39",
                "github-agent-gateway": "0.1.0-rc.7"
            },
            {
                "github-repository-bootstrap": "0.1.0",
                "github-agent-gateway": "0.1.0"
            },
            {
                "github-repository-bootstrap": "0.1.0",
                "github-agent-gateway": "0.1.1-rc.2"
            },
            {
                "github-repository-bootstrap": "0.1.0",
                "github-agent-gateway": "0.1.1-rc.3"
            },
            {
                "github-repository-bootstrap": "0.1.0",
                "github-agent-gateway": "0.1.1-rc.4"
            },
            {
                "github-repository-bootstrap": "0.1.0",
                "github-agent-gateway": "0.1.1-rc.5"
            }
        ]
        historical_103_pair = {
            "github-repository-bootstrap": "1.0.3",
            "github-agent-gateway": "0.3.3",
        }
        if historical_103_pair not in expected:
            expected.append(historical_103_pair)
        historical_104_pair = {
            "github-repository-bootstrap": "1.0.4",
            "github-agent-gateway": "0.3.3",
        }
        if historical_104_pair not in expected:
            expected.append(historical_104_pair)
        historical_106_pair = {
            "github-repository-bootstrap": "1.0.6",
            "github-agent-gateway": "0.3.3",
        }
        if historical_106_pair not in expected:
            expected.append(historical_106_pair)
        historical_107_pair = {
            "github-repository-bootstrap": "1.0.7",
            "github-agent-gateway": "0.3.3",
        }
        if historical_107_pair not in expected:
            expected.append(historical_107_pair)
        historical_105_pair = {
            "github-repository-bootstrap": "1.0.5",
            "github-agent-gateway": "0.3.3",
        }
        if historical_105_pair not in expected:
            expected.append(historical_105_pair)
        historical_stable_pair = {
            "github-repository-bootstrap": "0.2.0",
            "github-agent-gateway": "0.1.1",
        }
        if historical_stable_pair not in expected:
            expected.append(historical_stable_pair)
        historical_rc3_pair = {
            "github-repository-bootstrap": "0.2.0-rc.3",
            "github-agent-gateway": "0.1.1-rc.5",
        }
        if historical_rc3_pair not in expected:
            expected.append(historical_rc3_pair)
        historical_rc4_pair = {
            "github-repository-bootstrap": "0.2.0-rc.4",
            "github-agent-gateway": "0.1.1-rc.5",
        }
        if historical_rc4_pair not in expected:
            expected.append(historical_rc4_pair)
        historical_rc1_pair = {
            "github-repository-bootstrap": "0.2.1-rc.1",
            "github-agent-gateway": "0.1.2",
        }
        if historical_rc1_pair not in expected:
            expected.append(historical_rc1_pair)
        historical_021_pair = {
            "github-repository-bootstrap": "0.2.1",
            "github-agent-gateway": "0.1.2",
        }
        if historical_021_pair not in expected:
            expected.append(historical_021_pair)
        historical_022_pair = {
            "github-repository-bootstrap": "0.2.2",
            "github-agent-gateway": "0.1.2",
        }
        if historical_022_pair not in expected:
            expected.append(historical_022_pair)
        historical_026_pair = {
            "github-repository-bootstrap": "0.2.6",
            "github-agent-gateway": "0.2.0",
        }
        if historical_026_pair not in expected:
            expected.append(historical_026_pair)
        historical_027_pair = {
            "github-repository-bootstrap": "0.2.7",
            "github-agent-gateway": "0.2.0",
        }
        if historical_027_pair not in expected:
            expected.append(historical_027_pair)
        historical_028_pair = {
            "github-repository-bootstrap": "0.2.8",
            "github-agent-gateway": "0.2.0",
        }
        if historical_028_pair not in expected:
            expected.append(historical_028_pair)
        historical_029_pair = {
            "github-repository-bootstrap": "0.2.9",
            "github-agent-gateway": "0.2.0",
        }
        if historical_029_pair not in expected:
            expected.append(historical_029_pair)
        historical_0210_pair = {
            "github-repository-bootstrap": "0.2.10",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0210_pair not in expected:
            expected.append(historical_0210_pair)
        historical_0211_pair = {
            "github-repository-bootstrap": "0.2.11",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0211_pair not in expected:
            expected.append(historical_0211_pair)
        historical_0214_pair = {
            "github-repository-bootstrap": "0.2.14",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0214_pair not in expected:
            expected.append(historical_0214_pair)
        historical_0215_pair = {
            "github-repository-bootstrap": "0.2.15",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0215_pair not in expected:
            expected.append(historical_0215_pair)
        historical_0217_pair = {
            "github-repository-bootstrap": "0.2.17",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0217_pair not in expected:
            expected.append(historical_0217_pair)
        historical_0216_pair = {
            "github-repository-bootstrap": "0.2.16",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0216_pair not in expected:
            expected.append(historical_0216_pair)
        historical_0213_pair = {
            "github-repository-bootstrap": "0.2.13",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0213_pair not in expected:
            expected.append(historical_0213_pair)
        historical_0212_pair = {
            "github-repository-bootstrap": "0.2.12",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0212_pair not in expected:
            expected.append(historical_0212_pair)
        historical_025_pair = {
            "github-repository-bootstrap": "0.2.5",
            "github-agent-gateway": "0.2.0",
        }
        if historical_025_pair not in expected:
            expected.append(historical_025_pair)
        historical_024_pair = {
            "github-repository-bootstrap": "0.2.4",
            "github-agent-gateway": "0.2.0",
        }
        if historical_024_pair not in expected:
            expected.append(historical_024_pair)
        historical_023_pair = {
            "github-repository-bootstrap": "0.2.3",
            "github-agent-gateway": "0.2.0",
        }
        if historical_023_pair not in expected:
            expected.append(historical_023_pair)
        historical_0218_pair = {
            "github-repository-bootstrap": "0.2.18",
            "github-agent-gateway": "0.2.0",
        }
        if historical_0218_pair not in expected:
            expected.append(historical_0218_pair)
        historical_0219_pair = {
            "github-repository-bootstrap": "0.2.19",
            "github-agent-gateway": "0.2.0",
        }
        historical_0226_pair = {
            "github-repository-bootstrap": "0.2.26",
            "github-agent-gateway": "0.3.3",
        }
        if historical_0226_pair not in expected:
            expected.append(historical_0226_pair)
        historical_030_pair = {
            "github-repository-bootstrap": "0.3.0",
            "github-agent-gateway": "0.3.3",
        }
        if historical_030_pair not in expected:
            expected.append(historical_030_pair)
        historical_1010_pair = {
            "github-repository-bootstrap": "1.0.10",
            "github-agent-gateway": "0.3.3",
        }
        if historical_1010_pair not in expected:
            expected.append(historical_1010_pair)
        historical_1013_pair = {
            "github-repository-bootstrap": "1.0.13",
            "github-agent-gateway": "0.4.0",
        }
        if historical_1013_pair not in expected:
            expected.append(historical_1013_pair)
        historical_1014_pair = {
            "github-repository-bootstrap": "1.0.14",
            "github-agent-gateway": "0.4.0",
        }
        if historical_1014_pair not in expected:
            expected.append(historical_1014_pair)
        historical_1015_pair = {
            "github-repository-bootstrap": "1.0.15",
            "github-agent-gateway": "0.4.0",
        }
        if historical_1015_pair not in expected:
            expected.append(historical_1015_pair)
        historical_110_pair = {
            "github-repository-bootstrap": "1.1.0",
            "github-agent-gateway": "0.4.0",
        }
        if historical_110_pair not in expected:
            expected.append(historical_110_pair)
        transitional_111_gateway_033_pair = {
            "github-repository-bootstrap": "1.1.1",
            "github-agent-gateway": "0.3.3",
        }
        if transitional_111_gateway_033_pair not in expected:
            expected.append(transitional_111_gateway_033_pair)
        historical_111_gateway_040_pair = {
            "github-repository-bootstrap": "1.1.1",
            "github-agent-gateway": "0.4.0",
        }
        if historical_111_gateway_040_pair not in expected:
            expected.append(historical_111_gateway_040_pair)
        transitional_112_gateway_033_pair = {
            "github-repository-bootstrap": "1.1.2",
            "github-agent-gateway": "0.3.3",
        }
        if transitional_112_gateway_033_pair not in expected:
            expected.append(transitional_112_gateway_033_pair)
        transitional_113_gateway_033_pair = {
            "github-repository-bootstrap": "1.1.3",
            "github-agent-gateway": "0.3.3",
        }
        if transitional_113_gateway_033_pair not in expected:
            expected.append(transitional_113_gateway_033_pair)
        historical_113_gateway_040_pair = {
            "github-repository-bootstrap": "1.1.3",
            "github-agent-gateway": "0.4.0",
        }
        if historical_113_gateway_040_pair not in expected:
            expected.append(historical_113_gateway_040_pair)
        transitional_114_gateway_033_pair = {
            "github-repository-bootstrap": "1.1.4",
            "github-agent-gateway": "0.3.3",
        }
        if transitional_114_gateway_033_pair not in expected:
            expected.append(transitional_114_gateway_033_pair)
        historical_114_gateway_040_pair = {
            "github-repository-bootstrap": "1.1.4",
            "github-agent-gateway": "0.4.0",
        }
        if historical_114_gateway_040_pair not in expected:
            expected.append(historical_114_gateway_040_pair)
        historical_115_gateway_040_pair = {
            "github-repository-bootstrap": "1.1.5",
            "github-agent-gateway": "0.4.0",
        }
        if historical_115_gateway_040_pair not in expected:
            expected.append(historical_115_gateway_040_pair)
        historical_120_gateway_040_pair = {
            "github-repository-bootstrap": "1.2.0",
            "github-agent-gateway": "0.4.0",
        }
        if historical_120_gateway_040_pair not in expected:
            expected.append(historical_120_gateway_040_pair)
        historical_121_gateway_040_pair = {
            "github-repository-bootstrap": "1.2.1",
            "github-agent-gateway": "0.4.0",
        }
        if historical_121_gateway_040_pair not in expected:
            expected.append(historical_121_gateway_040_pair)
        historical_112_gateway_040_pair = {
            "github-repository-bootstrap": "1.1.2",
            "github-agent-gateway": "0.4.0",
        }
        if historical_112_gateway_040_pair not in expected:
            expected.append(historical_112_gateway_040_pair)
        historical_109_pair = {
            "github-repository-bootstrap": "1.0.9",
            "github-agent-gateway": "0.3.3",
        }
        if historical_109_pair not in expected:
            expected.append(historical_109_pair)
        historical_108_pair = {
            "github-repository-bootstrap": "1.0.8",
            "github-agent-gateway": "0.3.3",
        }
        if historical_108_pair not in expected:
            expected.append(historical_108_pair)
        historical_101_pair = {
            "github-repository-bootstrap": "1.0.1",
            "github-agent-gateway": "0.3.3",
        }
        if historical_101_pair not in expected:
            expected.append(historical_101_pair)
        historical_0225_pair = {
            "github-repository-bootstrap": "0.2.25",
            "github-agent-gateway": "0.3.3",
        }
        if historical_0225_pair not in expected:
            expected.append(historical_0225_pair)
        historical_0223_pair = {
            "github-repository-bootstrap": "0.2.23",
            "github-agent-gateway": "0.3.3",
        }
        if historical_0223_pair not in expected:
            expected.append(historical_0223_pair)
        historical_0121_gateway_083_pair = {
            "github-repository-bootstrap": "1.2.1",
            "github-agent-gateway": "0.8.3",
        }
        if historical_0121_gateway_083_pair not in expected:
            expected.append(historical_0121_gateway_083_pair)
        historical_122_gateway_083_pair = {
            "github-repository-bootstrap": "1.2.2",
            "github-agent-gateway": "0.8.3",
        }
        if historical_122_gateway_083_pair not in expected:
            expected.append(historical_122_gateway_083_pair)
        historical_123_gateway_083_pair = {
            "github-repository-bootstrap": "1.2.3",
            "github-agent-gateway": "0.8.3",
        }
        if historical_123_gateway_083_pair not in expected:
            expected.append(historical_123_gateway_083_pair)
        if historical_0219_pair not in expected:
            expected.append(historical_0219_pair)
        unsupported_pairs = [
            item["components"] for item in MATRIX["unsupported_combinations"]
        ]
        self.assertIn(
            {"github-repository-bootstrap": "0.2.20", "github-agent-gateway": "0.3.2"},
            unsupported_pairs,
        )
        self.assertIn(
            {"github-repository-bootstrap": "0.2.22", "github-agent-gateway": "0.3.2"},
            unsupported_pairs,
        )
        current_pair = {
            component_name: component["version"]
            for component_name, component in MATRIX["components"].items()
        }
        current_pair_is_explicitly_unsupported = any(
            item.get("components") == current_pair
            for item in MATRIX["unsupported_combinations"]
        )
        if current_pair not in expected and not current_pair_is_explicitly_unsupported:
            expected.append(current_pair)
        self.assertFalse(current_pair_is_explicitly_unsupported)
        actual = [item["components"] for item in MATRIX["supported_combinations"]]
        self.assertIn(current_pair, actual)
        self.assertEqual(MATRIX["policy_version"], "1.0.54")
        self.assertEqual(MATRIX["components"]["github-agent-gateway"]["version"], "0.8.3")
        self.assertIn({"github-repository-bootstrap": "1.2.1", "github-agent-gateway": "0.8.3"}, actual)
        self.assertIn({"github-repository-bootstrap": "1.2.2", "github-agent-gateway": "0.8.3"}, actual)
        self.assertEqual(MATRIX["components"]["github-agent-gateway"]["commit"], "e2735e19014b2be88633d346fc465056b153a3f2")
        self.assertCountEqual(actual, expected)
        for combination in MATRIX["supported_combinations"]:
            with self.subTest(combination=combination["id"]):
                self.assertTrue(is_compatible(combination, MATRIX["components"]))

    def test_supported_combination_versions_must_be_semver(self):
        matrix = json.loads(json.dumps(MATRIX))
        matrix["supported_combinations"][0]["components"]["github-agent-gateway"] = "main"
        errors = validate_matrix(matrix, SCHEMA)
        self.assertTrue(any("supported_combinations[0].components.github-agent-gateway is not valid SemVer" in error for error in errors))

    def test_installed_task_workflow_matches_pinned_gateway_template_normalized_sha1(self):
        workflow_text = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        begin = "      # BEGIN BOOTSTRAP-MANAGED TASK OWNER OVERLAY"
        end = "      # END BOOTSTRAP-MANAGED TASK OWNER OVERLAY"
        self.assertEqual(workflow_text.count(begin), 1)
        self.assertEqual(workflow_text.count(end), 1)
        start = workflow_text.index(begin)
        finish = workflow_text.index(end)
        self.assertLess(start, finish)
        end_of_marker_line = workflow_text.index("\n", finish) + 1
        normalized = workflow_text[:start] + workflow_text[end_of_marker_line:]
        digest = hashlib.sha1(normalized.replace("\r\n", "\n").encode("utf-8")).hexdigest()
        self.assertIn("workflow_dispatch:", normalized)
        self.assertIn("gateway_request_id", normalized)
        expected = MATRIX["components"]["github-agent-gateway"]["contracts"].get("installed_task_workflow_normalized_sha1", MATRIX["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"])
        self.assertEqual(digest, expected)

    def test_manifest_v2_is_supported_and_legacy_v1_is_not_a_current_combination(self):
        combo = dict(MATRIX["supported_combinations"][0])
        self.assertEqual(combo["manifest_schema"], 2)
        self.assertTrue(is_compatible(combo, MATRIX["components"]))
        combo["manifest_schema"] = 1
        self.assertFalse(is_compatible(combo, MATRIX["components"]))

    def test_current_manifest_and_component_pins_match_matrix(self):
        self.assertEqual(validate_manifest_compatibility(MANIFEST, MATRIX), [])

    def test_bootstrap_release_pins_functional_source_snapshot(self):
        expected_by_version = {
            "1.2.2": "0087d4d27000462a629447723c21c00166fb8b38",
            "1.2.3": "4425b2a7695008e03a6a14f072566727ee01992f",
            "1.2.4": "b597471e79557b9aceb4545ac64dc3ffb994e4a2",
        }
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertIn(version, expected_by_version)
        expected = expected_by_version[version]
        self.assertEqual(MATRIX["components"]["github-repository-bootstrap"]["version"], version)
        self.assertEqual(MANIFEST["desired_state"]["components"]["github-repository-bootstrap"]["version"], version)
        self.assertEqual(MATRIX["components"]["github-repository-bootstrap"]["commit"], expected)
        self.assertEqual(MANIFEST["desired_state"]["components"]["github-repository-bootstrap"]["commit"], expected)

    def test_bootstrap_1_0_12_gateway_0_4_0_pair_is_not_claimed_supported(self):
        old_pair = {
            "github-repository-bootstrap": "1.0.12",
            "github-agent-gateway": "0.4.0",
        }
        actual = [item["components"] for item in MATRIX["supported_combinations"]]
        self.assertNotIn(old_pair, actual)

    def test_manifest_schema_matrix_disagreement_is_rejected(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["schema_version"] = 1
        errors = validate_manifest_compatibility(manifest, MATRIX)
        self.assertTrue(any("schema_version" in error for error in errors))

    def test_manifest_accepts_current_gateway_version_with_immutable_commit(self):
        manifest = json.loads(json.dumps(MANIFEST))
        gateway = manifest["desired_state"]["components"]["github-agent-gateway"]
        gateway["version"] = "0.8.3"
        gateway["channel"] = "stable"
        gateway["commit"] = "a" * 40
        manifest["gateway"]["skill_version"] = "0.8.3"
        manifest["gateway"]["commit"] = "a" * 40
        self.assertEqual(validate_manifest_compatibility(manifest, MATRIX), [])

    def test_manifest_rejects_gateway_version_below_compatibility_floor(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["desired_state"]["components"]["github-agent-gateway"]["version"] = "0.1.0-rc.4"
        manifest["gateway"]["skill_version"] = "0.3.2"
        errors = validate_manifest_compatibility(manifest, MATRIX)
        self.assertTrue(any("below or outside" in error for error in errors))

        older_channel = json.loads(json.dumps(MANIFEST))
        older_channel["desired_state"]["components"]["github-agent-gateway"]["version"] = "0.1.0-dev.40"
        older_channel["gateway"]["skill_version"] = "0.3.2"
        errors = validate_manifest_compatibility(older_channel, MATRIX)
        self.assertTrue(any("below or outside" in error for error in errors))

    def test_manifest_gateway_commit_must_remain_immutable(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["desired_state"]["components"]["github-agent-gateway"]["commit"] = "main"
        errors = validate_manifest_compatibility(manifest, MATRIX)
        self.assertTrue(any("full lowercase 40-character SHA" in error for error in errors))

    def test_unknown_task_contract_is_rejected(self):
        combo = dict(MATRIX["supported_combinations"][0])
        combo["task_contract"] = "task-v2"
        self.assertFalse(is_compatible(combo, MATRIX["components"]))

    def test_superseded_dev25_pair_is_explicitly_unsupported(self):
        combo = next(item for item in MATRIX["unsupported_combinations"] if item["id"] == "bootstrap-dev25-gateway-rc5")
        self.assertIn("VERSION is 0.1.0-dev.24", combo["reason"])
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
