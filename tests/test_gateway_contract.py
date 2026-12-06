from __future__ import annotations

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATEWAY_SHA = "5341146785be34cdf140892a7c965c1099321fc3"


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

    def test_fixed_scripts_exist_and_are_fail_closed(self):
        for task in ("inspect", "test", "build"):
            path = ROOT / ".github/agent-tasks" / f"{task}.sh"
            self.assertTrue(path.is_file(), path)
            self.assertIn("set -euo pipefail", path.read_text(encoding="utf-8"))
        self.assertIn("UNSUPPORTED", (ROOT / ".github/agent-tasks/test.sh").read_text(encoding="utf-8"))
        self.assertIn("UNSUPPORTED", (ROOT / ".github/agent-tasks/build.sh").read_text(encoding="utf-8"))

    def test_root_guidance_routes_runner_work_to_gateway_once(self):
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(guidance.count("## GitHub operations and repository-local execution"), 1)
        self.assertIn("connected GitHub integration directly", guidance)
        self.assertIn("use the standard public GitHub Agent Gateway", guidance)

    def test_bootstrap_script_is_versioned_and_does_not_handle_secrets(self):
        script = (ROOT / "scripts/github-repository-bootstrap/bootstrap.sh").read_text(encoding="utf-8")
        self.assertTrue(script.rstrip().endswith("# github-repository-bootstrap-version: 1"))
        self.assertIn("--required-check-context", script)
        self.assertIn("--verified-check-sha", script)
        self.assertIn("latest_check = max", script)
        self.assertIn("refusing stale success", script)
        self.assertIn("strict_required_status_checks_policy", script)
        self.assertIn('include != ["refs/heads/main"]', script)
        self.assertNotIn("gh secret set", script)
        self.assertNotIn("REPO_AUTOMATION_TOKEN", script)

    def test_policy_workflow_rechecks_title_edits_and_aggregates_all_jobs(self):
        workflow = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn("edited", workflow)
        self.assertIn("needs: [policy-tests, branch-name, commit-messages]", workflow)
        self.assertIn("name: PR gate", workflow)
