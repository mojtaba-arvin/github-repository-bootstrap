from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

import configure_auto_merge  # noqa: E402


class AutoMergeConfigurationTests(unittest.TestCase):
    def test_audit_reports_already_configured(self):
        state = {"full_name": "example/project", "permissions": {"admin": True}, "allow_auto_merge": True}
        with patch.object(configure_auto_merge.subprocess, "run") as run, patch.object(
            configure_auto_merge, "gh", return_value=state
        ):
            self.assertEqual(configure_auto_merge.configure("example/project"), "ALREADY_CONFIGURED")
        run.assert_called_once()

    def test_audit_does_not_mutate_when_setting_is_disabled(self):
        state = {"full_name": "example/project", "permissions": {"admin": True}, "allow_auto_merge": False}
        with patch.object(configure_auto_merge.subprocess, "run"), patch.object(
            configure_auto_merge, "gh", return_value=state
        ) as gh:
            self.assertEqual(configure_auto_merge.configure("example/project"), "NEEDS_UPDATE")
        self.assertEqual(gh.call_count, 1)

    def test_apply_enables_only_auto_merge_and_verifies_readback(self):
        before = {"full_name": "example/project", "permissions": {"admin": True}, "allow_auto_merge": False}
        after = {"full_name": "example/project", "permissions": {"admin": True}, "allow_auto_merge": True}
        with patch.object(configure_auto_merge.subprocess, "run"), patch.object(
            configure_auto_merge, "gh", side_effect=[before, {}, after]
        ) as gh:
            self.assertEqual(configure_auto_merge.configure("example/project", apply=True), "APPLIED_VERIFIED")
        self.assertEqual(gh.call_args_list[1].args[0], [
            "--method", "PATCH", "repos/example/project", "--input", "-"
        ])
        self.assertEqual(gh.call_args_list[1].args[1], {"allow_auto_merge": True})

    def test_refuses_non_admin(self):
        state = {"full_name": "example/project", "permissions": {"admin": False}, "allow_auto_merge": False}
        with patch.object(configure_auto_merge.subprocess, "run"), patch.object(
            configure_auto_merge, "gh", return_value=state
        ):
            with self.assertRaisesRegex(RuntimeError, "admin permission"):
                configure_auto_merge.configure("example/project", apply=True)

    def test_rejects_invalid_repository(self):
        with self.assertRaisesRegex(ValueError, "OWNER/REPOSITORY"):
            configure_auto_merge.configure("not-a-repository")


if __name__ == "__main__":
    unittest.main()
