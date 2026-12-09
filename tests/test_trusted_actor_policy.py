from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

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
        "body": (
            "Initialization PR\n"
            "<!-- bootstrap-initialization-run-id:12345 permission-issue:588 "
            "dispatch-issue:600 request-id:gateway-20261209-init-01 "
            "actor-login:mojtaba-arvin actor-id:6056661 -->"
        ),
        "run": {
            "id": 12345,
            "event": "workflow_dispatch",
            "path": ".github/workflows/initialize-template.yml@refs/heads/main",
            "actor": {"id": 987654, "login": "example-gateway[bot]"},
            "repository": {"full_name": "example/project"},
            "head_branch": "main",
            "head_sha": "a" * 40,
            "status": "completed",
            "conclusion": "success",
        },
        "repository": "example/project",
        "owner": {"id": 900, "login": "example-org", "type": "Organization"},
        "base_ref": "main",
        "base_sha": "a" * 40,
        "gateway_repository": "example/gateway",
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

    def test_allows_only_a_separately_verified_gateway_initialization_bot_transition(self):
        docs = documents([], [6056661])
        self.assertTrue(checker.validate_actor_transition(*docs, self.paths, "BOT", bot_authorized=True))
        with self.assertRaisesRegex(ValueError, "OWNER or Gateway-attested"):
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

    def test_accepts_gateway_attested_initialization_for_organization_admin(self):
        args = valid_bot_attestation()
        with patch.object(checker, "verify_from_github", return_value=6056661) as verify:
            self.assertTrue(checker.validate_bot_initialization(**args))
        verify.assert_called_once()
        kwargs = verify.call_args.kwargs
        self.assertEqual(kwargs["permission_issue_number"], 588)
        self.assertEqual(kwargs["dispatch_issue_number"], 600)
        self.assertEqual(kwargs["actor_login"], "mojtaba-arvin")
        self.assertEqual(kwargs["actor_id"], 6056661)
        self.assertEqual(kwargs["workflow_actor"], "example-gateway[bot]")
        self.assertEqual(kwargs["workflow_actor_id"], 987654)
        self.assertEqual(kwargs["workflow_run_id"], 12345)
        self.assertEqual(kwargs["workflow_sha"], "a" * 40)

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
            with self.subTest(key=key), patch.object(checker, "verify_from_github", return_value=6056661):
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
            with self.subTest(run_field=key), patch.object(checker, "verify_from_github", return_value=6056661):
                with self.assertRaises(ValueError):
                    checker.validate_bot_initialization(**args)

    def test_rejects_gateway_permission_or_dispatch_verification_failure(self):
        args = valid_bot_attestation()
        with patch.object(checker, "verify_from_github", side_effect=ValueError("not a Gateway App")):
            with self.assertRaisesRegex(ValueError, "not a Gateway App"):
                checker.validate_bot_initialization(**args)


if __name__ == "__main__":
    unittest.main()
