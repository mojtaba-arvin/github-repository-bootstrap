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


def valid_bot_attestation():
    return {
        "author_login": "github-actions[bot]",
        "body": "Initialization PR\n<!-- bootstrap-initialization-run-id:12345 actor-id:6056661 -->",
        "run": {
            "id": 12345,
            "event": "workflow_dispatch",
            "path": ".github/workflows/initialize-template.yml@refs/heads/main",
            "actor": {"id": 6056661, "login": "maintainer"},
            "repository": {"full_name": "example/project"},
            "head_branch": "main",
            "head_sha": "abc123",
            "status": "completed",
            "conclusion": "success",
        },
        "repository": "example/project",
        "owner": {"id": 6056661, "login": "maintainer", "type": "User"},
        "base_ref": "main",
        "base_sha": "abc123",
    }


class TrustedActorPolicyChangeTests(unittest.TestCase):
    paths = {".github/agent-policy.json", "bootstrap-manifest.json"}

    def test_unrelated_changes_do_not_require_owner(self):
        docs = documents()
        self.assertFalse(checker.validate_actor_transition(*docs, {"README.md"}, None))

    def test_owner_can_add_or_remove_ids_when_both_files_match(self):
        docs = documents([], [101, 202])
        self.assertTrue(checker.validate_actor_transition(*docs, self.paths, "OWNER"))
        removal = documents([101, 202], [101])
        self.assertTrue(checker.validate_actor_transition(*removal, self.paths, "OWNER"))

    def test_rejects_non_owner_associations(self):
        docs = documents([], [101])
        for association in (None, "MEMBER", "COLLABORATOR", "CONTRIBUTOR"):
            with self.subTest(association=association):
                with self.assertRaisesRegex(ValueError, "repository OWNER"):
                    checker.validate_actor_transition(*docs, self.paths, association)

    def test_allows_only_a_separately_verified_initialization_bot_transition(self):
        docs = documents([], [6056661])
        self.assertTrue(checker.validate_actor_transition(*docs, self.paths, "BOT", bot_authorized=True))
        with self.assertRaisesRegex(ValueError, "OWNER or owner-dispatched"):
            checker.validate_actor_transition(*docs, self.paths, "BOT", bot_authorized=False)

    def test_requires_both_policy_and_manifest_to_change_together(self):
        docs = documents([], [101])
        with self.assertRaisesRegex(ValueError, "together"):
            checker.validate_actor_transition(*docs, {".github/agent-policy.json"}, "OWNER")

    def test_rejects_inconsistent_or_invalid_actor_id_lists(self):
        base_policy, head_policy, base_manifest, head_manifest = documents([], [101])
        head_manifest["identity"]["trusted_actor_ids"] = [202]
        with self.assertRaisesRegex(ValueError, "must match"):
            checker.validate_actor_transition(
                base_policy, head_policy, base_manifest, head_manifest, self.paths, "OWNER"
            )
        docs = documents([], [True])
        with self.assertRaisesRegex(ValueError, "positive numeric"):
            checker.validate_actor_transition(*docs, self.paths, "OWNER")
        docs = documents([], [101, 101])
        with self.assertRaisesRegex(ValueError, "unique"):
            checker.validate_actor_transition(*docs, self.paths, "OWNER")

    def test_accepts_bot_pr_only_with_matching_successful_owner_dispatch_attestation(self):
        args = valid_bot_attestation()
        self.assertTrue(checker.validate_bot_initialization(**args))

    def test_rejects_bot_attestations_with_wrong_actor_event_path_or_sha(self):
        mutations = [
            ("author_login", "someone-else"),
            ("body", "missing marker"),
            ("repository", "other/project"),
            ("base_ref", "release"),
            ("base_sha", "different"),
        ]
        for key, value in mutations:
            args = valid_bot_attestation()
            args[key] = value
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    checker.validate_bot_initialization(**args)

        for key, value in [
            ("event", "push"),
            ("path", ".github/workflows/other.yml"),
            ("status", "in_progress"),
            ("conclusion", "failure"),
            ("head_branch", "feature"),
            ("head_sha", "different"),
        ]:
            args = valid_bot_attestation()
            args["run"][key] = value
            with self.subTest(run_field=key):
                with self.assertRaises(ValueError):
                    checker.validate_bot_initialization(**args)

    def test_rejects_non_personal_owner_and_mismatched_run_actor(self):
        args = valid_bot_attestation()
        args["owner"]["type"] = "Organization"
        with self.assertRaisesRegex(ValueError, "Personal repository owner"):
            checker.validate_bot_initialization(**args)
        args = valid_bot_attestation()
        args["run"]["actor"]["id"] = 777
        with self.assertRaisesRegex(ValueError, "not initiated"):
            checker.validate_bot_initialization(**args)


if __name__ == "__main__":
    unittest.main()
