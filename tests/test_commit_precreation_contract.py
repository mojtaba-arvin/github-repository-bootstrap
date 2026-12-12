from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CommitPrecreationContractTests(unittest.TestCase):
    def test_always_on_agent_guidance_requires_transport_independent_preflight(self):
        guidance = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for required in (
            "Mandatory pre-creation gate",
            "GitHub Connector",
            "Gateway",
            "REST/GraphQL API",
            "If the validator cannot be run",
            "do not create the commit",
            "every commit subject",
        ):
            with self.subTest(required=required):
                self.assertIn(required, guidance)

    def test_commit_audit_skill_requires_fail_closed_preflight(self):
        skill = (ROOT / ".agents/skills/commit-message-audit/SKILL.md").read_text(encoding="utf-8")
        for required in (
            "Mandatory commit-creation gate (all transports)",
            "validated bytes/text must be the exact message",
            "fail closed",
            "GitHub Connector",
            "central Gateway",
            "complete paginated PR commit list",
        ):
            with self.subTest(required=required):
                self.assertIn(required, skill)

    def test_canonical_policy_documents_agent_precreation_gate(self):
        policy = (ROOT / "docs/commit-message-policy.md").read_text(encoding="utf-8")
        for required in (
            "mandatory **pre-creation gate**",
            "GitHub Connector",
            "Gateway",
            "REST/GraphQL",
            "If validation is unavailable or fails",
            "exact text validated must be the text submitted",
        ):
            with self.subTest(required=required):
                self.assertIn(required, policy)

    def test_manifest_digest_matches_canonical_skill(self):
        skill_path = ".agents/skills/commit-message-audit/SKILL.md"
        skill = (ROOT / skill_path).read_bytes()
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        expected = manifest["desired_state"]["managed_paths"][skill_path]["sha256"]
        self.assertEqual(hashlib.sha256(skill).hexdigest(), expected)


if __name__ == "__main__":
    unittest.main()
