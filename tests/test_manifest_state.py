from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))
from manifest_state import (  # noqa: E402
    audit_document,
    migrate_document,
    plan_document,
    validate_v2,
    write_json_atomic,
)

MANIFEST = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
MATRIX = json.loads((ROOT / "component-compatibility.json").read_text(encoding="utf-8"))
LEGACY = json.loads((ROOT / "tests/fixtures/bootstrap-manifest-v1.json").read_text(encoding="utf-8"))


class ManifestStateTests(unittest.TestCase):
    def test_current_manifest_matches_v2_schema(self):
        validate_v2(MANIFEST)
        self.assertEqual(MANIFEST["schema_version"], 2)

    def test_v1_migration_separates_desired_observed_and_applied_state(self):
        migrated = migrate_document(LEGACY, MATRIX)
        self.assertEqual(migrated["schema_version"], 2)
        self.assertEqual(migrated["desired_state"]["profile"], LEGACY["profile"])
        self.assertEqual(
            migrated["desired_state"]["managed_paths"],
            LEGACY["managed_paths"],
        )
        self.assertEqual(
            set(migrated["desired_state"]["components"]),
            {"github-repository-bootstrap", "github-agent-gateway"},
        )
        self.assertEqual(migrated["observed_state"]["status"], "NOT_OBSERVED")
        self.assertEqual(migrated["applied_state"]["status"], "NOT_RECORDED")
        self.assertEqual(
            migrated["migration_state"]["history"],
            [{
                "id": "manifest-v1-to-v2",
                "from_version": 1,
                "to_version": 2,
                "status": "completed",
            }],
        )

    def test_migration_is_idempotent_and_does_not_duplicate_history(self):
        once = migrate_document(LEGACY, MATRIX)
        twice = migrate_document(once, MATRIX)
        self.assertEqual(twice, once)
        self.assertEqual(len(twice["migration_state"]["history"]), 1)

    def test_unknown_future_schema_fails_closed(self):
        future = copy.deepcopy(LEGACY)
        future["schema_version"] = 99
        with self.assertRaisesRegex(ValueError, "refusing to downgrade"):
            migrate_document(future, MATRIX)

    def test_invalid_legacy_manifest_fails_before_migration(self):
        invalid = copy.deepcopy(LEGACY)
        del invalid["repository"]
        with self.assertRaisesRegex(ValueError, "legacy manifest is invalid"):
            migrate_document(invalid, MATRIX)

    def test_missing_component_pin_fails_closed(self):
        invalid_matrix = copy.deepcopy(MATRIX)
        del invalid_matrix["components"]["github-agent-gateway"]
        with self.assertRaisesRegex(ValueError, "missing a required public component"):
            migrate_document(LEGACY, invalid_matrix)

    def test_audit_is_deterministic_and_reports_drift_missing_and_unmanaged(self):
        desired = MANIFEST["desired_state"]["managed_paths"]
        observed = {
            "repository": MANIFEST["repository"],
            "default_branch": MANIFEST["default_branch"],
            "observed_at": None,
            "managed_paths": {
                ".github/agent-policy.json": {
                    "exists": True,
                    "readable": True,
                    "sha256": desired[".github/agent-policy.json"]["sha256"],
                },
                ".github/workflows/agent-task.yml": {
                    "exists": True,
                    "readable": True,
                    "sha256": "0" * 64,
                },
                "untracked.txt": {"exists": True, "readable": True, "sha256": "1" * 64},
            },
        }
        first = audit_document(MANIFEST, observed)
        second = audit_document(MANIFEST, observed)
        self.assertEqual(first, second)
        statuses = {item["path"]: item["status"] for item in first["diff"]}
        self.assertEqual(statuses[".github/agent-policy.json"], "MATCH")
        self.assertEqual(statuses[".github/workflows/agent-task.yml"], "DRIFT")
        self.assertEqual(statuses[".github/agent-tasks/inspect.sh"], "MISSING")
        self.assertEqual(statuses["AGENTS.md"], "UNMANAGED")
        self.assertEqual(statuses["untracked.txt"], "UNTRACKED")

    def test_plan_proposes_only_missing_bootstrap_owned_paths_and_blocks_drift(self):
        desired = MANIFEST["desired_state"]["managed_paths"]
        observed = {
            "repository": MANIFEST["repository"],
            "default_branch": MANIFEST["default_branch"],
            "observed_at": None,
            "managed_paths": {
                ".github/agent-policy.json": {
                    "exists": True,
                    "readable": True,
                    "sha256": desired[".github/agent-policy.json"]["sha256"],
                },
                ".github/workflows/agent-task.yml": {
                    "exists": True,
                    "readable": True,
                    "sha256": "0" * 64,
                },
            },
        }
        plan = plan_document(MANIFEST, observed)
        self.assertEqual(plan["status"], "BLOCKED")
        self.assertTrue(plan["operations"])
        self.assertTrue(all(op["action"] == "create" for op in plan["operations"]))
        self.assertTrue(all(op["path"] not in ("AGENTS.md", "README.md") for op in plan["operations"]))
        self.assertEqual(
            plan["conflicts"],
            [{"path": ".github/workflows/agent-task.yml", "reason": "MANAGED_PATH_DRIFT"}],
        )
        self.assertEqual(plan["plan_id"], plan_document(MANIFEST, observed)["plan_id"])

    def test_audit_rejects_malformed_snapshot(self):
        observed = {"repository": MANIFEST["repository"], "default_branch": "main", "observed_at": None, "managed_paths": {"bad": "not-an-object"}}
        with self.assertRaisesRegex(ValueError, "observed snapshot is invalid"):
            audit_document(MANIFEST, observed)

    def test_audit_rejects_snapshot_for_another_repository(self):
        observed = {"repository": "someone/else", "default_branch": "main", "observed_at": None, "managed_paths": {}}
        with self.assertRaisesRegex(ValueError, "does not match"):
            audit_document(MANIFEST, observed)

    def test_atomic_writer_replaces_only_the_requested_manifest_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text('{"schema_version": 1}\n', encoding="utf-8")
            write_json_atomic(path, MANIFEST)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), MANIFEST)
            self.assertEqual(list(Path(directory).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
