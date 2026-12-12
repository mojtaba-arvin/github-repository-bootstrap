from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from template_update import decode_local_source_blob, local_source_tree_map, verify_source_checkout  # noqa: E402


class TemplateUpdateWorkflowTests(unittest.TestCase):
    workflow_path = ".github/workflows/template-update.yml"

    def test_deprecation_shim_remains_managed_with_exact_digest(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        entry = manifest["desired_state"]["managed_paths"][self.workflow_path]
        workflow_bytes = (ROOT / self.workflow_path).read_bytes()
        self.assertEqual(entry["owner"], "bootstrap-managed")
        self.assertEqual(entry["source_path"], self.workflow_path)
        self.assertEqual(entry["sha256"], hashlib.sha256(workflow_bytes).hexdigest())

    def test_deprecation_shim_has_no_target_write_permissions_or_credentials(self):
        workflow = (ROOT / self.workflow_path).read_text(encoding="utf-8")
        permissions = workflow.split("permissions:", 1)[1].split("jobs:", 1)[0]
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("Target-local Bootstrap template updates are retired", workflow)
        self.assertIn("operation=template_update_preview", workflow)
        self.assertIn("operation=template_update_apply", workflow)
        self.assertIn("workflows:write", workflow)
        self.assertIn("contents: read", permissions)
        self.assertNotIn("contents: write", permissions)
        self.assertNotIn("workflows: write", permissions)
        self.assertNotIn("issues: write", permissions)
        self.assertNotIn("pull-requests: write", permissions)
        self.assertNotIn("GITHUB_TOKEN", workflow)
        self.assertNotIn("GH_TOKEN", workflow)
        self.assertNotIn("github.token", workflow)
        self.assertNotIn("template_update.py", workflow)
        self.assertNotIn("actions/checkout", workflow)
        self.assertNotIn("operation=preview", workflow)
        self.assertNotIn("operation=apply", workflow)

    def test_agent_documentation_uses_exact_template_update_contract_without_dispatch(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("### Propose a shared baseline update", 1)[1].split("## Development and validation", 1)[0]
        self.assertIn('"operation": "bootstrap.adoption"', section)
        self.assertIn('"operation": "template_update_preview"', section)
        self.assertIn('"operation": "template_update_apply"', section)
        self.assertNotIn('"operation": "preview"', section)
        self.assertNotIn('"operation": "apply"', section)
        self.assertIn('"destination_base_sha"', section)
        self.assertIn('"plan_digest"', section)
        self.assertIn('"idempotency_key": "EXACT_IDEMPOTENCY_KEY_FROM_PREVIEW"', section)
        self.assertIn("deterministic", section.lower())
        self.assertIn("Workflows:write", section)
        self.assertIn("existing_pr", section)
        self.assertNotIn("caller-generated", section.lower())
        self.assertNotIn('"operation": "workflow.dispatch"', section)
        self.assertNotIn('"workflow": "template-update.yml"', section)

        routing = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text(encoding="utf-8")
        routing_section = routing.split("## Shared Bootstrap template updates", 1)[1].split("## Verification", 1)[0]
        adoption = (ROOT / ".agents/skills/bootstrap-adoption/SKILL.md").read_text(encoding="utf-8")
        adoption_section = adoption.split("For a schema-v2 adopter, the agent must:", 1)[1].split("## Gateway child-skill handoff", 1)[0]
        maintenance = (ROOT / "docs/architecture/template-maintenance.md").read_text(encoding="utf-8")
        maintenance_section = maintenance.split("## Operating the updater", 1)[1].split("## ", 1)[0]

        for section_text in (routing_section, adoption_section, maintenance_section):
            self.assertIn("template_update_preview", section_text)
            self.assertIn("template_update_apply", section_text)
            self.assertIn("existing_pr", section_text)
            self.assertIn("idempotency_key", section_text)
            self.assertNotIn('operation: "preview"', section_text)
            self.assertNotIn('operation: "apply"', section_text)
            self.assertNotIn("caller-generated", section_text.lower())
        self.assertIn("Workflows:write", routing_section)
        self.assertIn("workflows:write", adoption_section)
        self.assertIn("Workflows:write", maintenance_section)
        self.assertIn("deterministic `idempotency_key` returned by Preview", maintenance_section)
        self.assertIn("target-local privileged workflow", routing_section)

        initial_adoption = adoption.split("For a schema-v2 adopter, the agent must:", 1)[0]
        self.assertNotIn("template_update_preview", initial_adoption)
        self.assertNotIn("template_update_apply", initial_adoption)

    def test_initial_adoption_apply_guidance_includes_workflow_write_permission(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Applying requires destination Contents:write, Workflows:write, Issues:write, and Pull requests:write.", readme)

        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertIn("Requires gh auth with Contents:write, Workflows:write, Issues:write, and Pull requests:write", makefile)
        self.assertIn("Apply requires destination Contents:write, Workflows:write, Issues:write, and Pull requests:write", makefile)

        architecture = (ROOT / "docs/architecture/bootstrap-adoption-architecture.md").read_text(encoding="utf-8")
        self.assertIn("destination Contents:write, Workflows:write, Issues:write, and Pull requests:write for apply", architecture)
        execution = (ROOT / "docs/architecture/adoption-execution-contract.md").read_text(encoding="utf-8")
        self.assertIn("Contents/Workflows/Issues/Pull requests permissions", execution)

        adoption = (ROOT / ".agents/skills/bootstrap-adoption/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("initial-adoption Apply, the target App write set is `contents:write`, `workflows:write`, `issues:write`, and `pull_requests:write`", adoption)

    def test_policy_still_parses_the_deprecation_shim(self):
        policy = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn(self.workflow_path, policy)

    def test_local_make_target_remains_available_as_maintainer_fallback(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertIn("template-update:", makefile)
        self.assertIn("--source-sha", makefile)
        self.assertIn("--client cli", makefile)

    def test_local_source_checkout_is_bound_to_exact_origin_head_and_default_branch_ancestry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(["git", "-C", str(root), "init", "-b", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Bootstrap Test"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "bootstrap-test@example.invalid"], check=True)
            payload = root / "baseline.txt"
            payload.write_text("verified source\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "baseline.txt"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-m", "test source"], check=True, capture_output=True)
            source_sha = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            subprocess.run([
                "git", "-C", str(root), "remote", "add", "origin",
                "https://github.com/mojtaba-arvin/github-repository-bootstrap.git",
            ], check=True)
            subprocess.run([
                "git", "-C", str(root), "update-ref",
                "refs/remotes/origin/main", source_sha,
            ], check=True)
            subprocess.run([
                "git", "-C", str(root), "symbolic-ref",
                "refs/remotes/origin/HEAD", "refs/remotes/origin/main",
            ], check=True)

            verified = verify_source_checkout(
                root, "mojtaba-arvin/github-repository-bootstrap", source_sha, "main"
            )
            _tree_sha, entries = local_source_tree_map(verified, source_sha)
            cache: dict[str, bytes] = {}
            content = decode_local_source_blob(verified, entries["baseline.txt"], cache)
            self.assertEqual(content, b"verified source\n")

            with self.assertRaisesRegex(ValueError, "origin"):
                verify_source_checkout(root, "someone-else/bootstrap", source_sha, "bootstrap-default")


if __name__ == "__main__":
    unittest.main()
