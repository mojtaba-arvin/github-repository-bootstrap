from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/check_trusted_actor_policy.py"
spec = importlib.util.spec_from_file_location("check_trusted_actor_policy", MODULE)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def documents(base_ids=None, head_ids=None):
    base_ids = [] if base_ids is None else base_ids
    head_ids = base_ids if head_ids is None else head_ids
    return (
        {"trusted_actor_ids": base_ids},
        {"trusted_actor_ids": head_ids},
        {"identity": {"trusted_actor_ids": base_ids}},
        {"identity": {"trusted_actor_ids": head_ids}},
    )


class TrustedActorPolicyChangeTests(unittest.TestCase):
    paths = {".github/agent-policy.json", "bootstrap-manifest.json"}

    def test_unrelated_policy_and_manifest_changes_do_not_require_admin(self):
        docs = documents()
        self.assertFalse(checker.validate_actor_transition(*docs, {"README.md"}, None))

    def test_admin_can_add_or_remove_ids_when_both_files_match(self):
        docs = documents([], [101, 202])
        self.assertTrue(checker.validate_actor_transition(*docs, self.paths, "admin"))
        removal = documents([101, 202], [101])
        self.assertTrue(checker.validate_actor_transition(*removal, self.paths, "admin"))

    def test_rejects_non_admin_or_failed_permission_lookup(self):
        docs = documents([], [101])
        for permission in (None, "read", "write", "maintain"):
            with self.subTest(permission=permission):
                with self.assertRaisesRegex(ValueError, "repository admin"):
                    checker.validate_actor_transition(*docs, self.paths, permission)

    def test_requires_both_policy_and_manifest_to_change_together(self):
        docs = documents([], [101])
        with self.assertRaisesRegex(ValueError, "together"):
            checker.validate_actor_transition(*docs, {".github/agent-policy.json"}, "admin")

    def test_rejects_inconsistent_or_invalid_actor_id_lists(self):
        base_policy, head_policy, base_manifest, head_manifest = documents([], [101])
        head_manifest["identity"]["trusted_actor_ids"] = [202]
        with self.assertRaisesRegex(ValueError, "must match"):
            checker.validate_actor_transition(
                base_policy, head_policy, base_manifest, head_manifest, self.paths, "admin"
            )
        docs = documents([], [True])
        with self.assertRaisesRegex(ValueError, "positive numeric"):
            checker.validate_actor_transition(*docs, self.paths, "admin")
        docs = documents([], [101, 101])
        with self.assertRaisesRegex(ValueError, "unique"):
            checker.validate_actor_transition(*docs, self.paths, "admin")


if __name__ == "__main__":
    unittest.main()
