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
    target_base_sha = "f" * 40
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
            target_base_sha=self.target_base_sha,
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
                    target_base_sha=self.target_base_sha,
                    target_tree={entry["path"]: entry},
                    target_cache={},
                ),
                self.title,
            )

    def test_linked_policy_is_read_from_exact_target_tree_when_not_in_initial_snapshot(self):
        agents = "See [commit message policy](docs/governance/commit-messages.md).\n"
        entry = {
            "path": "docs/governance/commit-messages.md",
            "type": "blob",
            "mode": "100644",
        }
        with patch("adoption_apply.tree_map", return_value=("t" * 40, {entry["path"]: entry})) as tree_map:
            with patch("adoption_apply.decode_blob", return_value=self.conventional_policy.encode()):
                self.assertEqual(
                    adoption_apply._destination_issue_title(
                        agents,
                        repository=self.repository,
                        target_base_sha=self.target_base_sha,
                        target_tree={},
                        target_cache={},
                    ),
                    self.title,
                )
        tree_map.assert_called_once_with(
            self.repository,
            self.target_base_sha,
            {"docs/governance/commit-messages.md"},
        )

    def test_linked_policy_must_be_present_and_regular(self):
        agents = "See [commit message policy](docs/governance/commit-messages.md).\n"
        with patch("adoption_apply.tree_map", return_value=("t" * 40, {})):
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
                    target_base_sha=self.target_base_sha,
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
