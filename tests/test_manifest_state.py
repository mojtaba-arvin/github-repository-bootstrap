from __future__ import annotations

import copy
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))
from manifest_state import (  # noqa: E402
    apply_local,
    audit_document,
    migrate_document,
    observe_repository,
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
        expected_paths = copy.deepcopy(LEGACY["managed_paths"])
        for path, entry in expected_paths.items():
            if entry["owner"] == "bootstrap-managed":
                entry["source_path"] = path
        self.assertEqual(migrated["desired_state"]["managed_paths"], expected_paths)
        self.assertEqual(
            set(migrated["desired_state"]["components"]),
            {"github-repository-bootstrap", "github-agent-gateway"},
        )
        self.assertEqual(migrated["observed_state"]["status"], "NOT_OBSERVED")
        self.assertEqual(migrated["applied_state"]["status"], "NOT_RECORDED")
        self.assertEqual(migrated["verification"]["state"], "NOT_VERIFIED")
        self.assertIsNone(migrated["verification"]["last_verified_at"])
        self.assertEqual(migrated["verification"]["evidence"], {})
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
            "ref": "main",
            "head_sha": "a" * 40,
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
            "ref": "main",
            "head_sha": "a" * 40,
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

    def test_three_adoption_profiles_preserve_ownership_and_fail_closed(self):
        managed_path = ".github/agent-policy.json"
        managed_digest = MANIFEST["desired_state"]["managed_paths"][managed_path]["sha256"]

        profiles = [
            {
                "name": "clean-minimal",
                "manifest_paths": {
                    managed_path: {"owner": "bootstrap-managed", "sha256": managed_digest, "source_path": managed_path},
                },
                "observed_paths": {
                    managed_path: {"exists": True, "readable": True, "sha256": managed_digest},
                },
                "expected_status": "READY",
                "expected_operations": [],
            },
            {
                "name": "customized-strong-governance",
                "manifest_paths": {
                    managed_path: {"owner": "bootstrap-managed", "sha256": managed_digest, "source_path": managed_path},
                    "README.md": {"owner": "repository-owned"},
                    "scripts/owner-policy.sh": {"owner": "owner-managed"},
                },
                "observed_paths": {
                    managed_path: {"exists": True, "readable": True, "sha256": managed_digest},
                    "README.md": {"exists": True, "readable": True, "sha256": "1" * 64},
                    "scripts/owner-policy.sh": {"exists": True, "readable": True, "sha256": "2" * 64},
                    "custom-workflow.yml": {"exists": True, "readable": True, "sha256": "3" * 64},
                },
                "expected_status": "READY",
                "expected_operations": [],
            },
            {
                "name": "locally-drifted-managed-file",
                "manifest_paths": {
                    managed_path: {"owner": "bootstrap-managed", "sha256": managed_digest, "source_path": managed_path},
                },
                "observed_paths": {
                    managed_path: {"exists": True, "readable": True, "sha256": "0" * 64},
                },
                "expected_status": "BLOCKED",
                "expected_operations": [],
            },
        ]

        for profile in profiles:
            with self.subTest(profile=profile["name"]):
                manifest = copy.deepcopy(MANIFEST)
                manifest["desired_state"]["managed_paths"] = profile["manifest_paths"]
                observed = {
                    "repository": manifest["repository"],
                    "default_branch": manifest["default_branch"],
                    "ref": "main",
                    "head_sha": "d" * 40,
                    "observed_at": None,
                    "managed_paths": profile["observed_paths"],
                }
                audit = audit_document(manifest, observed)
                plan = plan_document(manifest, observed)
                self.assertEqual(plan["status"], profile["expected_status"])
                self.assertEqual(plan["operations"], profile["expected_operations"])
                if profile["name"] == "customized-strong-governance":
                    statuses = {item["path"]: item["status"] for item in audit["diff"]}
                    self.assertEqual(statuses["README.md"], "UNMANAGED")
                    self.assertEqual(statuses["scripts/owner-policy.sh"], "UNMANAGED")
                    self.assertEqual(statuses["custom-workflow.yml"], "UNTRACKED")
                if profile["name"] == "locally-drifted-managed-file":
                    self.assertEqual(
                        plan["conflicts"],
                        [{"path": managed_path, "reason": "MANAGED_PATH_DRIFT"}],
                    )

    def test_audit_rejects_malformed_snapshot(self):
        observed = {"repository": MANIFEST["repository"], "default_branch": "main", "ref": "main", "head_sha": "a" * 40, "observed_at": None, "managed_paths": {"bad": "not-an-object"}}
        with self.assertRaisesRegex(ValueError, "observed snapshot is invalid"):
            audit_document(MANIFEST, observed)

    def test_audit_rejects_snapshot_for_another_repository(self):
        observed = {"repository": "someone/else", "default_branch": "main", "ref": "main", "head_sha": "a" * 40, "observed_at": None, "managed_paths": {}}
        with self.assertRaisesRegex(ValueError, "does not match"):
            audit_document(MANIFEST, observed)


    def test_observe_pins_every_read_to_one_resolved_commit(self):
        repository = MANIFEST["repository"]
        head_sha = "b" * 40
        desired_paths = [
            path for path, entry in MANIFEST["desired_state"]["managed_paths"].items()
            if entry["owner"] == "bootstrap-managed"
        ]
        first_path, missing_path = desired_paths[:2]
        payload = b"fixture file contents"
        encoded = base64.b64encode(payload).decode("ascii")

        def fake_run(args, **_kwargs):
            if args[:3] == ["gh", "auth", "status"]:
                return subprocess.CompletedProcess(args, 0, "", "")
            endpoint = args[2]
            if endpoint == f"repos/{repository}":
                return subprocess.CompletedProcess(
                    args, 0, json.dumps({"full_name": repository, "default_branch": "main"}), ""
                )
            if endpoint == f"repos/{repository}/commits/main":
                return subprocess.CompletedProcess(args, 0, json.dumps({"sha": head_sha}), "")
            if f"/contents/{first_path}?" in endpoint:
                return subprocess.CompletedProcess(
                    args, 0,
                    json.dumps({"type": "file", "encoding": "base64", "content": encoded}),
                    "",
                )
            if f"/contents/{missing_path}?" in endpoint:
                return subprocess.CompletedProcess(args, 1, "", "HTTP 404: Not Found")
            return subprocess.CompletedProcess(args, 1, "", "HTTP 404: Not Found")

        with patch("manifest_state.subprocess.run", side_effect=fake_run) as mocked:
            snapshot = observe_repository(MANIFEST, repository)

        self.assertEqual(snapshot["head_sha"], head_sha)
        self.assertEqual(snapshot["ref"], "main")
        self.assertEqual(snapshot["managed_paths"][first_path]["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(snapshot["managed_paths"][missing_path]["exists"], False)
        content_calls = [call.args[0][2] for call in mocked.call_args_list if len(call.args[0]) > 2 and "/contents/" in call.args[0][2]]
        self.assertEqual(len(content_calls), len(desired_paths))
        self.assertTrue(all(f"ref={head_sha}" in endpoint for endpoint in content_calls))

    def test_observe_fails_closed_on_permission_or_rate_limit_errors(self):
        repository = MANIFEST["repository"]

        def fake_run(args, **_kwargs):
            if args[:3] == ["gh", "auth", "status"]:
                return subprocess.CompletedProcess(args, 0, "", "")
            endpoint = args[2]
            if endpoint == f"repos/{repository}":
                return subprocess.CompletedProcess(
                    args, 0, json.dumps({"full_name": repository, "default_branch": "main"}), ""
                )
            if endpoint == f"repos/{repository}/commits/main":
                return subprocess.CompletedProcess(args, 0, json.dumps({"sha": "c" * 40}), "")
            return subprocess.CompletedProcess(args, 1, "", "HTTP 403: Forbidden")

        with patch("manifest_state.subprocess.run", side_effect=fake_run):
            with self.assertRaisesRegex(ValueError, "denied access or rate limit"):
                observe_repository(MANIFEST, repository)

    def test_observe_rejects_a_different_repository_identity(self):
        repository = MANIFEST["repository"]

        def fake_run(args, **_kwargs):
            if args[:3] == ["gh", "auth", "status"]:
                return subprocess.CompletedProcess(args, 0, "", "")
            return subprocess.CompletedProcess(
                args, 0, json.dumps({"full_name": "other/repository", "default_branch": "main"}), ""
            )

        with patch("manifest_state.subprocess.run", side_effect=fake_run):
            with self.assertRaisesRegex(ValueError, "different repository identity"):
                observe_repository(MANIFEST, repository)


    def test_local_apply_is_dry_run_then_idempotent_and_readback_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            dry_run = apply_local(MANIFEST, ROOT, target)
            self.assertEqual(dry_run["status"], "READY")
            self.assertTrue(dry_run["operations"])
            self.assertFalse(any(target.rglob("*")))

            applied = apply_local(MANIFEST, ROOT, target, write=True)
            self.assertEqual(applied["status"], "APPLIED")
            created = [op for op in applied["operations"] if op["action"] == "create"]
            self.assertTrue(created)
            for path, entry in MANIFEST["desired_state"]["managed_paths"].items():
                if entry["owner"] != "bootstrap-managed":
                    continue
                actual = target / path
                self.assertTrue(actual.is_file())
                self.assertEqual(hashlib.sha256(actual.read_bytes()).hexdigest(), entry["sha256"])

            repeated = apply_local(MANIFEST, ROOT, target, write=True)
            self.assertEqual(repeated["status"], "NOOP")
            self.assertTrue(all(op["status"] == "already_present" for op in repeated["operations"]))

    def test_local_apply_blocks_every_write_when_any_managed_path_has_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            drifted = target / ".github/agent-policy.json"
            drifted.parent.mkdir(parents=True)
            drifted.write_text("owner edit", encoding="utf-8")
            report = apply_local(MANIFEST, ROOT, target, write=True)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn(
                {"path": ".github/agent-policy.json", "reason": "TARGET_DRIFT"},
                report["conflicts"],
            )
            self.assertFalse((target / ".github/agent-tasks/inspect.sh").exists())
            self.assertEqual(drifted.read_text(encoding="utf-8"), "owner edit")

    def test_local_apply_rejects_source_traversal_and_digest_mismatch(self):
        first_path = next(
            path for path, entry in MANIFEST["desired_state"]["managed_paths"].items()
            if entry["owner"] == "bootstrap-managed"
        )
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            unsafe = copy.deepcopy(MANIFEST)
            unsafe["desired_state"]["managed_paths"][first_path]["source_path"] = "../outside"
            report = apply_local(unsafe, ROOT, target, write=True)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertFalse(any(target.rglob("*")))

            mismatch = copy.deepcopy(MANIFEST)
            mismatch["desired_state"]["managed_paths"][first_path]["sha256"] = "0" * 64
            report = apply_local(mismatch, ROOT, target, write=True)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn(
                {"path": first_path, "reason": "SOURCE_DIGEST_MISMATCH"},
                report["conflicts"],
            )
            self.assertFalse(any(target.rglob("*")))

    def test_atomic_writer_replaces_only_the_requested_manifest_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text('{"schema_version": 1}\n', encoding="utf-8")
            write_json_atomic(path, MANIFEST)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), MANIFEST)
            self.assertEqual(list(Path(directory).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
