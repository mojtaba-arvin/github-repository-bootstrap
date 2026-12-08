from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATEWAY_SHA = "5341146785be34cdf140892a7c965c1099321fc3"
BOOTSTRAP_SOURCE_SHA = "25ec1d693b8c925dcb2f510def1c7b6362da51be"
CANONICAL_TASK_SHA256 = {
    "inspect": "debeff93bd8a53211255dcf85294cdca5b45febffffba1f7d4365566d2771619",
    "test": "91a57d21cb72ae6cdc34e659debe9fe46df78470765adfef04fa20957e9dfda9",
    "build": "75b21bd10b39d70c0f007be28003b62d3b3c9bf58b9601b0552ec0f3feb47843",
}


class GatewayInstallContractTests(unittest.TestCase):
    def test_policy_uses_common_identity_and_exact_task_allowlist(self):
        policy = json.loads((ROOT / ".github/agent-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(policy, {
            "schema_version": 1,
            "gateway_ref": GATEWAY_SHA,
            "trusted_actor_ids": [6056661],
            "enabled_task_types": ["inspect", "test", "build"],
        })

    def test_gateway_workflow_is_read_only_and_uses_immutable_gateway_pin(self):
        workflow = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        self.assertIn("repository: mojtaba-arvin/github-agent-gateway", workflow)
        self.assertIn("ref: ${{ steps.gateway.outputs.ref }}", workflow)
        self.assertIn('git -C policy merge-base --is-ancestor "$task_ref" HEAD', workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("pull_request_target", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("secrets.", workflow)

    def test_fixed_scripts_match_the_canonical_immutable_commands_source(self):
        for task, expected in CANONICAL_TASK_SHA256.items():
            path = ROOT / ".github/agent-tasks" / f"{task}.sh"
            self.assertTrue(path.is_file(), path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected, task)
        self.assertEqual(BOOTSTRAP_SOURCE_SHA, "25ec1d693b8c925dcb2f510def1c7b6362da51be")

    def test_manifest_records_provenance_ownership_and_evidence_without_secrets(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["profile"], "standard-agent")
        self.assertFalse(manifest["template"]["used"])
        self.assertIsNone(manifest["template"]["source_commit"])
        self.assertEqual(manifest["gateway"]["commit"], GATEWAY_SHA)
        self.assertEqual(manifest["bootstrap"]["source_commit"], BOOTSTRAP_SOURCE_SHA)
        self.assertIn(".github/workflows/agent-task.yml", manifest["managed_paths"])
        self.assertEqual(manifest["managed_paths"][".github/agent-tasks/test.sh"]["sha256"],
                         CANONICAL_TASK_SHA256["test"])
        self.assertEqual(manifest["managed_paths"]["Makefile"]["owner"], "repository-owned")
        serialized = json.dumps(manifest).lower()
        for forbidden in ("private_key", "token_value", "ghp_", "github_pat_", "secret_value"):
            self.assertNotIn(forbidden, serialized)

    def test_makefile_exposes_existing_unittest_suite_to_generic_gateway_test(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertIn("test:", makefile)
        self.assertIn("python3 -m unittest discover -s tests -v", makefile)

    def test_fixed_scripts_are_fail_closed(self):
        self.assertIn("UNSUPPORTED_TEST_LAYOUT", (ROOT / ".github/agent-tasks/test.sh").read_text(encoding="utf-8"))
        self.assertIn("UNSUPPORTED_BUILD_LAYOUT", (ROOT / ".github/agent-tasks/build.sh").read_text(encoding="utf-8"))

    def test_root_guidance_routes_runner_work_to_gateway_once(self):
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(guidance.count("## GitHub operations and repository-local execution"), 1)
        self.assertIn("connected GitHub integration directly", guidance)
        self.assertIn("target-local task-v1 workflow", guidance)

    def test_policy_workflow_rechecks_title_edits_and_aggregates_all_jobs(self):
        workflow = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn("edited", workflow)
        self.assertIn("needs: [policy-tests, branch-name, commit-messages]", workflow)
        self.assertIn("name: PR gate", workflow)

    def test_bootstrap_has_no_target_specific_projects_v2_integration(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("projects_v2", manifest)
        self.assertNotIn(".github/project-v2-policy.json", manifest["managed_paths"])
        self.assertFalse((ROOT / ".github/project-v2-policy.json").exists())
        self.assertFalse((ROOT / ".github/workflows/projects-v2.yml").exists())
        self.assertFalse((ROOT / "docs/projects-v2-installation.md").exists())
        self.assertFalse((ROOT / "tests/test_projects_v2_installation.py").exists())
        for base in (ROOT / ".github", ROOT / "docs", ROOT / "README.md", ROOT / "bootstrap-manifest.json"):
            files = [base] if base.is_file() else [p for p in base.rglob("*") if p.is_file()]
            for path in files:
                content = path.read_text(encoding="utf-8")
                self.assertNotIn("GATEWAY_PROJECTS_TOKEN", content, str(path))
                self.assertNotIn("gateway-project-v2-remote:v1", content, str(path))
                self.assertNotIn("projects_v2", content, str(path))

    def test_template_is_personal_first_and_does_not_install_organization_features(self):
        template = (ROOT / "templates/github-project-template/README.md").read_text(encoding="utf-8")
        self.assertIn("Personal-owned repository or an Organization-owned repository", template)
        self.assertIn("does not install a Gateway workflow", template)
        self.assertIn("does not request Organization permissions", template)
        self.assertIn("private, operator-owned Gateway fork", template)

    def test_gateway_docs_separate_target_local_and_central_visibility(self):
        architecture = (ROOT / "docs/ecosystem-architecture.md").read_text(encoding="utf-8")
        capabilities = (ROOT / ".github/agent-capabilities.md").read_text(encoding="utf-8")
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Target-local task-v1", architecture)
        self.assertIn("public Gateway Issue Inbox accepts only targets verified as public", architecture)
        self.assertIn("Organization Projects (GH-018)", architecture)
        self.assertIn("same Organization", architecture)
        self.assertIn("does not send target identifiers or task payloads", capabilities)
        self.assertIn("private targets require a private, operator-owned Gateway fork", guidance)
