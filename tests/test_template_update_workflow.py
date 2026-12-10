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

from template_update import (  # noqa: E402
    decode_local_source_blob,
    local_source_tree_map,
    verify_source_checkout,
)


class TemplateUpdateWorkflowTests(unittest.TestCase):
    workflow_path = ".github/workflows/template-update.yml"

    def test_workflow_is_registered_as_bootstrap_managed_with_exact_digest(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        entry = manifest["desired_state"]["managed_paths"][self.workflow_path]
        workflow_bytes = (ROOT / self.workflow_path).read_bytes()
        self.assertEqual(entry["owner"], "bootstrap-managed")
        self.assertEqual(entry["source_path"], self.workflow_path)
        self.assertEqual(entry["sha256"], hashlib.sha256(workflow_bytes).hexdigest())

    def test_workflow_exposes_gateway_dispatch_correlation_and_immutable_source_input(self):
        workflow = (ROOT / self.workflow_path).read_text(encoding="utf-8")
        self.assertIn("run-name: Template update / " + "$" + "{{ inputs.gateway_request_id }}", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertRegex(workflow, r"(?m)^      gateway_request_id:$")
        self.assertRegex(workflow, r"(?m)^      source_sha:$")
        self.assertIn("request_id_input: \"gateway_request_id\"", (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text(encoding="utf-8"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("gateway-request:v1", readme)
        self.assertIn('"schema_version": 1', readme)
        self.assertIn('"request_id": "agent-20261209-template-update-0001"', readme)
        self.assertIn('"request_id_input": "gateway_request_id"', readme)
        self.assertIn("Existing-consumer upgrade", readme)
        self.assertIn("does not need to be cloned", readme)
        routing = (ROOT / ".agents/skills/github-operation-routing/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("workflow is absent because the consumer predates this feature", routing)
        self.assertIn("After the workflow is present on the target default branch, use Gateway", routing)

    def test_workflow_uses_target_scoped_least_privilege_token_and_pinned_action(self):
        workflow = (ROOT / self.workflow_path).read_text(encoding="utf-8")
        self.assertRegex(workflow, r"(?m)^permissions:$")
        self.assertRegex(workflow, r"(?m)^  contents: read$")
        self.assertIn("      contents: write", workflow)
        self.assertIn("      issues: write", workflow)
        self.assertIn("      pull-requests: write", workflow)
        self.assertIn("GITHUB_TOKEN: " + "$" + "{{ github.token }}", workflow)
        self.assertRegex(workflow, r"(?m)^        uses: actions/setup-python@[0-9a-f]{40}$")
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("pull_request_target", workflow)

    def test_workflow_verifies_default_branch_and_source_ancestry_then_uses_canonical_engine(self):
        workflow = (ROOT / self.workflow_path).read_text(encoding="utf-8")
        updater = (ROOT / "scripts/github-repository-bootstrap/template_update.py").read_text(encoding="utf-8")
        self.assertIn('GITHUB_REF" != "refs/heads/$DEFAULT_BRANCH"', workflow)
        self.assertIn('default_ref="$(git -C "$source_dir" ls-remote --symref origin HEAD | awk', workflow)
        self.assertIn('source_branch="${default_ref#refs/heads/}"', workflow)
        self.assertIn('default_tracking_ref="refs/remotes/origin/$source_branch"', workflow)
        self.assertIn('origin "$default_ref:$default_tracking_ref"', workflow)
        self.assertIn('symbolic-ref refs/remotes/origin/HEAD "$default_tracking_ref"', workflow)
        self.assertIn('merge-base --is-ancestor "$SOURCE_SHA" "$default_tracking_ref"', workflow)
        self.assertNotIn("refs/remotes/origin/bootstrap-default", workflow)
        self.assertNotIn('default_ref="$(git ls-remote --symref origin HEAD', workflow)
        self.assertIn("--source-root \"$source_dir\"", workflow)
        self.assertIn('parser.add_argument(\n        "--source-root"', updater)
        self.assertIn("verify_source_checkout", updater)
        policy = (ROOT / ".github/workflows/policy.yml").read_text(encoding="utf-8")
        self.assertIn(".github/workflows/template-update.yml", policy)

    def test_local_make_target_remains_available_as_maintainer_fallback(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertIn("template-update:", makefile)
        self.assertIn("--source-sha", makefile)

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
