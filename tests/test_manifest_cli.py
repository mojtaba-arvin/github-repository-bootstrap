from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/github-repository-bootstrap/manifest_state.py"
LEGACY_FIXTURE = ROOT / "tests/fixtures/bootstrap-manifest-v1.json"
OBSERVED_FIXTURE = ROOT / "tests/fixtures/observed-state.json"
MANIFEST = ROOT / "bootstrap-manifest.json"
MATRIX = ROOT / "component-compatibility.json"


class ManifestCliIntegrationTests(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI), *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_validate_command_accepts_current_v2_manifest(self):
        result = self.run_cli("validate", "--manifest", str(MANIFEST))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MANIFEST_VALID: schema_version 2", result.stdout)

    def test_migration_preview_is_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            original = LEGACY_FIXTURE.read_bytes()
            path.write_bytes(original)
            result = self.run_cli(
                "migrate",
                "--manifest", str(path),
                "--matrix", str(MATRIX),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["schema_version"], 2)
            self.assertEqual(path.read_bytes(), original)

    def test_explicit_migration_write_is_atomic_and_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            path.write_bytes(LEGACY_FIXTURE.read_bytes())
            args = ("migrate", "--manifest", str(path), "--matrix", str(MATRIX), "--write")
            first = self.run_cli(*args)
            self.assertEqual(first.returncode, 0, first.stderr)
            migrated = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(migrated["schema_version"], 2)
            second = self.run_cli(*args)
            self.assertEqual(second.returncode, 0, second.stderr)
            migrated_again = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(migrated_again, migrated)
            self.assertEqual(len(migrated_again["migration_state"]["history"]), 1)

    def test_audit_and_plan_cli_are_deterministic_and_read_only(self):
        before = OBSERVED_FIXTURE.read_bytes()
        audit_args = (
            "audit",
            "--manifest", str(MANIFEST),
            "--observed", str(OBSERVED_FIXTURE),
        )
        first = self.run_cli(*audit_args)
        second = self.run_cli(*audit_args)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(json.loads(first.stdout), json.loads(second.stdout))
        statuses = {item["path"]: item["status"] for item in json.loads(first.stdout)["diff"]}
        self.assertEqual(statuses[".github/agent-policy.json"], "MATCH")
        self.assertEqual(statuses[".github/workflows/agent-task.yml"], "DRIFT")
        self.assertEqual(statuses[".github/agent-tasks/inspect.sh"], "MISSING")
        self.assertEqual(statuses["untracked.txt"], "UNTRACKED")

        plan_args = (
            "plan",
            "--manifest", str(MANIFEST),
            "--observed", str(OBSERVED_FIXTURE),
        )
        plan = self.run_cli(*plan_args)
        self.assertEqual(plan.returncode, 0, plan.stderr)
        plan_data = json.loads(plan.stdout)
        self.assertEqual(plan_data["status"], "BLOCKED")
        self.assertTrue(plan_data["operations"])
        self.assertTrue(plan_data["conflicts"])
        self.assertEqual(OBSERVED_FIXTURE.read_bytes(), before)


    def test_apply_cli_dry_run_write_and_idempotent_rerun(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            base = ("apply", "--manifest", str(MANIFEST), "--source-root", str(ROOT),
                    "--target-root", str(target))
            dry_run = self.run_cli(*base)
            self.assertEqual(dry_run.returncode, 0, dry_run.stderr)
            self.assertEqual(json.loads(dry_run.stdout)["status"], "READY")
            self.assertFalse(any(target.rglob("*")))

            applied = self.run_cli(*base, "--write")
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(json.loads(applied.stdout)["status"], "APPLIED")
            repeated = self.run_cli(*base, "--write")
            self.assertEqual(repeated.returncode, 0, repeated.stderr)
            self.assertEqual(json.loads(repeated.stdout)["status"], "NOOP")

    def test_future_schema_and_invalid_observation_fail_closed_without_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            future_path = Path(directory) / "future.json"
            future = json.loads(LEGACY_FIXTURE.read_text(encoding="utf-8"))
            future["schema_version"] = 99
            future_path.write_text(json.dumps(future), encoding="utf-8")
            original = future_path.read_bytes()
            result = self.run_cli(
                "migrate",
                "--manifest", str(future_path),
                "--matrix", str(MATRIX),
                "--write",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("refusing to downgrade", result.stderr)
            self.assertEqual(future_path.read_bytes(), original)

            malformed = Path(directory) / "observed.json"
            malformed.write_text(json.dumps({
                "repository": json.loads(MANIFEST.read_text(encoding="utf-8"))["repository"],
                "default_branch": "main",
                "ref": "main",
                "head_sha": "a" * 40,
                "observed_at": None,
                "managed_paths": {"bad": "not-an-object"},
            }), encoding="utf-8")
            audit = self.run_cli(
                "audit",
                "--manifest", str(MANIFEST),
                "--observed", str(malformed),
            )
            self.assertEqual(audit.returncode, 2)
            self.assertIn("observed snapshot is invalid", audit.stderr)


if __name__ == "__main__":
    unittest.main()
