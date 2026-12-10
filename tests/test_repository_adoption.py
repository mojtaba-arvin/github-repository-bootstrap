from __future__ import annotations

import copy
import hashlib
import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption import (
    ADOPTION_EXCLUDED_PATHS,
    AGENTS_GUIDANCE,
    plan_adoption,
    plan_agents_guidance,
    path_ancestor_conflicts,
    route_existing_manifest,
    select_adoption_manifest,
    valid_relative_path,
)  # noqa: E402
from adoption_apply import build_adopted_manifest  # noqa: E402
from adoption_migrate import prepare_manifest_migration  # noqa: E402


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class AdoptionPlanTests(unittest.TestCase):
    def setUp(self):
        self.path = ".agents/skills/example/SKILL.md"
        self.content = b"---\nname: example\n---\n"
        self.manifest = {
            "schema_version": 2,
            "repository": "mojtaba-arvin/github-repository-bootstrap",
            "desired_state": {
                "managed_paths": {
                    self.path: {
                        "owner": "bootstrap-managed",
                        "source_path": self.path,
                        "sha256": digest(self.content),
                    },
                    "AGENTS.md": {"owner": "repository-owned"},
                    "scripts/owner.sh": {"owner": "owner-managed"},
                }
            },
        }
        self.kwargs = {
            "repository": "owner/legacy-project",
            "source_commit": "a" * 40,
            "destination_base_sha": "b" * 40,
            "source_manifest": self.manifest,
            "source_files": {self.path: self.content},
            "source_modes": {self.path: "100644"},
            "destination_files": {},
            "destination_modes": {},
        }

    def plan(self, **overrides):
        args = copy.deepcopy(self.kwargs)
        args.update(overrides)
        return plan_adoption(**args)

    def test_missing_managed_file_is_proposed_for_creation(self):
        result = self.plan()
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["summary"]["create"], 1)
        self.assertEqual(result["operations"][0]["path"], self.path)
        self.assertEqual(result["destination_verification"][0]["status"], "ABSENT")
        self.assertEqual(result["destination_verification"][0]["expected_sha256"], digest(self.content))
        self.assertEqual(result["operations"][0]["sha256"], digest(self.content))

    def test_byte_identical_existing_file_is_adopted_without_rewrite(self):
        result = self.plan(
            destination_files={self.path: self.content},
            destination_modes={self.path: "100644"},
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["adopt_identical"][0]["path"], self.path)
        self.assertEqual(result["destination_verification"][0]["status"], "VERIFIED_IDENTICAL")
        self.assertEqual(result["destination_verification"][0]["actual_sha256"], digest(self.content))

    def test_identical_content_with_mode_only_drift_plans_a_mode_reconciliation(self):
        result = self.plan(
            destination_files={self.path: self.content},
            destination_modes={self.path: "100755"},
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["operations"][0]["path"], self.path)
        self.assertEqual(result["operations"][0]["mode"], "100644")
        self.assertEqual(result["reconciliation_evidence"][0]["kind"], "MODE_ONLY_DRIFT")
        self.assertEqual(result["summary"]["reconciled"], 1)

    def test_verified_three_way_rule_merges_non_overlapping_destination_customization(self):
        root = Path(__file__).resolve().parents[1]
        path = ".github/agent-capabilities.md"
        base = (root / "migration-bases/gateway-capabilities-v1.md").read_bytes()
        source = (root / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        destination = base + b"\n\n# local note\n"
        manifest = {
            "schema_version": 2,
            "repository": "mojtaba-arvin/github-repository-bootstrap",
            "desired_state": {"managed_paths": {
                path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(source), "reconciliation": {"version": 1, "migration_id": "gateway-capabilities-v1", "base_source_path": "migration-bases/gateway-capabilities-v1.md", "base_sha256": digest(base)}}
            }},
        }
        result = plan_adoption(
            repository="owner/legacy-project",
            source_commit="a" * 40,
            destination_base_sha="b" * 40,
            source_manifest=manifest,
            source_files={path: source},
            source_modes={path: "100644"},
            destination_files={path: destination},
            destination_modes={path: "100644"},
            reconciliation_bases={path: base},
            reconciliation_rules={path: {
                "version": 1,
                "migration_id": "gateway-capabilities-v1",
                "base_sha256": digest(base),
            }},
        )
        self.assertEqual(result["status"], "READY")
        operation = result["operations"][0]
        merged = __import__("base64").b64decode(operation["content_base64"])
        self.assertIn(b"## Required operation routing", merged)
        self.assertIn(b"# local note", merged)
        self.assertEqual(result["reconciliation_evidence"][0]["kind"], "THREE_WAY_MERGE")

    def test_different_existing_file_blocks_all_operations(self):
        result = self.plan(
            destination_files={self.path: b"local custom skill"},
            destination_modes={self.path: "100644"},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["conflicts"][0]["reason"], "DESTINATION_PATH_COLLISION")

    def test_unmanaged_source_paths_are_not_candidates(self):
        args = copy.deepcopy(self.kwargs)
        args["source_files"]["AGENTS.md"] = b"source guidance"
        args["source_modes"]["AGENTS.md"] = "100644"
        result = plan_adoption(**args)
        self.assertEqual([x["path"] for x in result["operations"]], [self.path])
        self.assertEqual(result["preserved_destination_paths"], [])

    def test_destination_files_outside_managed_set_are_preserved(self):
        result = self.plan(
            destination_files={"README.md": b"project readme", "src/main.py": b"application"},
            destination_modes={"README.md": "100644", "src/main.py": "100644"},
        )
        self.assertEqual(result["preserved_destination_paths"], ["README.md", "src/main.py"])

    def test_directory_collision_is_not_treated_as_a_missing_file(self):
        result = self.plan(
            destination_files={self.path: b""},
            destination_modes={self.path: "040000"},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["conflicts"][0]["reason"], "DESTINATION_NOT_REGULAR_FILE")

    def test_source_digest_mismatch_blocks_plan(self):
        result = self.plan(source_files={self.path: b"unexpected source bytes"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["conflicts"][0]["reason"], "SOURCE_DIGEST_MISMATCH")

    def test_missing_source_blob_has_path_specific_diagnostic(self):
        result = self.plan(source_files={})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["conflicts"][0]["reason"], "SOURCE_FILE_MISSING")
        self.assertEqual(result["source_verification"][0]["code"], "SOURCE_FILE_MISSING")
        self.assertEqual(result["source_verification"][0]["path"], self.path)
        self.assertEqual(result["source_verification"][0]["expected_sha256"], digest(self.content))

    def test_unsafe_source_mode_has_path_specific_diagnostic(self):
        result = self.plan(source_modes={self.path: "120000"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["conflicts"][0]["reason"], "SOURCE_MODE_UNSAFE")
        self.assertEqual(result["source_verification"][0]["code"], "SOURCE_MODE_UNSAFE")
        self.assertEqual(result["source_verification"][0]["mode"], "120000")

    def test_verified_source_digest_and_mode_are_reported(self):
        result = self.plan()
        self.assertEqual(result["source_verification"], [{
            "path": self.path,
            "source_path": self.path,
            "owner": "bootstrap-managed",
            "status": "VERIFIED",
            "code": None,
            "mode": "100644",
            "expected_sha256": digest(self.content),
            "actual_sha256": digest(self.content),
        }])

    def test_unsafe_paths_are_rejected(self):
        for value in ("../escape", "/absolute", "a//b", "a/./b", "folder/", "a\\b"):
            self.assertFalse(valid_relative_path(value), value)

    def test_invalid_repository_and_mutable_or_invalid_sha_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "owner/name"):
            self.plan(repository="not-a-repository")
        with self.assertRaisesRegex(ValueError, "full lowercase 40-character"):
            self.plan(source_commit="main")

    def test_existing_manifest_routes_to_adopt_migrate_sync_or_block(self):
        self.assertEqual(route_existing_manifest(None), "ADOPT")
        self.assertEqual(route_existing_manifest({"schema_version": 1}), "MIGRATE")
        self.assertEqual(route_existing_manifest({"schema_version": 2}), "SYNC")
        self.assertEqual(route_existing_manifest({"schema_version": 3}), "BLOCKED_UNSUPPORTED_FUTURE_SCHEMA")
        self.assertEqual(route_existing_manifest({"schema_version": "2"}), "BLOCKED_INVALID_MANIFEST")

    def test_plan_is_deterministic_for_fixed_snapshots(self):
        first = self.plan(
            destination_files={"z.txt": b"z", "a.txt": b"a"},
            destination_modes={"z.txt": "100644", "a.txt": "100644"},
        )
        second = self.plan(
            destination_files={"a.txt": b"a", "z.txt": b"z"},
            destination_modes={"a.txt": "100644", "z.txt": "100644"},
        )
        self.assertEqual(first, second)



class AdoptionProfileTests(unittest.TestCase):
    def test_standard_profile_excludes_template_creation_and_owner_admin_paths(self):
        source = {
            "schema_version": 2,
            "desired_state": {
                "managed_paths": {
                    path: {"owner": "bootstrap-managed", "sha256": "a" * 64}
                    for path in ADOPTION_EXCLUDED_PATHS
                } | {
                    ".agents/skills/example/SKILL.md": {
                        "owner": "bootstrap-managed",
                        "sha256": "b" * 64,
                        "source_path": ".agents/skills/example/SKILL.md",
                    }
                }
            },
        }
        selected = select_adoption_manifest(source)
        for path in ADOPTION_EXCLUDED_PATHS:
            self.assertEqual(selected["desired_state"]["managed_paths"][path], {"owner": "repository-owned"})
        self.assertEqual(
            selected["desired_state"]["managed_paths"][".agents/skills/example/SKILL.md"]["owner"],
            "bootstrap-managed",
        )
        self.assertEqual(source["desired_state"]["managed_paths"][next(iter(ADOPTION_EXCLUDED_PATHS))]["owner"], "bootstrap-managed")


    def test_existing_file_or_symlink_ancestor_blocks_nested_adoption(self):
        conflicts = path_ancestor_conflicts(
            {".agents/skills/example/SKILL.md"},
            {
                ".agents": {"path": ".agents", "type": "blob", "mode": "120000"},
            },
        )
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["reason"], "DESTINATION_PARENT_NOT_DIRECTORY")
        self.assertEqual(conflicts[0]["ancestor"], ".agents")

    def test_agents_guidance_is_create_append_or_noop_and_never_overwrites(self):
        created = plan_agents_guidance(None)
        self.assertEqual(created["action"], "create")
        self.assertIn(b".agents/skills/README.md", created["content"])

        existing = b"# Local instructions\nKeep this text exactly.\n"
        appended = plan_agents_guidance(existing)
        self.assertEqual(appended["action"], "append")
        self.assertTrue(appended["content"].startswith(existing))
        self.assertIn(AGENTS_GUIDANCE.encode(), appended["content"])

        already_linked = b"# Local instructions\nSee .agents/skills/README.md\nSee .github/agent-capabilities.md\n"
        self.assertEqual(plan_agents_guidance(already_linked)["action"], "noop")
        self.assertEqual(plan_agents_guidance(already_linked)["content"], already_linked)

    def test_oversized_existing_agents_preserves_all_local_bytes_and_adds_only_gateway_pointer(self):
        existing = ("# VoxPipe local rules\n" + ("local instruction\n" * 500) + "See .agents/skills/README.md\n").encode()
        self.assertGreater(len(existing), 6500)
        result = plan_agents_guidance(existing)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "append")
        self.assertTrue(result["content"].startswith(existing))
        self.assertIn(b"GitHub operation routing: `.github/agent-capabilities.md`.", result["content"])
        self.assertEqual(result["existing_chars"], len(existing.decode("utf-8")))
        self.assertLessEqual(result["added_chars"], 512)
        self.assertTrue(result["limit_exceeded_by_existing_content"])

    def test_oversized_existing_agents_noop_does_not_conflict(self):
        existing = ("# Local rules\n" + ("local instruction\n" * 500)
                    + "See .agents/skills/README.md\nSee .github/agent-capabilities.md\n").encode()
        result = plan_agents_guidance(existing)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "noop")
        self.assertEqual(result["content"], existing)
        self.assertEqual(result["added_chars"], 0)

    def test_existing_agents_under_limit_still_cannot_cross_absolute_ceiling(self):
        existing = ("x" * 6400 + "\nSee .agents/skills/README.md\n").encode()
        result = plan_agents_guidance(existing)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "AGENTS_LENGTH_LIMIT_EXCEEDED")

    def test_oversized_existing_agents_rejects_excessive_addition(self):
        existing = ("# Local rules\n" + ("local instruction\n" * 500)
                    + "See .agents/skills/README.md\n").encode()
        with patch("adoption.MAX_AGENTS_ADDITION_CHARS", 1):
            result = plan_agents_guidance(existing)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "AGENTS_LENGTH_LIMIT_EXCEEDED")

    def test_agents_partial_marker_and_non_utf8_are_conflicts(self):
        partial = (AGENTS_GUIDANCE.splitlines()[0] + "\nlocal change\n").encode()
        self.assertEqual(plan_agents_guidance(partial)["reason"], "AGENTS_MARKER_CONFLICT")
        self.assertEqual(plan_agents_guidance(b"\xff")["reason"], "AGENTS_NOT_UTF8")

    def test_adopted_manifest_is_destination_specific_and_does_not_copy_owner_evidence(self):
        root = Path(__file__).resolve().parents[1]
        source_manifest = json.loads((root / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        schema = json.loads((root / "bootstrap-manifest.schema.json").read_text(encoding="utf-8"))
        matrix = json.loads((root / "component-compatibility.json").read_text(encoding="utf-8"))
        matrix_schema = json.loads((root / "component-compatibility.schema.json").read_text(encoding="utf-8"))
        selected = select_adoption_manifest(source_manifest)
        applied = [{
            "path": "AGENTS.md",
            "content": AGENTS_GUIDANCE.encode("utf-8"),
            "mode": "100644",
            "action": "create",
        }]
        result = build_adopted_manifest(
            source_manifest=source_manifest,
            selected_manifest=selected,
            schema=schema,
            matrix=matrix,
            matrix_schema=matrix_schema,
            repository="example/legacy-project",
            default_branch="trunk",
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            source_commit="a" * 40,
            destination_base_sha="b" * 40,
            applied_files=applied,
        )
        self.assertEqual(result["repository"], "example/legacy-project")
        self.assertEqual(result["default_branch"], "trunk")
        self.assertEqual(result["creation"]["method"], "adopted-existing-repository")
        self.assertEqual(result["gateway"], source_manifest["gateway"])
        self.assertEqual(result["identity"]["trusted_actor_ids"], [])
        self.assertEqual(result["verification"]["state"], "NOT_VERIFIED")
        self.assertEqual(result["verification"]["evidence"], {})
        self.assertEqual(result["migration_state"]["history"], [])
        self.assertEqual(result["desired_state"]["managed_paths"]["AGENTS.md"], {"owner": "repository-owned"})
        for path in ADOPTION_EXCLUDED_PATHS:
            self.assertEqual(result["desired_state"]["managed_paths"][path], {"owner": "repository-owned"})
        self.assertEqual(result["applied_state"]["operations"][0]["path"], "AGENTS.md")
        self.assertEqual(result["applied_state"]["operations"][0]["status"], "applied")



class ManifestMigrationPreviewTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.repository = "example/legacy-project"
        self.source_repository = "mojtaba-arvin/github-repository-bootstrap"
        self.source_sha = "a" * 40
        self.base_sha = "b" * 40
        self.source_paths = (
            "bootstrap-manifest.schema.json",
            "bootstrap-manifest-v1.schema.json",
            "component-compatibility.json",
            "component-compatibility.schema.json",
        )
        self.source_bytes = {
            path: (self.root / path).read_bytes()
            for path in self.source_paths
        }
        self.policy = json.loads((self.root / ".github/agent-policy.json").read_text(encoding="utf-8"))

    def run_preview(self, manifest, policy=None):
        source_tree = {path: {"path": path} for path in self.source_paths}
        destination_tree = {}
        destination_bytes = {}
        if manifest is not None:
            destination_tree["bootstrap-manifest.json"] = {
                "path": "bootstrap-manifest.json", "type": "blob", "mode": "100644"
            }
            destination_bytes["bootstrap-manifest.json"] = (
                json.dumps(manifest, sort_keys=True).encode("utf-8")
            )
        if policy is not None:
            destination_tree[".github/agent-policy.json"] = {
                "path": ".github/agent-policy.json", "type": "blob", "mode": "100644"
            }
            destination_bytes[".github/agent-policy.json"] = (
                json.dumps(policy, sort_keys=True).encode("utf-8")
            )

        with (
            patch("adoption_migrate.verify_source_checkout"),
            patch("adoption_migrate.resolve_commit"),
            patch("adoption_migrate.local_source_tree_map", return_value=("c" * 40, source_tree)),
            patch(
                "adoption_migrate.decode_local_source_blob",
                side_effect=lambda root, entry, cache: self.source_bytes[entry["path"]],
            ),
            patch(
                "adoption_migrate.repository_snapshot",
                return_value={
                    "id": "R_legacy",
                    "isArchived": False,
                    "isDisabled": False,
                    "defaultBranchRef": {"name": "trunk", "target": {"oid": self.base_sha}},
                },
            ),
            patch("adoption_migrate.tree_map", return_value=("d" * 40, destination_tree)),
            patch(
                "adoption_migrate.decode_blob",
                side_effect=lambda repo, entry, cache: destination_bytes[entry["path"]],
            ),
        ):
            return prepare_manifest_migration(
                self.repository, self.source_repository, self.source_sha, self.root
            )

    def test_v1_preview_proposes_only_manifest_migration_and_resets_evidence(self):
        legacy = json.loads(
            (self.root / "tests/fixtures/bootstrap-manifest-v1.json").read_text(encoding="utf-8")
        )
        legacy["repository"] = self.repository
        result = self.run_preview(legacy, self.policy)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["from_version"], 1)
        self.assertEqual(result["to_version"], 2)
        self.assertEqual(result["changed_paths"], ["bootstrap-manifest.json"])
        migrated = json.loads(result["manifest_bytes"])
        self.assertEqual(migrated["repository"], self.repository)
        self.assertEqual(migrated["default_branch"], "trunk")
        self.assertEqual(migrated["verification"]["state"], "NOT_VERIFIED")
        self.assertEqual(migrated["verification"]["evidence"], {})
        self.assertEqual(migrated["migration_state"]["history"][0]["id"], "manifest-v1-to-v2")

    def test_v1_policy_allowlist_mismatch_fails_closed(self):
        legacy = json.loads(
            (self.root / "tests/fixtures/bootstrap-manifest-v1.json").read_text(encoding="utf-8")
        )
        legacy["repository"] = self.repository
        policy = dict(self.policy)
        policy["trusted_actor_ids"] = ["123456"]
        result = self.run_preview(legacy, policy)
        self.assertEqual(result["status"], "BLOCKED_POLICY_MISMATCH")

    def test_missing_manifest_routes_to_adoption(self):
        result = self.run_preview(None)
        self.assertEqual(result["status"], "NOT_REQUIRED")

    def test_future_manifest_schema_is_not_downgraded(self):
        result = self.run_preview({"schema_version": 3, "repository": self.repository})
        self.assertEqual(result["status"], "BLOCKED_UNSUPPORTED_SCHEMA")

    def test_current_v2_manifest_routes_to_existing_sync(self):
        current = json.loads((self.root / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        current["repository"] = self.repository
        current["default_branch"] = "trunk"
        result = self.run_preview(current, self.policy)
        self.assertEqual(result["status"], "ALREADY_CURRENT")


if __name__ == "__main__":
    unittest.main()
