from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ProjectsV2InstallationTests(unittest.TestCase):
    def test_gateway_source_is_immutable_and_placeholder_is_absent(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        workflow = (ROOT / ".github/workflows/projects-v2.yml").read_text(encoding="utf-8")
        source_sha = manifest["projects_v2"]["source_commit"]
        self.assertRegex(source_sha, r"^[0-9a-f]{40}$")
        self.assertIn(f"GATEWAY_SOURCE_SHA: {source_sha}", workflow)
        self.assertNotIn("REPLACE_WITH_MERGED_GATEWAY_COMMIT_SHA", workflow)
        self.assertEqual(workflow.count("GATEWAY_SOURCE_SHA must be a full lowercase 40-character commit SHA"), 2)
        self.assertEqual(workflow.count('[[ ! "${GATEWAY_SOURCE_SHA}" =~ ^[0-9a-f]{40}$ ]]'), 2)
        self.assertEqual(workflow.count('rev-parse HEAD)" = "${GATEWAY_SOURCE_SHA}"'), 2)

    def test_managed_path_hashes_match_installed_bytes(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        for path in (".github/workflows/projects-v2.yml", ".github/project-v2-policy.json"):
            expected = manifest["managed_paths"][path]["sha256"]
            actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            with self.subTest(path=path):
                self.assertEqual(actual, expected)

    def test_policy_is_disabled_until_environment_and_token_are_configured(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        policy = json.loads((ROOT / ".github/project-v2-policy.json").read_text(encoding="utf-8"))
        self.assertFalse(policy["enabled"])
        docs = (ROOT / "docs/projects-v2-installation.md").read_text(encoding="utf-8")
        self.assertIn("Projects tab", docs)
        self.assertIn("only the `project` scope", docs)
        self.assertFalse(manifest["projects_v2"]["policy_enabled"])
        self.assertEqual(manifest["projects_v2"]["state"],
                         "INSTALLED_DISABLED_PENDING_ENVIRONMENT_AND_TOKEN")
        self.assertEqual(manifest["projects_v2"]["required_environment"], "github-admin")
        self.assertEqual(manifest["projects_v2"]["required_secret"], "GATEWAY_PROJECTS_TOKEN")
        self.assertEqual(manifest["projects_v2"]["required_token_scopes"], ["project"])
        self.assertEqual(policy["project_owner"], "mojtaba-arvin")
        self.assertEqual(policy["trusted_actor_ids"], [6056661])

    def test_workflow_uses_protected_apply_environment_and_dedicated_token(self):
        workflow = (ROOT / ".github/workflows/projects-v2.yml").read_text(encoding="utf-8")
        self.assertIn("name: github-admin", workflow)
        self.assertIn("secrets.GATEWAY_PROJECTS_TOKEN", workflow)
        self.assertIn("github.actor_id == '41898282'", workflow)
        self.assertIn("from gateway.projects_v2 import parse_project_v2_request", workflow)
        self.assertNotIn("repositoryId", workflow)
        self.assertNotIn("public_repo", workflow)
        self.assertIn("agent-project-v2:v1", workflow)
        self.assertIn("github.event.issue.pull_request == null", workflow)


if __name__ == "__main__":
    unittest.main()
