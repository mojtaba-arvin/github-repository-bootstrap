from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from scripts.validate_gateway_child_pin import validate_gateway_child_pin


class GatewayChildPinValidationTests(unittest.TestCase):
    def make_root(self, *, locator_version="0.3.3", lock_version="0.3.3", gateway_ref="8b0b156156411db9cc4ba964e71cbe420a0dc75a", lock_ref=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / ".github").mkdir()
        ref = gateway_ref
        locator = {
            "schema_version": 1,
            "gateway_repository": "mojtaba-arvin/github-agent-gateway",
            "gateway_ref": ref,
            "gateway_repository_id": 1485549376,
            "gateway_app_id": 6081322,
            "gateway_visibility": "public",
            "gateway_skill_version": locator_version,
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": lock_ref or ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": lock_version,
        }
        manifest = {
            "schema_version": 2,
            "gateway": {
                "repository": "mojtaba-arvin/github-agent-gateway",
                "commit": ref,
                "repository_id": 1485549376,
                "app_id": 6081322,
                "visibility": "public",
                "skill_version": locator_version,
            },
            "desired_state": {
                "components": {
                    "github-agent-gateway": {
                        "repository": "mojtaba-arvin/github-agent-gateway",
                        "version": locator_version,
                        "channel": "stable",
                        "commit": ref,
                    }
                }
            },
        }
        (root / ".github/agent-gateway.json").write_text(json.dumps(locator), encoding="utf-8")
        (root / ".github/agent-gateway-skill.json").write_text(json.dumps(lock), encoding="utf-8")
        (root / "bootstrap-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return root, ref

    def test_current_repository_pin_matches_exact_gateway_version(self):
        root = Path(__file__).resolve().parents[1]
        version = validate_gateway_child_pin(root, lambda repository, ref: "0.8.3")
        self.assertEqual(version, "0.8.3")

    def test_exact_pinned_gateway_version_is_required(self):
        root, ref = self.make_root()
        version = validate_gateway_child_pin(root, lambda repository, pinned_ref: "0.3.3")
        self.assertEqual(version, "0.3.3")

    def test_rejects_stale_skill_lock_even_when_locator_and_lock_agree(self):
        root, _ = self.make_root(locator_version="0.2.3", lock_version="0.2.3")
        with self.assertRaisesRegex(ValueError, "pinned Gateway VERSION='0.3.3'"):
            validate_gateway_child_pin(root, lambda repository, ref: "0.3.3")

    def test_rejects_consistent_but_outdated_gateway_child(self):
        root, _ = self.make_root(locator_version="0.3.2", lock_version="0.3.2", gateway_ref="a0c9a59c003816de20e03106278b654ad3d894e7")
        with self.assertRaisesRegex(ValueError, "below minimum supported"):
            validate_gateway_child_pin(root, lambda repository, ref: "0.3.2")

    def test_rejects_manifest_gateway_pin_drift(self):
        root, _ = self.make_root()
        manifest_path = root / "bootstrap-manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["gateway"]["skill_version"] = "0.3.2"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifest Gateway pin disagrees"):
            validate_gateway_child_pin(root, lambda repository, ref: "0.3.3")

    def test_rejects_skill_lock_bound_to_a_different_ref(self):
        root, _ = self.make_root(lock_ref="b" * 40)
        with self.assertRaisesRegex(ValueError, "same immutable source"):
            validate_gateway_child_pin(root, lambda repository, ref: "0.3.3")


if __name__ == "__main__":
    unittest.main()
