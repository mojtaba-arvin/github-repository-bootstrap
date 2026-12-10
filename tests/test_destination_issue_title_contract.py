from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

import adoption_apply


class DestinationIssueTitleContractTests(unittest.TestCase):
    repository = "example/legacy-project"
    title = "chore(bootstrap): adopt shared repository baseline"
    conventional_policy = """# Commit message policy

Use Conventional Commits.

Format: <type>(<optional-scope>)<optional-breaking-marker>: <summary>

Allowed types include feat, fix, docs, refactor, test, ci, build, and chore.
"""

    def resolve(self, agents, *, tree=None, contributing=""):
        return adoption_apply._destination_issue_title(
            agents,
            repository=self.repository,
            target_tree=tree or {},
            target_cache={},
            contributing_text=contributing,
        )

    def test_direct_agents_contract_remains_supported(self):
        agents = "# Instructions\n\nUse <type>(<scope>): <short, clear description>.\n"
        self.assertEqual(self.resolve(agents), self.title)

    def test_linked_canonical_conventional_commit_policy_is_accepted(self):
        agents = "# Instructions\n\nFollow the [commit message policy](docs/governance/commit-messages.md).\n"
        entry = {
            "path": "docs/governance/commit-messages.md",
            "type": "blob",
            "mode": "100644",
        }
        with patch("adoption_apply.decode_blob", return_value=self.conventional_policy.encode()):
            self.assertEqual(
                adoption_apply._destination_issue_title(
                    agents,
                    repository=self.repository,
                    target_tree={entry["path"]: entry},
                    target_cache={},
                ),
                self.title,
            )

    def test_linked_policy_path_is_included_in_bounded_preflight_read(self):
        agents = "Follow the [commit message policy](docs/governance/commit-messages.md).\\n"
        self.assertEqual(
            adoption_apply._destination_issue_title_policy_paths(agents),
            {"docs/governance/commit-messages.md"},
        )

    def test_ambiguous_policy_links_are_all_inventoried_then_rejected(self):
        agents = (
            "See [commit message policy](docs/commit-policy.md) and "
            "[message policy](docs/messages.md).\\n"
        )
        self.assertEqual(
            adoption_apply._destination_issue_title_policy_paths(agents),
            {"docs/commit-policy.md", "docs/messages.md"},
        )
        with self.assertRaisesRegex(ValueError, "POLICY_LINK_AMBIGUOUS"):
            self.resolve(agents)

    def test_unsafe_policy_link_does_not_expand_bounded_preflight_read(self):
        for target in ("../commit-policy.md", "/docs/commit-policy.md", "https://example.com/policy.md"):
            with self.subTest(target=target):
                agents = f"See [commit message policy]({target}).\\n"
                self.assertEqual(adoption_apply._destination_issue_title_policy_paths(agents), set())

    def test_linked_policy_must_be_present_and_regular(self):
        agents = "See [commit message policy](docs/governance/commit-messages.md).\n"
        with self.assertRaisesRegex(ValueError, "POLICY_UNREADABLE"):
            self.resolve(agents)

        symlink = {
            "path": "docs/governance/commit-messages.md",
            "type": "blob",
            "mode": "120000",
        }
        with self.assertRaisesRegex(ValueError, "POLICY_UNREADABLE"):
            with patch("adoption_apply.decode_blob", return_value=self.conventional_policy.encode()):
                self.resolve(agents, tree={symlink["path"]: symlink})

    def test_external_and_traversal_links_are_rejected(self):
        for target in (
            "https://example.com/commit-message-policy.md",
            "../commit-message-policy.md",
            "/docs/commit-message-policy.md",
            "docs/commit-message-policy.md?raw=1",
        ):
            with self.subTest(target=target):
                agents = f"See [commit message policy]({target}).\n"
                with self.assertRaisesRegex(ValueError, "POLICY_LINK_UNSAFE"):
                    self.resolve(agents)

    def test_ambiguous_policy_links_are_rejected(self):
        agents = (
            "See [commit message policy](docs/commit-policy.md) and "
            "[message policy](docs/messages.md).\n"
        )
        with self.assertRaisesRegex(ValueError, "POLICY_LINK_AMBIGUOUS"):
            self.resolve(agents)

    def test_linked_policy_must_explicitly_support_conventional_commits_and_chore(self):
        agents = "See [commit message policy](docs/commit-policy.md).\n"
        entry = {"path": "docs/commit-policy.md", "type": "blob", "mode": "100644"}
        invalid = "# Commit policy\nFormat: <type>(<optional-scope>): <summary>\nAllowed: feat, fix.\n"
        with patch("adoption_apply.decode_blob", return_value=invalid.encode()):
            with self.assertRaisesRegex(ValueError, "POLICY_UNSUPPORTED"):
                adoption_apply._destination_issue_title(
                    agents,
                    repository=self.repository,
                    target_tree={entry["path"]: entry},
                    target_cache={},
                )

    def test_contributing_contract_fallback_is_supported(self):
        agents = "# Repository instructions\n\nSee docs/AGENTS.md for details.\n"
        contributing = "Issue titles use <type>(<scope>): <short, clear description>.\n"
        self.assertEqual(self.resolve(agents, contributing=contributing), self.title)

    def test_missing_contract_still_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "CONTRACT_UNSUPPORTED"):
            self.resolve("# Instructions\n\nNo issue title policy is defined.\n")


if __name__ == "__main__":
    unittest.main()
