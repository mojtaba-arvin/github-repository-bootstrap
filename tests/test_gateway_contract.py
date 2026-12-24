from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATEWAY_SHA = "8b0b156156411db9cc4ba964e71cbe420a0dc75a"
TASK_SHA256 = {
    "inspect": "3d3e3f7afa4c3a408792b18ba3279151a2719137de746f15214ec18ac30b64a1",
    "test": "91a57d21cb72ae6cdc34e659debe9fe46df78470765adfef04fa20957e9dfda9",
    "build": "75b21bd10b39d70c0f007be28003b62d3b3c9bf58b9601b0552ec0f3feb47843",
}
INITIALIZER_SHA256 = "fda7c5e07a2b48c2efc7a454c88c1896c1dcb48aa6798becaff7c59dcb2d853b"


class GatewayInstallContractTests(unittest.TestCase):
    def test_policy_uses_common_identity_and_exact_task_allowlist(self):
        policy = json.loads((ROOT / ".github/agent-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(policy, {
            "schema_version": 1,
            "trusted_actor_ids": [],
            "enabled_task_types": ["inspect", "test", "build"],
        })

    def test_gateway_workflow_is_read_only_and_uses_immutable_gateway_pin(self):
        workflow = (ROOT / ".github/workflows/agent-task.yml").read_text(encoding="utf-8")
        self.assertIn("repository: mojtaba-arvin/github-agent-gateway", workflow)
        self.assertIn("ref: ${{ steps.gateway.outputs.ref }}", workflow)
        self.assertIn('policy/.github/agent-gateway.json', workflow)
        self.assertIn('gateway_config.get("gateway_ref")', workflow)
        self.assertNotIn('policy.get("gateway_ref")', workflow)
        self.assertIn('policy/.github/agent-gateway.json', workflow)
        self.assertIn('gateway_config.get("gateway_ref")', workflow)
        self.assertNotIn('policy.get("gateway_ref")', workflow)
        self.assertIn('git -C policy merge-base --is-ancestor "$task_ref" HEAD', workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("pull_request_target", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("secrets.", workflow)

    def test_gateway_self_consumer_config_and_skill_lock_are_consistent(self):
        config = json.loads((ROOT / ".github/agent-gateway.json").read_text(encoding="utf-8"))
        lock = json.loads((ROOT / ".github/agent-gateway-skill.json").read_text(encoding="utf-8"))
        policy = json.loads((ROOT / ".github/agent-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(config["gateway_repository"], "mojtaba-arvin/github-agent-gateway")
        self.assertEqual(config["gateway_repository_id"], 1485549376)
        self.assertEqual(config["gateway_app_id"], 6081322)
        self.assertEqual(config["gateway_visibility"], "public")
        self.assertEqual(config["gateway_skill_version"], "0.3.3")
        self.assertEqual(config["gateway_ref"], GATEWAY_SHA)
        self.assertEqual(lock["source"]["repository_config"], ".github/agent-gateway.json")
        self.assertEqual(lock["source"]["ref_field"], "gateway_ref")
        self.assertEqual(lock["source"]["ref"], config["gateway_ref"])
        self.assertEqual(lock["version"], "0.3.3")
        self.assertNotIn("gateway_ref", policy)

    def test_gateway_capability_document_matches_pinned_baseline_digest(self):
        capabilities = (ROOT / ".github/agent-capabilities.md").read_bytes()
        self.assertEqual(hashlib.sha256(capabilities).hexdigest(),
                         "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58")

    def test_bootstrap_adoption_requires_live_gateway_instance_qualification(self):
        skill = (ROOT / ".agents/skills/bootstrap-adoption/SKILL.md").read_text(encoding="utf-8")
        contract = (ROOT / "docs/architecture/adoption-execution-contract.md").read_text(encoding="utf-8")
        self.assertIn("gateway.instance.qualify", skill)
        self.assertIn("GATEWAY_INSTANCE_QUALIFIED", skill)
        self.assertIn("required_permissions", skill)
        self.assertIn("GH-022", contract)
        self.assertIn("GH-022", skill)

    def test_fixed_scripts_match_recorded_sha256_digests(self):
        for task, expected in TASK_SHA256.items():
            path = ROOT / ".github/agent-tasks" / f"{task}.sh"
            self.assertTrue(path.is_file(), path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected, task)

    def test_manifest_records_provenance_ownership_and_evidence_without_secrets(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 2)
        self.assertEqual(manifest["profile"], "standard-agent")
        self.assertEqual(manifest["desired_state"]["profile"], "standard-agent")
        self.assertEqual(manifest["observed_state"]["status"], "NOT_OBSERVED")
        self.assertNotIn("template", manifest)
        provenance = manifest["template_provenance"]
        distribution = manifest["template_distribution"]
        applied = manifest["applied_state"]
        if provenance.get("status") == "SELF_ADOPTED":
            self.assertTrue(provenance["used"])
            self.assertEqual(provenance["source_repository"], "mojtaba-arvin/github-repository-bootstrap")
            self.assertEqual(applied["status"], "APPLIED")
            self.assertEqual(applied["source_commit"], provenance["source_commit"])
            self.assertEqual(applied["destination_base_sha"], provenance["destination_base_sha"])
            self.assertEqual(distribution["source"], "versioned-self-adoption")
            self.assertEqual(distribution["status"], "SELF_ADOPTED")
        else:
            self.assertEqual(applied["status"], "NOT_RECORDED")
            self.assertFalse(provenance["used"])
            self.assertEqual(distribution["source"], "repository-root")
        managed = manifest["desired_state"]["managed_paths"]
        self.assertIn("reconciliation", managed[".github/agent-policy.json"])
        self.assertIn("reconciliation", managed[".github/workflows/agent-task.yml"])
        self.assertEqual(manifest["template_distribution"]["repository_template_setting"], "ENABLED")
        self.assertEqual(manifest["identity"]["trusted_actor_ids"], [])
        self.assertEqual(manifest["gateway"]["commit"], GATEWAY_SHA)
        self.assertEqual(manifest["gateway"]["repository_id"], 1485549376)
        self.assertEqual(manifest["gateway"]["app_id"], 6081322)
        self.assertEqual(manifest["gateway"]["visibility"], "public")
        self.assertEqual(manifest["gateway"]["skill_version"], "0.3.3")
        gateway_component = manifest["desired_state"]["components"]["github-agent-gateway"]
        self.assertEqual(gateway_component["repository"], manifest["gateway"]["repository"])
        self.assertEqual(gateway_component["version"], "0.3.3")
        self.assertEqual(gateway_component["commit"], manifest["gateway"]["commit"])
        self.assertEqual(manifest["gateway"]["skill_version"], "0.3.3")
        self.assertEqual(gateway_component["commit"], manifest["gateway"]["commit"])
        matrix = json.loads((ROOT / "component-compatibility.json").read_text(encoding="utf-8"))
        self.assertEqual(
            gateway_component["contracts"]["task_workflow_normalized_sha1"],
            matrix["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"],
        )
        for gateway_child_path in (
            ".github/agent-capabilities.md",
            ".github/agent-gateway.json",
            ".github/agent-gateway-skill.json",
        ):
            self.assertEqual(
                manifest["desired_state"]["managed_paths"][gateway_child_path]["owner"],
                "externally-managed",
                gateway_child_path,
            )
        capabilities = (ROOT / ".github/agent-capabilities.md").read_text(encoding="utf-8")
        self.assertIn("GH-022", capabilities)
        self.assertIn("gateway.instance.qualify", capabilities)
        for preserved in (
            "Deployments: read",
            "Contents: read",
            "updated_at",
            "config_sha256",
            "Canonical Gateway lifecycle Skill",
            "not from the list of direct GitHub Connector actions",
        ):
            self.assertIn(preserved, capabilities)
        self.assertEqual(manifest["desired_state"]["managed_paths"][".github/agent-gateway.json"]["owner"], "externally-managed")
        self.assertEqual(manifest["desired_state"]["managed_paths"][".github/agent-gateway-skill.json"]["owner"], "externally-managed")
        self.assertEqual(manifest["gateway"]["initialization_protocol"]["version"], 1)
        self.assertIn(".github/workflows/agent-task.yml", manifest["desired_state"]["managed_paths"])
        self.assertEqual(hashlib.sha256((ROOT / ".github/workflows/agent-task.yml").read_bytes()).hexdigest(), manifest["desired_state"]["managed_paths"][".github/workflows/agent-task.yml"]["sha256"])
        owner_helper = "scripts/github-repository-bootstrap/task_owner_authorization.py"
        self.assertEqual(manifest["desired_state"]["managed_paths"][owner_helper]["owner"], "bootstrap-managed")
        self.assertEqual(
            hashlib.sha256((ROOT / owner_helper).read_bytes()).hexdigest(),
            manifest["desired_state"]["managed_paths"][owner_helper]["sha256"],
        )
        self.assertEqual(manifest["desired_state"]["managed_paths"][".github/workflows/initialize-template.yml"]["sha256"], INITIALIZER_SHA256)
        self.assertEqual(manifest["desired_state"]["managed_paths"][".github/workflows/initialize-template.yml"]["owner"], "bootstrap-managed")
        self.assertEqual(manifest["desired_state"]["managed_paths"]["scripts/github-repository-bootstrap/initialize-template-ci.sh"]["sha256"], "6f65c4924f1e7ea43b716242ed0932f20540c68a0e4d8a087743460c804fc986")
        for path in (".github/workflows/initialize-template.yml", "scripts/github-repository-bootstrap/initialize-template-ci.sh", "scripts/github-repository-bootstrap/initialize_template.py", "scripts/github-repository-bootstrap/gateway_attestation.py", "scripts/check_trusted_actor_policy.py"):
            expected = manifest["desired_state"]["managed_paths"][path]["sha256"]
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), expected, path)
        self.assertEqual(manifest["desired_state"]["managed_paths"][".github/agent-tasks/test.sh"]["sha256"],
                         TASK_SHA256["test"])
        self.assertEqual(manifest["desired_state"]["managed_paths"]["Makefile"]["owner"], "repository-owned")
        serialized = json.dumps(manifest).lower()
        self.assertTrue(manifest["verification"]["evidence"]["task_scripts"]["all_three_sha256_verified"])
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
        self.assertIn("use the connected GitHub integration for ordinary Issue/PR reads", guidance)
        self.assertIn("target-local task-v1 workflow", guidance)

    def test_policy_workflow_rechecks_title_edits_and_aggregates_all_jobs(self):
        workflow = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn("edited", workflow)
        self.assertIn("needs: [policy-tests, branch-name, commit-messages, trusted-actor-policy]", workflow)
        self.assertIn("name: PR gate", workflow)

    def test_template_defaults_to_fail_closed_identity_and_operator_agnostic_setup(self):
        policy = json.loads((ROOT / ".github/agent-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["trusted_actor_ids"], [])
        setup_script = (ROOT / "scripts/github-repository-bootstrap/bootstrap.sh").read_text(encoding="utf-8")
        self.assertNotIn("6056661", setup_script)
        self.assertNotIn("OWNER_ACTOR_ID", setup_script)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Use this template", readme)
        self.assertIn("numeric GitHub user ID", readme)
        self.assertIn("no Organization is required", readme)
        self.assertIn("Template enabled", readme)
        self.assertIn("Organization Projects v2 (GH-018)", readme)

    def test_template_initializer_discovers_destination_and_resets_copied_evidence(self):
        initializer = (ROOT / "scripts/github-repository-bootstrap/initialize-template.sh").read_text(encoding="utf-8")
        self.assertIn("gh repo view", initializer)
        self.assertIn("gh api user --jq .id", initializer)
        self.assertIn("initialize_template.py", initializer)
        core = (ROOT / "scripts/github-repository-bootstrap/initialize_template.py").read_text(encoding="utf-8")
        self.assertIn("validate_v2(manifest)", core)
        self.assertIn('manifest["repository"] = repository', core)
        self.assertIn('"NOT_APPLICABLE_TO_DESTINATION"', core)
        self.assertIn("--apply", initializer)
        self.assertIn("actor_id: int | None = None", core)
        self.assertIn("if actor_id is not None", core)

    def test_template_initializer_has_valid_shell_and_safe_help_mode(self):
        script = ROOT / "scripts/github-repository-bootstrap/initialize-template.sh"
        syntax = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        help_result = subprocess.run(["bash", str(script), "--help"], capture_output=True, text=True)
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("--apply", help_result.stdout)
        source = (ROOT / "scripts/github-repository-bootstrap/initialize_template.py").read_text(encoding="utf-8")
        self.assertIn("Refusing to initialize the source template repository itself", source)
        self.assertIn("initialize_template.py", script.read_text(encoding="utf-8"))

    def test_local_initializer_requires_human_admin_and_rejects_forks(self):
        script = (ROOT / "scripts/github-repository-bootstrap/initialize-template.sh").read_text(encoding="utf-8")
        self.assertIn('gh api "users/$actor_login"', script)
        self.assertIn("viewerPermission", script)
        self.assertIn('[[ "$is_fork" != "false"', script)
        self.assertIn('"$actor_type" != "User"', script)
        self.assertIn('"$permission" != "ADMIN"', script)
        self.assertIn('owner_type="$(gh api "repos/$repository" --jq .owner.type)"', script)
        self.assertIn('owner_id="$(gh api "repos/$repository" --jq .owner.id)"', script)
        self.assertIn('if [[ "$owner_type" == "User" && "$owner_id" == "$actor_id" ]]', script)
        self.assertIn("Trusted actor enrollment skipped", script)
        identity = (ROOT / "scripts/github-repository-bootstrap/bootstrap_identity.py").read_text(encoding="utf-8")
        for contract in ('sender.get("type") != "User"', 'sender["id"] != numeric_id', 'target.get("fork") is not False', 'owner["id"] != numeric_id'):
            self.assertIn(contract, identity)

    def test_local_fallback_is_limited_but_gateway_supports_organization_admins(self):
        script = (ROOT / "scripts/github-repository-bootstrap/initialize-template.sh").read_text(encoding="utf-8")
        self.assertIn('if [[ "$owner_type" == "User" && "$owner_id" == "$actor_id" ]]', script)
        self.assertIn('actor_args=()', script)
        self.assertIn("The existing allowlist is preserved", script)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("The standard Gateway path supports both Personal and Organization-owned destinations", readme)
        self.assertIn("emergency/developer fallback", readme)
        attestation_tests = (ROOT / "tests/test_gateway_attestation.py").read_text(encoding="utf-8")
        self.assertIn("test_accepts_verified_organization_admin_from_exact_gateway_app", attestation_tests)

    def test_policy_gate_requires_admin_for_trusted_actor_allowlist_changes(self):
        workflow = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn("name: Trusted actor policy", workflow)
        self.assertIn("pull-requests: read", workflow)
        self.assertIn("actions: read", workflow)
        self.assertNotIn("administration: read", workflow)
        self.assertIn("ref: ${{ github.event.pull_request.base.sha }}", workflow)
        self.assertIn("needs: [policy-tests, branch-name, commit-messages, trusted-actor-policy]", workflow)
        checker = (ROOT / "scripts/check_trusted_actor_policy.py").read_text(encoding="utf-8")
        self.assertIn('author_association != "OWNER"', checker)
        self.assertIn("trusted actor changes must update agent-policy.json and bootstrap-manifest.json together", checker)

    def test_destination_initialization_workflow_is_gateway_attested_minimal_and_pr_only(self):
        workflow = (ROOT / ".github/workflows/initialize-template.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("run-name: Template initialization / ${{ inputs.gateway_request_id }}", workflow)
        self.assertIn("gateway_request_id:", workflow)
        self.assertIn("gateway_permission_issue_number:", workflow)
        self.assertIn("gateway_requester_login:", workflow)
        self.assertIn("gateway_requester_id:", workflow)
        self.assertIn("gateway_source_issue_number:", workflow)
        self.assertIn("preview_only:", workflow)
        self.assertIn("default: false", workflow)
        self.assertIn("contents: write", workflow)
        self.assertIn("issues: write", workflow)
        self.assertIn("pull-requests: write", workflow)
        self.assertIn("actions/checkout@11d5960a326750d5838078e36cf38b85af677262", workflow)
        self.assertIn("actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065", workflow)
        self.assertIn("ref: ${{ github.sha }}", workflow)
        self.assertIn("current_default_sha", workflow)
        validate_job = workflow.split("validate-preview:", 1)[1].split("create-pr:", 1)[0]
        self.assertNotIn("issues: write", validate_job)
        self.assertNotIn("pull-requests: write", validate_job)
        create_job = workflow.split("create-pr:", 1)[1]
        self.assertIn("contents: write", create_job)
        self.assertIn("issues: write", create_job)
        self.assertIn("pull-requests: write", create_job)
        self.assertIn("gateway_attestation.py", workflow)
        self.assertNotIn("`admin`", workflow)
        self.assertIn("Effective destination permission: admin", workflow)
        self.assertIn('manifest.get("gateway",{}).get("repository")', workflow)
        self.assertNotIn("gh auth", workflow)
        self.assertNotIn("git push origin main", workflow)
        script = ROOT / "scripts/github-repository-bootstrap/initialize-template-ci.sh"
        syntax = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        script_text = script.read_text(encoding="utf-8")
        self.assertIn("gh issue create", script_text)
        self.assertIn("gh pr create", script_text)
        self.assertIn("git push --set-upstream origin", script_text)
        self.assertIn("NO_CHANGES", script_text)
        self.assertIn("existing_pr_number", script_text)
        self.assertIn("Gateway-verified repository administrator", script_text)
        attestation = (ROOT / "scripts/github-repository-bootstrap/gateway_attestation.py").read_text(encoding="utf-8")
        self.assertIn("Gateway App", attestation)
        self.assertIn("trusted_actor_ids", attestation)
        self.assertIn("permission", attestation)
        self.assertIn("workflow_actor_id", attestation)

    def test_manifest_state_cli_accepts_the_current_template_manifest(self):
        result = subprocess.run(
            ["python", "scripts/github-repository-bootstrap/manifest_state.py", "validate"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gateway_docs_separate_target_local_and_central_visibility(self):
        architecture = (ROOT / "docs/ecosystem-architecture.md").read_text(encoding="utf-8")
        capabilities = (ROOT / ".github/agent-capabilities.md").read_text(encoding="utf-8")
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Target-local task-v1", architecture)
        self.assertIn("public upstream Gateway accepts only targets verified as public", architecture)
        self.assertIn("Organization Projects (GH-018)", architecture)
        self.assertIn("same Organization", architecture)
        self.assertIn("No PAT, GitHub App key, installation token", capabilities)
        self.assertIn("cross-repository dispatch is used for task-v1", capabilities)
        self.assertIn("private, internal, or unknown target identifiers", guidance)
