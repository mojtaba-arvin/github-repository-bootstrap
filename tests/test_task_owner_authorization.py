from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/github-repository-bootstrap/task_owner_authorization.py"
spec = importlib.util.spec_from_file_location("task_owner_authorization", MODULE)
authorization = importlib.util.module_from_spec(spec)
spec.loader.exec_module(authorization)


class TaskOwnerAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"schema_version": 1, "trusted_actor_ids": [], "enabled_task_types": ["inspect", "test", "build"]}

    def test_personal_repository_owner_is_added_only_to_runtime_copy(self):
        result = authorization.runtime_policy(self.policy, actor_id=6056661, owner_id="6056661", owner_type="User")
        self.assertEqual(result["trusted_actor_ids"], [6056661])
        self.assertEqual(self.policy["trusted_actor_ids"], [])

    def test_personal_repository_non_owner_is_not_added(self):
        result = authorization.runtime_policy(self.policy, actor_id=202, owner_id="101", owner_type="User")
        self.assertEqual(result["trusted_actor_ids"], [])

    def test_organization_owner_and_admin_are_not_automatically_added(self):
        for actor_id in (101, 202):
            with self.subTest(actor_id=actor_id):
                result = authorization.runtime_policy(self.policy, actor_id=actor_id, owner_id="101", owner_type="Organization")
                self.assertEqual(result["trusted_actor_ids"], [])

    def test_bot_actor_is_not_mistaken_for_gateway_requester(self):
        actor_id = authorization.authenticated_actor_id("workflow_dispatch", "999", "6056661")
        self.assertEqual(actor_id, 6056661)

    def test_direct_issue_and_comment_use_authenticated_github_actor(self):
        for event_name in ("issues", "issue_comment"):
            with self.subTest(event_name=event_name):
                self.assertEqual(authorization.authenticated_actor_id(event_name, "6056661", "999"), 6056661)

    def test_gateway_dispatch_does_not_fall_back_to_app_actor(self):
        with self.assertRaisesRegex(ValueError, "missing or invalid"):
            authorization.authenticated_actor_id("workflow_dispatch", "999", "")

    def test_missing_or_malformed_owner_metadata_fails_closed(self):
        for owner_id, owner_type in (("", "User"), ("not-a-number", "User"), ("101", "Organization"), ("101", "")):
            with self.subTest(owner_id=owner_id, owner_type=owner_type):
                result = authorization.runtime_policy(self.policy, actor_id=101, owner_id=owner_id, owner_type=owner_type)
                self.assertEqual(result["trusted_actor_ids"], [])

    def test_explicitly_trusted_actors_continue_to_be_preserved(self):
        policy = {**self.policy, "trusted_actor_ids": [303]}
        result = authorization.runtime_policy(policy, actor_id=404, owner_id="", owner_type="")
        self.assertEqual(result["trusted_actor_ids"], [303])

    def test_duplicate_or_invalid_persisted_ids_are_rejected(self):
        for ids in ([101, 101], [True], ["101"], ["not-a-number"], [0]):
            with self.subTest(ids=ids):
                with self.assertRaises(ValueError):
                    authorization.runtime_policy({**self.policy, "trusted_actor_ids": ids}, actor_id=101, owner_id="101", owner_type="User")


if __name__ == "__main__":
    unittest.main()
