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
        self.assertEqual(workflow.count('rev-parse HEAD)" = "$GATEWAY_SOURCE_SHA"'), 2)

    def test_managed_path_hashes_match_installed_bytes(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        for path in (".github/workflows/projects-v2.yml", ".github/project-v2-policy.json"):
            expected = manifest["managed_paths"][path]["sha256"]
            actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            with self.subTest(path=path):
                self.assertEqual(actual, expected)

    def test_policy_is_disabled_until_gateway_app_permission_fix_and_readback(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        policy = json.loads((ROOT / ".github/project-v2-policy.json").read_text(encoding="utf-8"))
        self.assertFalse(policy["enabled"])
        docs = (ROOT / "docs/projects-v2-installation.md").read_text(encoding="utf-8")
        self.assertIn("Projects tab", docs)
        self.assertIn("only the `project` scope", docs)
        self.assertIn("Gateway PR #120", docs)
        self.assertIn("Do not store it in Bootstrap", docs)
        self.assertFalse(manifest["projects_v2"]["policy_enabled"])
        self.assertEqual(manifest["projects_v2"]["state"],
                         "HYBRID_AUTH_PENDING_GATEWAY_PROJECTS_TOKEN_AND_E2E_VERIFICATION")
        self.assertEqual(manifest["projects_v2"]["required_environment"], "github-agent-gateway/github-admin")
        self.assertEqual(manifest["projects_v2"]["required_secret"], "GATEWAY_PROJECTS_TOKEN")
        self.assertEqual(manifest["projects_v2"]["required_token_scopes"], ["project"])
        self.assertEqual(manifest["projects_v2"]["gateway_execution"]["implementation_pr"], 111)
        self.assertEqual(manifest["projects_v2"]["gateway_execution"]["hybrid_auth_pr"], 120)
        self.assertFalse(manifest["projects_v2"]["gateway_execution"]["project_created"])
        self.assertEqual(policy["project_owner"], "mojtaba-arvin")
        self.assertEqual(policy["trusted_actor_ids"], [6056661])

    def test_legacy_local_workflow_is_not_authoritative_and_policy_stays_disabled(self):
        workflow = (ROOT / ".github/workflows/projects-v2.yml").read_text(encoding="utf-8")
        self.assertIn("name: github-admin", workflow)
        self.assertIn("secrets.GATEWAY_PROJECTS_TOKEN", workflow)  # legacy code remains unreachable while policy.enabled is false
        policy = json.loads((ROOT / ".github/project-v2-policy.json").read_text(encoding="utf-8"))
        self.assertFalse(policy["enabled"])
        docs = (ROOT / "docs/projects-v2-installation.md").read_text(encoding="utf-8")
        self.assertIn("legacy target-local workflow remains disabled", docs)
        self.assertIn("github.actor_id == '41898282'", workflow)
        self.assertIn("from gateway.projects_v2 import parse_project_v2_request", workflow)
        self.assertNotIn("repositoryId", workflow)
        self.assertNotIn("public_repo", workflow)
        self.assertIn("agent-project-v2:v1", workflow)
        self.assertIn("github.event.issue.pull_request == null", workflow)


if __name__ == "__main__":
    unittest.main()
