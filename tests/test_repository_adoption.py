from __future__ import annotations

import copy
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption import plan_adoption, route_existing_manifest, valid_relative_path  # noqa: E402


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
        self.assertEqual(result["operations"][0]["sha256"], digest(self.content))

    def test_byte_identical_existing_file_is_adopted_without_rewrite(self):
        result = self.plan(
            destination_files={self.path: self.content},
            destination_modes={self.path: "100644"},
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["adopt_identical"][0]["path"], self.path)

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

    def test_directory_collision_is_not_treated_as_a_missing_file(self):\n        result = self.plan(\n            destination_files={self.path: b""},\n            destination_modes={self.path: "040000"},\n        )\n        self.assertEqual(result["status"], "BLOCKED")\n        self.assertEqual(result["conflicts"][0]["reason"], "DESTINATION_NOT_REGULAR_FILE")\n\n    def test_source_digest_mismatch_blocks_plan(self):
        result = self.plan(source_files={self.path: b"unexpected source bytes"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["conflicts"][0]["reason"], "SOURCE_DIGEST_MISMATCH")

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


if __name__ == "__main__":
    unittest.main()
