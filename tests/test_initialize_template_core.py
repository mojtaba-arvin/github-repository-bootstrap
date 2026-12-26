from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/github-repository-bootstrap/initialize_template.py"
spec = importlib.util.spec_from_file_location("initialize_template", MODULE)
initializer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(initializer)


class InitializerCoreTests(unittest.TestCase):
    def fixture(self, root: Path) -> None:
        (root / ".github").mkdir()
        shutil.copy2(ROOT / ".github/agent-policy.json", root / ".github/agent-policy.json")
        shutil.copy2(ROOT / "bootstrap-manifest.json", root / "bootstrap-manifest.json")
        template = ROOT / initializer.EXECUTION_SPEC_TEMPLATE
        destination = root / initializer.EXECUTION_SPEC_TEMPLATE
        destination.parent.mkdir(parents=True)
        shutil.copy2(template, destination)

    def test_preview_is_deterministic_and_does_not_write_valid_v2_documents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            before_policy = (root / ".github/agent-policy.json").read_bytes()
            before_manifest = (root / "bootstrap-manifest.json").read_bytes()
            first = initializer.transform(root, "example/project", "main", 1234)
            second = initializer.transform(root, "example/project", "main", 1234)
            self.assertEqual(first, second)
            self.assertEqual(before_policy, (root / ".github/agent-policy.json").read_bytes())
            self.assertEqual(before_manifest, (root / "bootstrap-manifest.json").read_bytes())
            output_manifest = json.loads(first[str(root / "bootstrap-manifest.json")])
            provenance = output_manifest["template_provenance"]
            distribution = output_manifest["template_distribution"]
            self.assertEqual(provenance, {
                "used": True,
                "status": "TEMPLATE_INITIALIZED",
                "source_repository": initializer.SOURCE,
            })
            self.assertEqual(distribution, {
                "source": initializer.SOURCE,
                "repository_template_setting": "NOT_APPLICABLE_TO_DESTINATION",
                "copy_model": "GitHub repository template copy initialized through a reviewed destination pull request",
                "status": "TEMPLATE_INITIALIZED",
            })
            self.assertEqual(output_manifest["applied_state"]["status"], "NOT_RECORDED")
            self.assertEqual(output_manifest["verification"]["state"], "NOT_VERIFIED")
            self.assertEqual(output_manifest["verification"]["evidence"], {})
            initializer.validate_v2(output_manifest)


    def test_creates_missing_execution_specification_and_preserves_existing_owner_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            spec_path = root / initializer.EXECUTION_SPEC_PATH
            changes = initializer.transform(root, "example/project", "main")
            self.assertIn(str(spec_path), changes)
            self.assertEqual(changes[str(spec_path)], (root / initializer.EXECUTION_SPEC_TEMPLATE).read_text(encoding="utf-8"))
            initializer._write_atomically(changes)
            self.assertTrue(spec_path.is_file())
            owner_content = "# Owner-authored execution specification\\n"
            spec_path.write_text(owner_content, encoding="utf-8")
            second = initializer.transform(root, "example/project", "main")
            self.assertNotIn(str(spec_path), second)
            self.assertEqual(spec_path.read_text(encoding="utf-8"), owner_content)

    def test_rejects_execution_specification_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            docs = root / "docs"
            docs.mkdir()
            spec_path = docs / "EXECUTION-SPECIFICATION.md"
            target = root / "owner.md"
            target.write_text("owner content", encoding="utf-8")
            spec_path.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "must not be a symlink"):
                initializer.transform(root, "example/project", "main")

    def test_rejects_missing_execution_specification_template(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            (root / initializer.EXECUTION_SPEC_TEMPLATE).unlink()
            with self.assertRaisesRegex(ValueError, "template is missing"):
                initializer.transform(root, "example/project", "main")

    def test_preserves_schema_and_existing_trusted_actors_and_unrelated_manifest_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            policy_path = root / ".github/agent-policy.json"
            policy = json.loads(policy_path.read_text())
            policy["trusted_actor_ids"] = [101, 202]
            policy_path.write_text(json.dumps(policy), encoding="utf-8")
            manifest_path = root / "bootstrap-manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["identity"]["trusted_actor_ids"] = [101, 202]
            manifest["identity"]["operator_note"] = "preserve"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = initializer.transform(root, "example/project", "trunk", 303)
            output_policy = json.loads(result[str(policy_path)])
            output_manifest = json.loads(result[str(manifest_path)])

            self.assertEqual(output_policy["trusted_actor_ids"], [101, 202, 303])
            self.assertEqual(output_manifest["identity"]["trusted_actor_ids"], [101, 202, 303])
            self.assertEqual(output_manifest["identity"]["operator_note"], "preserve")
            self.assertEqual(output_manifest["verification"]["state"], "NOT_VERIFIED")
            self.assertEqual(output_manifest["verification"]["evidence"], {})
            self.assertEqual(output_manifest["observed_state"]["status"], "NOT_OBSERVED")
            self.assertEqual(output_manifest["applied_state"]["status"], "NOT_RECORDED")
            initializer.validate_v2(output_manifest)

    def test_without_actor_id_preserves_empty_allowlists_for_organization_admin_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            result = initializer.transform(root, "example/organization-project", "main", None)
            output_policy = json.loads(result[str(root / ".github/agent-policy.json")])
            output_manifest = json.loads(result[str(root / "bootstrap-manifest.json")])
            self.assertEqual(output_policy["trusted_actor_ids"], [])
            self.assertEqual(output_manifest["identity"]["trusted_actor_ids"], [])
            self.assertEqual(output_manifest["repository"], "example/organization-project")
            self.assertEqual(output_manifest["template_provenance"]["status"], "TEMPLATE_INITIALIZED")
            self.assertEqual(output_manifest["template_provenance"]["source_repository"], initializer.SOURCE)
            self.assertEqual(output_manifest["template_distribution"]["status"], "TEMPLATE_INITIALIZED")
            self.assertEqual(output_manifest["template_distribution"]["repository_template_setting"], "NOT_APPLICABLE_TO_DESTINATION")

    def test_rejects_policy_manifest_actor_allowlist_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            manifest_path = root / "bootstrap-manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["identity"]["trusted_actor_ids"] = [123]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "allowlists must match"):
                initializer.transform(root, "example/project", "main", None)

    def test_rejects_source_template_invalid_actor_and_invalid_branch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            with self.assertRaisesRegex(ValueError, "source template"):
                initializer.transform(root, initializer.SOURCE, "main", 1234)
            with self.assertRaisesRegex(ValueError, "actor_id"):
                initializer.transform(root, "example/project", "main", 0)
            with self.assertRaisesRegex(ValueError, "branch"):
                initializer.transform(root, "example/project", "bad..branch", 1234)

    def test_rejects_malformed_or_future_manifest_before_mutating(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            manifest_path = root / "bootstrap-manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["schema_version"] = 99
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(ValueError):
                initializer.transform(root, "example/project", "main", 1234)


    def test_installs_safe_default_update_policy_when_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            manifest_path = root / "bootstrap-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest.pop("update_policy", None)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            changes = initializer.transform(root, "example/project", "main")
            output = json.loads(changes[str(manifest_path)])
            self.assertEqual(output["update_policy"], initializer.DEFAULT_UPDATE_POLICY)
            initializer.validate_v2(output)

    def test_preserves_explicit_update_opt_out_and_auto_merge_restriction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            manifest_path = root / "bootstrap-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["update_policy"]["enabled"] = False
            manifest["update_policy"]["auto_merge"] = "never"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            changes = initializer.transform(root, "example/project", "main")
            output = json.loads(changes[str(manifest_path)])
            self.assertFalse(output["update_policy"]["enabled"])
            self.assertEqual(output["update_policy"]["auto_merge"], "never")
            initializer.validate_v2(output)


if __name__ == "__main__":
    unittest.main()
