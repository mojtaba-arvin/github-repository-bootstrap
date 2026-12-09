from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/github-repository-bootstrap/bootstrap_identity.py"
spec = importlib.util.spec_from_file_location("bootstrap_identity", MODULE)
identity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(identity)


def valid_event():
    return {
        "sender": {"id": 6056661, "login": "maintainer", "type": "User"},
        "repository": {
            "full_name": "example/project",
            "fork": False,
            "default_branch": "main",
            "owner": {"id": 6056661, "login": "maintainer", "type": "User"},
        },
    }


class BootstrapIdentityTests(unittest.TestCase):
    def validate(self, event=None, **overrides):
        args = {
            "repository": "example/project",
            "actor_login": "maintainer",
            "actor_id": "6056661",
            "ref": "refs/heads/main",
            "default_branch": "main",
            "permission": "admin",
        }
        args.update(overrides)
        return identity.validate_initiator(valid_event() if event is None else event, **args)

    def test_accepts_verified_personal_repository_owner_on_default_branch(self):
        self.assertEqual(self.validate(), 6056661)

    def test_rejects_bot_sender_even_when_workflow_actor_id_matches(self):
        event = valid_event()
        event["sender"]["type"] = "Bot"
        with self.assertRaisesRegex(ValueError, "human"):
            self.validate(event)

    def test_rejects_missing_or_mismatched_actor_identity(self):
        for actor_id in ("", "0", "not-numeric", "6056662"):
            with self.subTest(actor_id=actor_id):
                with self.assertRaises(ValueError):
                    self.validate(actor_id=actor_id)
        event = valid_event()
        event["sender"]["login"] = "someone-else"
        with self.assertRaisesRegex(ValueError, "login"):
            self.validate(event)

    def test_rejects_fork_repository_and_repository_mismatch(self):
        event = valid_event()
        event["repository"]["fork"] = True
        with self.assertRaisesRegex(ValueError, "fork"):
            self.validate(event)
        event = valid_event()
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.validate(event, repository="other/project")

    def test_rejects_non_owner_and_organization_dispatch(self):
        event = valid_event()
        event["repository"]["owner"]["id"] = 777
        with self.assertRaisesRegex(ValueError, "Personal repository owner"):
            self.validate(event)
        event = valid_event()
        event["repository"]["owner"]["type"] = "Organization"
        with self.assertRaisesRegex(ValueError, "Personal-owned"):
            self.validate(event)

    def test_rejects_wrong_ref_or_default_branch_disagreement(self):
        with self.assertRaisesRegex(ValueError, "default branch"):
            self.validate(ref="refs/heads/feature")
        event = valid_event()
        event["repository"]["default_branch"] = "trunk"
        with self.assertRaisesRegex(ValueError, "default-branch"):
            self.validate(event)

    def test_rejects_non_admin_or_failed_permission_lookup(self):
        for permission in (None, "", "read", "write", "maintain"):
            with self.subTest(permission=permission):
                with self.assertRaisesRegex(ValueError, "admin"):
                    self.validate(permission=permission)

    def test_rejects_ambiguous_or_malformed_event_payload(self):
        for event in ({}, {"sender": None}, {"sender": {"type": "User"}}):
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    self.validate(event)
        with self.assertRaises(ValueError):
            identity.validate_initiator(None, repository="example/project", actor_login="maintainer", actor_id="6056661", ref="refs/heads/main", default_branch="main", permission="admin")


if __name__ == "__main__":
    unittest.main()
