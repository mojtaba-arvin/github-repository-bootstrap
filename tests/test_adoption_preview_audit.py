from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

import adoption
import adoption_apply
from hash_validation import HashValidationError
from preview_audit import finalize_preview


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PreviewAuditTests(unittest.TestCase):
    def make_plan(self):
        data = b"bootstrap content"
        sha = digest(data)
        return {
            "status": "READY",
            "repository": "owner/project",
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "a" * 40,
            "destination_base_sha": "b" * 40,
            "default_branch": "main",
            "operations": [{"path": ".agents/skills/x/SKILL.md", "sha256": sha}],
            "source_verification": [{
                "path": ".agents/skills/x/SKILL.md", "status": "VERIFIED",
                "actual_sha256": sha, "expected_sha256": sha, "code": None,
            }],
            "destination_verification": [{
                "path": ".agents/skills/x/SKILL.md", "status": "ABSENT",
                "actual_sha256": None, "expected_sha256": sha, "code": None,
            }],
            "adopt_identical": [],
            "preserved_destination_paths": [],
            "conflicts": [],
            "summary": {"create": 1, "adopt_identical": 0, "preserved": 0, "conflicts": 0},
        }

    def test_preview_has_stable_plan_id_and_auditable_file_change(self):
        first = finalize_preview(self.make_plan())
        second = finalize_preview(self.make_plan())
        self.assertEqual(first["plan_id"], second["plan_id"])
        self.assertEqual(first["preview_report"]["plan_id"], first["plan_id"])
        self.assertEqual(first["preview_report"]["hash_verification"]["status"], "PASS")
        self.assertEqual(first["preview_report"]["tool"]["version"], (ROOT / "VERSION").read_text(encoding="utf-8").strip())
        self.assertEqual(len(first["preview_report"]["tool"]["sha256"]), 64)
        self.assertEqual(first["file_decisions"][0]["status"], "MATCH")
        self.assertEqual(first["file_decisions"][0]["decision"], "ADD")
        self.assertEqual(first["preview_report"]["file_changes"][0]["after_sha256"], digest(b"bootstrap content"))

    def test_plan_id_binds_package_integrity_validation_evidence(self):
        first_plan = self.make_plan()
        first_plan["package_integrity_validation"] = {
            "status": "READY", "diagnostics": [], "packages": [{"package": "demo", "included_paths": ["a.md"]}]
        }
        second_plan = self.make_plan()
        second_plan["package_integrity_validation"] = {
            "status": "BLOCKED", "diagnostics": [{"code": "PACKAGE_FILE_MISSING", "target": "a.md"}],
            "packages": [{"package": "demo", "included_paths": ["a.md"]}]
        }
        self.assertNotEqual(finalize_preview(first_plan)["plan_id"], finalize_preview(second_plan)["plan_id"])

    def test_plan_id_changes_when_destination_identity_changes(self):
        first = finalize_preview(self.make_plan())
        changed = self.make_plan()
        changed["destination_base_sha"] = "c" * 40
        second = finalize_preview(changed)
        self.assertNotEqual(first["plan_id"], second["plan_id"])

    def test_file_decisions_cover_noop_conflict_and_preserve(self):
        noop = self.make_plan()
        sha = digest(b"bootstrap content")
        noop["operations"] = []
        noop["adopt_identical"] = [{"path": ".agents/skills/x/SKILL.md"}]
        noop["destination_verification"][0].update({
            "status": "VERIFIED_IDENTICAL", "actual_sha256": sha,
        })
        self.assertEqual(finalize_preview(noop)["file_decisions"][0]["decision"], "NOOP")

        conflict = self.make_plan()
        conflict["destination_verification"][0].update({
            "status": "BLOCKED", "actual_sha256": digest(b"local edit"), "code": "DESTINATION_PATH_COLLISION",
        })
        conflict["conflicts"] = [{"path": ".agents/skills/x/SKILL.md", "reason": "DESTINATION_PATH_COLLISION"}]
        decision = finalize_preview(conflict)["file_decisions"][0]
        self.assertEqual(decision["status"], "CONFLICT")
        self.assertEqual(decision["decision"], "CONFLICT")
        self.assertEqual(decision["before_sha256"], digest(b"local edit"))

        preserved = self.make_plan()
        preserved["source_verification"] = []
        preserved["destination_verification"] = [{
            "path": "README.md", "status": "PRESERVED", "actual_sha256": digest(b"owner file"),
        }]
        preserved["operations"] = []
        preserved["preserved_destination_paths"] = ["README.md"]
        decision = finalize_preview(preserved)["file_decisions"][0]
        self.assertEqual(decision["status"], "MATCH")
        self.assertEqual(decision["decision"], "PRESERVE")
        self.assertEqual(decision["before_sha256"], digest(b"owner file"))
        self.assertEqual(decision["after_sha256"], digest(b"owner file"))

    def test_generated_fields_updated_is_reported_as_update(self):
        plan = self.make_plan()
        before = digest(b"old generated gateway locator")
        planned = digest(b"new generated gateway locator")
        plan["destination_verification"][0].update({
            "status": "GENERATED_FIELDS_UPDATED",
            "actual_sha256": before,
            "planned_sha256": planned,
            "planned_mode": "100644",
        })
        decision = finalize_preview(plan)["file_decisions"][0]
        self.assertEqual(decision["status"], "MATCH")
        self.assertEqual(decision["decision"], "UPDATE")
        self.assertEqual(decision["before_sha256"], before)
        self.assertEqual(decision["after_sha256"], planned)

    def test_preserved_agent_policy_customization_is_not_a_conflict(self):
        plan = self.make_plan()
        path = ".github/agent-policy.json"
        before = digest(b"consumer trusted actor allowlist")
        plan["source_verification"] = [{
            "path": path, "status": "VERIFIED", "actual_sha256": digest(b"upstream policy"),
            "expected_sha256": digest(b"upstream policy"), "code": None,
        }]
        plan["destination_verification"] = [{
            "path": path, "status": "PRESERVED_CUSTOMIZATION", "code": "AGENT_POLICY_CUSTOMIZATION_PRESERVED",
            "expected_sha256": digest(b"upstream policy"), "actual_sha256": before,
            "planned_sha256": before, "mode": "100644", "planned_mode": "100644",
        }]
        plan["operations"] = []
        plan["preserved_destination_paths"] = [path]
        plan["conflicts"] = []
        result = finalize_preview(plan)
        decision = result["file_decisions"][0]
        self.assertEqual(decision["path"], path)
        self.assertEqual(decision["status"], "MATCH")
        self.assertEqual(decision["decision"], "PRESERVE")
        self.assertEqual(decision["before_sha256"], before)
        self.assertEqual(decision["after_sha256"], before)
        self.assertEqual(result["preview_report"]["counts"]["conflict"], 0)

    def test_preserved_destination_path_wins_over_source_only_entry(self):
        plan = self.make_plan()
        path = ".github/agent-policy.json"
        plan["source_verification"][0]["path"] = path
        plan["destination_verification"] = []
        plan["preserved_destination_paths"] = [path]
        decision = finalize_preview(plan)["file_decisions"][0]
        self.assertEqual(decision["path"], path)
        self.assertEqual(decision["status"], "MATCH")
        self.assertEqual(decision["decision"], "PRESERVE")

    def test_blocked_destination_remains_conflict_even_when_listed_as_preserved(self):
        plan = self.make_plan()
        path = ".github/agent-policy.json"
        plan["source_verification"][0]["path"] = path
        plan["destination_verification"][0].update({
            "path": path,
            "status": "BLOCKED",
            "actual_sha256": digest(b"local edit"),
            "code": "DESTINATION_PATH_COLLISION",
        })
        plan["preserved_destination_paths"] = [path]
        decision = finalize_preview(plan)["file_decisions"][0]
        self.assertEqual(decision["status"], "CONFLICT")
        self.assertEqual(decision["decision"], "CONFLICT")

    def test_broken_hasher_aborts_preview_as_validation_error(self):
        path = ".agents/skills/x/SKILL.md"
        data = b"valid source bytes"
        manifest = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(data)}
        }}}
        with patch.object(adoption, "sha256", side_effect=HashValidationError("injected digest failure")):
            with self.assertRaises(HashValidationError):
                adoption.plan_adoption(
                    repository="owner/project",
                    source_commit="a" * 40,
                    destination_base_sha="b" * 40,
                    source_manifest=manifest,
                    source_files={path: data}, source_modes={path: "100644"},
                    destination_files={}, destination_modes={},
                )

    def test_cli_reports_validation_error_without_write_intent(self):
        stdout = __import__("io").StringIO()
        argv = ["adoption.py", "--target-repository", "owner/project", "--source-sha", "a" * 40, "--client", "cli"]
        with patch.object(sys, "argv", argv), \
             patch("subprocess.run", return_value=subprocess.CompletedProcess(["gh"], 0, "", "")), \
             patch.object(adoption, "inspect_adoption", side_effect=HashValidationError("injected")), \
             patch.object(adoption_apply, "create_adoption_pr") as apply_pr, \
             patch("sys.stdout", stdout):
            result = adoption.main()
        payload = json.loads(stdout.getvalue())
        self.assertEqual(result, 4)
        self.assertEqual(payload["status"], "VALIDATION_ERROR")
        self.assertTrue(payload["no_writes"])
        self.assertEqual(payload["operations"], [])
        self.assertEqual(payload["conflicts"], [])
        apply_pr.assert_not_called()

    def test_apply_requires_exact_plan_id_before_any_write(self):
        with patch("adoption.inspect_adoption", return_value={
            "status": "READY", "plan_id": "a" * 64, "default_branch": "main", "destination_base_sha": "b" * 40,
        }), patch.object(adoption_apply, "source_bundle") as source_bundle, \
             patch.object(adoption_apply, "_open_adoption_issue") as create_issue, \
             patch.object(adoption_apply, "api") as api:
            result = adoption_apply.create_adoption_pr(
                "owner/project", "mojtaba-arvin/github-repository-bootstrap",
                "c" * 40, ROOT, expected_plan_id="d" * 64,
            )
        self.assertEqual(result["status"], "STALE_PREVIEW")
        source_bundle.assert_not_called()
        create_issue.assert_not_called()
        api.assert_not_called()

    def test_apply_rechecks_second_recomputed_plan_before_any_write(self):
        selected = {"desired_state": {"managed_paths": {}}}
        with patch("adoption.inspect_adoption", return_value={
            "status": "READY", "plan_id": "a" * 64, "default_branch": "main", "destination_base_sha": "b" * 40,
        }), patch.object(adoption_apply, "source_bundle", return_value=({}, selected, {}, {}, {}, {}, {})), \
             patch.object(adoption_apply, "load_package_contract", return_value=({}, set())), \
             patch.object(adoption_apply, "validate_adoption_package", return_value={"status": "READY", "diagnostics": []}), \
             patch.object(adoption_apply, "repository_snapshot", return_value={
                 "defaultBranchRef": {"name": "main", "target": {"oid": "b" * 40}}
             }), patch.object(adoption_apply, "tree_map", return_value=("t" * 40, {})), \
             patch.object(adoption_apply, "plan_adoption", return_value={
                 "status": "READY", "conflicts": [], "operations": [],
                 "summary": {"conflicts": 0, "create": 0, "adopt_identical": 0},
             }), patch.object(adoption_apply, "sha256", return_value="c" * 64), \
             patch.object(adoption_apply, "finalize_preview", return_value={
                 "plan_id": "z" * 64, "operations": [],
             }), patch.object(adoption_apply, "api") as api, \
             patch.object(adoption_apply, "_open_adoption_issue") as create_issue:
            result = adoption_apply.create_adoption_pr(
                "owner/project", "mojtaba-arvin/github-repository-bootstrap",
                "c" * 40, ROOT, expected_plan_id="a" * 64,
            )
        self.assertEqual(result["status"], "STALE_PREVIEW")
        api.assert_not_called()
        create_issue.assert_not_called()

    def test_apply_without_preview_id_is_blocked_before_any_write(self):
        with patch("adoption.inspect_adoption") as inspect, \
             patch.object(adoption_apply, "api") as api:
            result = adoption_apply.create_adoption_pr(
                "owner/project", "mojtaba-arvin/github-repository-bootstrap",
                "c" * 40, ROOT,
            )
        self.assertEqual(result["status"], "BLOCKED_PREVIEW_ID_REQUIRED")
        inspect.assert_not_called()
        api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
