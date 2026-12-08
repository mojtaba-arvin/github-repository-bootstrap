from __future__ import annotations

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "github-project-template"
POLICY = ROOT / "policies" / "engineering-baseline" / "v1"


class ProjectTemplatePayloadTests(unittest.TestCase):
    def test_public_template_contains_all_required_project_files(self):
        required = [
            "README.md",
            "AGENTS.md",
            "CONTRIBUTING.md",
            "SECURITY.md",
            ".gitignore",
            ".github/PULL_REQUEST_TEMPLATE.md",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            "docs/architecture.md",
            "bootstrap-manifest.yaml",
            ".github/engineering-policy.json",
            ".github/policies/engineering/v1/README.md",
            ".github/policies/engineering/v1/engineering-policy.json",
            ".github/policies/engineering/v1/engineering-policy.schema.json",
            ".github/policies/engineering/v1/STANDARD.md",
        ]
        for relative in required:
            with self.subTest(path=relative):
                self.assertTrue((TEMPLATE / relative).is_file())

    def test_template_policy_is_byte_identical_to_canonical_public_policy(self):
        pairs = [
            ("README.md", ".github/policies/engineering/v1/README.md"),
            ("engineering-policy.json", ".github/policies/engineering/v1/engineering-policy.json"),
            ("engineering-policy.schema.json", ".github/policies/engineering/v1/engineering-policy.schema.json"),
            ("STANDARD.md", ".github/policies/engineering/v1/STANDARD.md"),
            ("engineering-policy.json", ".github/engineering-policy.json"),
        ]
        for source, target in pairs:
            with self.subTest(source=source, target=target):
                self.assertEqual(
                    (POLICY / source).read_bytes(),
                    (TEMPLATE / target).read_bytes(),
                )

    def test_local_policy_keeps_dataset_readiness_non_blocking(self):
        config = json.loads((TEMPLATE / ".github/engineering-policy.json").read_text(encoding="utf-8"))
        self.assertFalse(config["dataset_readiness"]["enabled"])
        self.assertFalse(config["dataset_readiness"]["merge_gate"])
        self.assertTrue(config["dataset_readiness"]["commercial_export_requires_explicit_authorization"])

    def test_issue_and_pr_templates_capture_engineering_evidence(self):
        pr = (TEMPLATE / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
        feature = (TEMPLATE / ".github/ISSUE_TEMPLATE/feature_request.yml").read_text(encoding="utf-8")
        bug = (TEMPLATE / ".github/ISSUE_TEMPLATE/bug_report.yml").read_text(encoding="utf-8")
        for heading in ("Problem and requirement", "Approach", "Changes", "Validation evidence", "Risks and limitations"):
            self.assertIn(heading, pr)
        for field in ("problem", "context", "outcome", "acceptance", "validation"):
            self.assertIn(f"id: {field}", feature)
        for field in ("problem", "context", "reproduction", "acceptance", "validation"):
            self.assertIn(f"id: {field}", bug)

    def test_generated_agent_guidance_is_self_contained_and_public_safe(self):
        agents = (TEMPLATE / "AGENTS.md").read_text(encoding="utf-8")
        readme = (TEMPLATE / "README.md").read_text(encoding="utf-8")
        joined = agents + readme
        self.assertIn(".github/policies/engineering/v1/STANDARD.md", agents)
        self.assertNotIn("mojtaba-arvin/commands", joined)
        self.assertNotIn("SUPERVISOR.md", joined)
        self.assertNotIn("skills/", joined)

    def test_manifest_pins_public_policy_source_and_tracks_managed_digests(self):
        manifest = (TEMPLATE / "bootstrap-manifest.yaml").read_text(encoding="utf-8")
        self.assertIn("repository: mojtaba-arvin/github-repository-bootstrap", manifest)
        self.assertIn("version: 1.0.0", manifest)
        self.assertIn("source_commit: f98bd1ba56c83ae046c239d3019965420575b523", manifest)
        self.assertEqual(manifest.count("sha256: UNCOMPUTED"), 4)
        self.assertIn("owner: repository-owned", manifest)


    def test_root_manifest_records_public_template_pin_and_unpublished_state(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        payload = manifest["public_template_payload"]
        self.assertEqual(payload["source_repository"], "mojtaba-arvin/github-repository-bootstrap")
        self.assertEqual(payload["source_path"], "templates/github-project-template")
        self.assertEqual(payload["source_commit"], "c27418a99cfcc63326bc0694b2d008300a5e89d9")
        self.assertEqual(payload["policy_source_commit"], "f98bd1ba56c83ae046c239d3019965420575b523")
        self.assertEqual(payload["file_count"], 15)
        self.assertEqual(payload["target_repository_state"], "NOT_CREATED")
        self.assertEqual(payload["publication_state"], "NOT_PUBLISHED_OWNER_APPROVAL_REQUIRED")
        self.assertEqual(payload["owner_approval_required"], ["visibility", "license"])
        self.assertFalse(payload["generated_repository_verified"])
        self.assertFalse(manifest["template"]["used"])


if __name__ == "__main__":
    unittest.main()
