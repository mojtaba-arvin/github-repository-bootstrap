from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from validate_package_integrity import load_contract, validate_package


class PackageIntegrityValidatorTests(unittest.TestCase):
    def make_case(self, files, dependencies=None, destination_files=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        source = root / "source"
        destination = root / "destination"
        source.mkdir()
        destination.mkdir()
        for path, content in files.items():
            target = source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        for path, content in (destination_files or {}).items():
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        contract = {
            "contract_version": 1,
            "packages": [{
                "id": "test-package",
                "version": 1,
                "members": [{"path": "skills/SKILL.md"}],
                "dependencies": dependencies or []
            }]
        }
        contract_path = root / "contract.json"
        contract_path.write_text(json.dumps(contract), encoding="utf-8")
        return load_contract(contract_path), source, destination

    def test_complete_package_passes(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/architecture.md#adoption-contract)",
            "references/architecture.md": "# Adoption Contract\n"
        }, [{"kind": "path", "path": "references/architecture.md", "requirement": "required"}])
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "READY", result["diagnostics"])

    def test_missing_required_reference_fails(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/missing.md)"
        }, [{"kind": "path", "path": "references/missing.md", "requirement": "required"}])
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("PACKAGE_FILE_MISSING", {item["code"] for item in result["diagnostics"]})

    def test_invalid_heading_anchor_fails(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/architecture.md#not-here)",
            "references/architecture.md": "# Correct Heading\n"
        }, [{"kind": "path", "path": "references/architecture.md", "requirement": "required"}])
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("ANCHOR_MISSING", {item["code"] for item in result["diagnostics"]})

    def test_source_file_outside_package_is_not_implicitly_available(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../docs/architecture.md)",
            "docs/architecture.md": "# Architecture\n"
        })
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("LINK_TARGET_NOT_DECLARED", {item["code"] for item in result["diagnostics"]})

    def test_destination_file_satisfies_an_explicit_dependency(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/architecture.md)"
        }, [{"kind": "path", "path": "references/architecture.md", "requirement": "required"}],
           {"references/architecture.md": "# Architecture\n"})
        result = validate_package(contract, source, destination, install_paths={"skills/SKILL.md"})
        self.assertEqual(result["status"], "READY", result["diagnostics"])

    def test_source_only_dependency_is_not_treated_as_installed_in_preview_mode(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/architecture.md)",
            "references/architecture.md": "# Architecture\n"
        }, [{"kind": "path", "path": "references/architecture.md", "requirement": "required"}])
        result = validate_package(contract, source, destination, install_paths={"skills/SKILL.md"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("PACKAGE_FILE_MISSING", {item["code"] for item in result["diagnostics"]})

    def test_non_regular_destination_dependency_fails_closed(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/architecture.md)"
        }, [{"kind": "path", "path": "references/architecture.md", "requirement": "required"}])
        result = validate_package(
            contract,
            source,
            destination,
            install_paths={"skills/SKILL.md"},
            invalid_destination_paths={"references/architecture.md"},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("PACKAGE_FILE_UNSAFE", {item["code"] for item in result["diagnostics"]})

    def test_external_links_are_checked_structurally_without_network(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Good](https://example.com/docs) [Bad](https:///missing-host) [Mail](mailto:team@example.com)"
        })
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("EXTERNAL_LINK_MALFORMED", {item["code"] for item in result["diagnostics"]})

    def test_valid_external_link_passes_without_network(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[External](https://example.com/docs)"
        })
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "READY", result["diagnostics"])

    def test_safe_parent_relative_path_is_resolved_inside_package(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Architecture](../references/architecture.md)",
            "references/architecture.md": "# Architecture\n"
        }, [{"kind": "path", "path": "references/architecture.md", "requirement": "required"}])
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "READY", result["diagnostics"])

    def test_path_escape_is_rejected(self):
        contract, source, destination = self.make_case({
            "skills/SKILL.md": "[Escape](../../../../outside.md)"
        })
        result = validate_package(contract, source, destination)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("LINK_PATH_ESCAPES_PACKAGE", {item["code"] for item in result["diagnostics"]})

    def test_package_dependency_closure_is_transitive(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        source = root / "source"
        source.mkdir()
        (source / "a.md").write_text("[B](b.md)", encoding="utf-8")
        (source / "b.md").write_text("[C](c.md)", encoding="utf-8")
        (source / "c.md").write_text("# C", encoding="utf-8")
        contract_path = root / "contract.json"
        contract_path.write_text(json.dumps({"contract_version": 1, "packages": [
            {"id": "a-package", "version": 1, "members": [{"path": "a.md"}],
             "dependencies": [{"kind": "package", "package_id": "b-package", "requirement": "required"}]},
            {"id": "b-package", "version": 1, "members": [{"path": "b.md"}],
             "dependencies": [{"kind": "path", "path": "c.md", "requirement": "required"}]}
        ]}), encoding="utf-8")
        result = validate_package(load_contract(contract_path), source)
        self.assertEqual(result["status"], "READY", result["diagnostics"])
        self.assertEqual(result["packages"][0]["included_paths"], ["a.md", "b.md", "c.md"])


if __name__ == "__main__":
    unittest.main()
