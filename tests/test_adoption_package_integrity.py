from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

import adoption
import adoption_apply


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class AdoptionPackagePreviewApplyIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source_root = Path(self.temp.name)
        self.skill_path = "skills/SKILL.md"
        self.dependency_path = "docs/reference.md"
        self.skill = b"[Architecture](../docs/reference.md#overview)\n"
        self.reference = b"# Overview\n"
        for path, content in ((self.skill_path, self.skill), (self.dependency_path, self.reference)):
            target = self.source_root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        contract = {
            "contract_version": 1,
            "packages": [{
                "id": "demo-package",
                "version": 1,
                "members": [{"path": self.skill_path}],
                "dependencies": [{
                    "kind": "path",
                    "path": self.dependency_path,
                    "requirement": "required",
                }],
            }],
        }
        (self.source_root / "package-integrity.json").write_text(json.dumps(contract), encoding="utf-8")
        self.manifest = {
            "schema_version": 2,
            "repository": "mojtaba-arvin/github-repository-bootstrap",
            "desired_state": {"managed_paths": {
                self.skill_path: {
                    "owner": "bootstrap-managed",
                    "source_path": self.skill_path,
                    "sha256": digest(self.skill),
                },
            }},
        }
        self.payloads = {
            "bootstrap-manifest.json": json.dumps(self.manifest).encode(),
            "bootstrap-manifest.schema.json": b"{}",
            "component-compatibility.json": b"{}",
            "component-compatibility.schema.json": b"{}",
            self.skill_path: self.skill,
            self.dependency_path: self.reference,
        }
        self.source_tree = {
            path: {"path": path, "mode": "100644"}
            for path in self.payloads
        }
        self.target = {
            "id": "R_demo",
            "isArchived": False,
            "isDisabled": False,
            "defaultBranchRef": {"name": "main", "target": {"oid": "b" * 40}},
        }
        self.good_destination = {
            self.dependency_path: {"path": self.dependency_path, "type": "blob", "mode": "100644"}
        }

    def source_patches(self):
        return [
            patch("source_checkout.verify_source_checkout"),
            patch("repository_access.resolve_commit"),
            patch("source_checkout.local_source_tree_map", return_value=("d" * 40, self.source_tree)),
            patch("source_checkout.decode_local_source_blob",
                  side_effect=lambda root, entry, cache: self.payloads[entry["path"]]),
            patch("template_update.validate_contract"),
            patch("repository_access.repository_snapshot", return_value=self.target),
            patch("repository_access.tree_map", return_value=("e" * 40, self.good_destination)),
            patch("repository_access.decode_blob",
                  side_effect=lambda repo, entry, cache: self.payloads[entry["path"]]),
        ]

    def test_preview_passes_with_destination_dependency_but_apply_rechecks_and_blocks_if_it_disappears(self):
        patches = self.source_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            preview = adoption.inspect_adoption(
                "example/legacy-project",
                "mojtaba-arvin/github-repository-bootstrap",
                "a" * 40,
                self.source_root,
            )
        self.assertEqual(preview["status"], "READY", preview.get("conflicts"))
        self.assertEqual(preview["package_integrity_validation"]["status"], "READY")
        self.assertIn(self.dependency_path, preview["package_integrity_validation"]["packages"][0]["included_paths"])

        # Apply's own Preview recomputation sees the same pinned destination snapshot.
        source = self.source_patches()
        with (
            source[0], source[1], source[2], source[3], source[4], source[5], source[6], source[7],
            patch("adoption_apply.verify_source_checkout"),
            patch("adoption_apply.resolve_commit"),
            patch("adoption_apply.local_source_tree_map", return_value=("d" * 40, self.source_tree)),
            patch("adoption_apply.decode_local_source_blob",
                  side_effect=lambda root, entry, cache: self.payloads[entry["path"]]),
            patch("adoption_apply.validate_contract"),
            patch("adoption_apply.repository_snapshot", return_value=self.target),
            patch("adoption_apply.tree_map", return_value=("e" * 40, {})),
            patch("adoption_apply.decode_blob",
                  side_effect=lambda repo, entry, cache: self.payloads[entry["path"]]),
            patch("adoption_apply.api") as api_mock,
            patch("adoption_apply.graphql") as graphql_mock,
        ):
            result = adoption_apply.create_adoption_pr(
                "example/legacy-project",
                "mojtaba-arvin/github-repository-bootstrap",
                "a" * 40,
                self.source_root,
                expected_plan_id=preview["plan_id"],
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["package_integrity_validation"]["status"], "BLOCKED")
        self.assertTrue(any(item["reason"] == "PACKAGE_FILE_MISSING" for item in result["conflicts"]))
        api_mock.assert_not_called()
        graphql_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
