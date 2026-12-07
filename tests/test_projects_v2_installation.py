from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ProjectsV2InstallationTests(unittest.TestCase):
    def test_gateway_source_is_immutable_and_target_has_no_privileged_workflow(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        projects = manifest["projects_v2"]
        self.assertRegex(projects["source_commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(projects["workflow_source"], ".github/workflows/projects-v2-app.yml")
        self.assertEqual(projects["request_marker"], "gateway-project-v2-remote:v1")
        self.assertEqual(projects["gateway_execution"]["source_commit"], projects["source_commit"])
        self.assertFalse((ROOT / ".github/workflows/projects-v2.yml").exists())

    def test_managed_policy_hash_matches_installed_bytes(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        path = ".github/project-v2-policy.json"
        expected = manifest["managed_paths"][path]["sha256"]
        actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        self.assertEqual(actual, expected)

    def test_policy_is_disabled_and_credentials_are_gateway_only(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        policy = json.loads((ROOT / ".github/project-v2-policy.json").read_text(encoding="utf-8"))
        docs = (ROOT / "docs/projects-v2-installation.md").read_text(encoding="utf-8")
        projects = manifest["projects_v2"]
        self.assertFalse(policy["enabled"])
        self.assertFalse(projects["policy_enabled"])
        self.assertEqual(projects["state"], "OPERATIONAL_GATEWAY_REMOTE")
        self.assertEqual(projects["required_environment"], "github-agent-gateway/github-admin")
        self.assertEqual(projects["required_secret"], "GATEWAY_PROJECTS_TOKEN")
        self.assertEqual(projects["required_token_scopes"], ["project"])
        self.assertEqual(projects["request_marker"], "gateway-project-v2-remote:v1")
        self.assertEqual(projects["credential_custody"]["app_key_custody"], "github-agent-gateway/github-admin")
        self.assertFalse(projects["credential_custody"]["target_repository_receives_credentials"])
        self.assertIn("only in the `mojtaba-arvin/github-agent-gateway` repository's protected", docs)
        self.assertIn("Never put any of these values in Bootstrap", docs)
        self.assertIn("classic PAT with exactly the `project` scope", docs)
        self.assertIn("Gateway PR #120", docs)
        self.assertIn("Project created", docs)
        self.assertTrue(projects["gateway_execution"]["project_created"])
        self.assertEqual(projects["gateway_execution"]["project_url"], "https://github.com/users/mojtaba-arvin/projects/2")
        self.assertEqual(projects["gateway_execution"]["verified_run_id"], 47794367779)
        self.assertEqual(projects["gateway_execution"]["issues_verified"], list(range(19, 28)))
        self.assertEqual(projects["gateway_execution"]["fields_verified"]["Priority"], ["P0", "P1", "P2", "P3"])
        self.assertEqual(projects["gateway_execution"]["fields_verified"]["Workstream"], ["Program", "E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8"])
        self.assertIn("OPERATIONAL_GATEWAY_REMOTE", docs)
        self.assertIn("run #47794367779", docs)
        self.assertIn("Project-local policy", docs) if "Project-local policy" in docs else self.assertIn("Target-local policy", docs)
        self.assertEqual(policy["project_owner"], "mojtaba-arvin")
        self.assertEqual(policy["trusted_actor_ids"], [6056661])

    def test_legacy_target_workflow_is_removed_and_no_target_credentials_remain(self):
        workflow_path = ROOT / ".github/workflows/projects-v2.yml"
        self.assertFalse(workflow_path.exists())
        for path in (ROOT / ".github/workflows", ROOT / "docs"):
            for file in path.rglob("*"):
                if file.is_file() and file.suffix in {".yml", ".yaml"}:
                    text = file.read_text(encoding="utf-8")
                    self.assertNotIn("secrets.GATEWAY_APP_PRIVATE_KEY", text)
        docs = (ROOT / "docs/projects-v2-installation.md").read_text(encoding="utf-8")
        self.assertIn("legacy target-local workflow", docs)
        self.assertIn("has been removed", docs)


if __name__ == "__main__":
    unittest.main()
