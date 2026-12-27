from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from template_update import (  # noqa: E402
    extract_destination_branch_pattern,
    load_destination_branch_policy,
    template_update_branch_name,
    validate_destination_branch_policy_attestation_ownership,
)


class DestinationBranchPolicyAttestationTests(unittest.TestCase):
    def make_fixture(self):
        support_files = {
            "scripts/validate_branch_name.py": (
                b"BRANCH_PATTERNS = (r'^(main|feat/issue-[1-9][0-9]*)$', "
                b"r'^(fix|docs)/issue-[1-9][0-9]*$')\n"
                b"def is_valid_branch_name(name):\n"
                b"    return any(re.fullmatch(pattern, name) for pattern in BRANCH_PATTERNS)\n"
            ),
            "scripts/branch_name_policy.py": (
                b"from validate_branch_name import is_valid_branch_name\n"
                b"def validate_branch(name):\n"
                b"    return [] if is_valid_branch_name(name) else ['invalid branch']\n"
            ),
            "scripts/agent_branch_name_hook.py": (
                b"from check_branch_name import valid_name\n"
                b"def pre_tool_use(name):\n"
                b"    return valid_name(name)\n"
            ),
            "scripts/enforce_branch_name.py": (
                b"from check_branch_name import valid_name\n"
                b"def enforce(name):\n"
                b"    return valid_name(name)\n"
            ),
            "scripts/github-repository-bootstrap/pending_actions.py": (
                b"BRANCH_TYPES = ('feat', 'fix', 'docs')\n"
            ),
            ".github/workflows/branch-name-enforcement.yml": (
                b"name: Custom branch enforcement\non: [pull_request]\n"
            ),
            ".github/hooks/branch-name-enforcement.json": (
                b'{"version":1,"hook":"custom-branch-validator"}\n'
            ),
            ".codex/hooks.json": (
                b'{"hooks":{"PreToolUse":[{"command":"python3 scripts/agent_branch_name_hook.py"}]}}\n'
            ),
            ".agents/skills/branch-naming/SKILL.md": (
                b"# Destination branch policy\nUse the destination validator.\n"
            ),
            "docs/branch-naming-policy.md": (
                b"# Local branch policy\nCustom policy with feat, fix, and docs branches.\n"
            ),
            "docs/architecture/branch-naming-agent-enforcement.md": (
                b"# Branch naming enforcement\nHost hooks validate names before ref creation.\n"
            ),
            "docs/migrations/1.0.0-branch-naming.md": (
                b"# Branch naming migration\nLegacy branch names are not renamed automatically.\n"
            ),
        }
        bound_files = {
            path: hashlib.sha256(content).hexdigest()
            for path, content in support_files.items()
        }
        attestation = {
            "schema_version": 1,
            "branch_pattern": r"^(main|(?:feat|fix|docs)/issue-[1-9][0-9]*)$",
            "preferred_branch_template": "feat/issue-{issue_number}",
            "validator": {
                "path": "scripts/validate_branch_name.py",
                "sha256": bound_files["scripts/validate_branch_name.py"],
            },
            "bound_files": bound_files,
        }
        attestation_content = json.dumps(attestation, sort_keys=True).encode("utf-8")
        contents = dict(support_files)
        contents["branch-policy.json"] = attestation_content
        entries = {
            path: {
                "path": path,
                "sha": hashlib.sha1(path.encode("utf-8")).hexdigest(),
                "mode": "100644",
            }
            for path in contents
        }
        return contents, entries, attestation

    def load_fixture(self, contents, entries):
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, entry, cache: contents[entry["path"]],
        ):
            return load_destination_branch_policy(
                "example/target",
                entries,
                {},
                source_entries={},
            )

    def test_attestation_accepts_custom_multi_pattern_validator_and_bound_support(self):
        contents, entries, _ = self.make_fixture()
        policy = self.load_fixture(contents, entries)

        self.assertEqual(policy["contract"], "destination-branch-attestation-v1")
        self.assertEqual(policy["validator_path"], "scripts/validate_branch_name.py")
        self.assertEqual(policy["preferred_branch_template"], "feat/issue-{issue_number}")
        self.assertEqual(
            policy["pattern"],
            r"^(main|(?:feat|fix|docs)/issue-[1-9][0-9]*)$",
        )
        self.assertEqual(
            set(policy["bound_files"]),
            set(contents) - {"branch-policy.json"},
        )
        self.assertEqual(
            policy["source_sha256"]["branch-policy.json"],
            hashlib.sha256(contents["branch-policy.json"]).hexdigest(),
        )

    def test_preferred_template_drives_branch_name_and_actual_candidate_is_checked(self):
        contents, entries, _ = self.make_fixture()
        policy = self.load_fixture(contents, entries)
        self.assertEqual(
            template_update_branch_name(451, "a" * 40, destination_branch_policy=policy),
            "feat/issue-451",
        )

        invalid_policy = dict(policy)
        invalid_policy["pattern"] = r"^fix/issue-[1-9][0-9]*$"
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_NAME_REJECTED"):
            template_update_branch_name(451, "a" * 40, destination_branch_policy=invalid_policy)

    def test_stale_support_file_hash_fails_closed(self):
        contents, entries, _ = self.make_fixture()
        contents["docs/branch-naming-policy.md"] += b"changed after attestation\n"
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)

    def test_unbound_present_policy_path_fails_closed(self):
        contents, entries, _ = self.make_fixture()
        path = "docs/governance/branch-naming.md"
        contents[path] = b"# Unbound policy path\n"
        entries[path] = {
            "path": path,
            "sha": hashlib.sha1(path.encode("utf-8")).hexdigest(),
            "mode": "100644",
        }
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)

    def test_invalid_preferred_template_fails_closed(self):
        contents, entries, attestation = self.make_fixture()
        attestation["preferred_branch_template"] = "chore/issue-{issue_number}"
        contents["branch-policy.json"] = json.dumps(attestation, sort_keys=True).encode("utf-8")
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)

    def test_unknown_attestation_field_fails_closed(self):
        contents, entries, attestation = self.make_fixture()
        attestation["unreviewed_override"] = True
        contents["branch-policy.json"] = json.dumps(attestation, sort_keys=True).encode("utf-8")
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)

    def test_duplicate_attestation_locations_fail_closed(self):
        contents, entries, _ = self.make_fixture()
        path = ".github/branch-policy.json"
        contents[path] = contents["branch-policy.json"]
        entries[path] = {
            "path": path,
            "sha": hashlib.sha1(path.encode("utf-8")).hexdigest(),
            "mode": "100644",
        }
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)

    def test_attestation_must_remain_destination_owned(self):
        policy = {
            "contract": "destination-branch-attestation-v1",
            "attestation_path": "branch-policy.json",
        }
        with self.assertRaisesRegex(
            ValueError, "DESTINATION_BRANCH_POLICY_ATTESTATION_MUST_BE_DESTINATION_OWNED"
        ):
            validate_destination_branch_policy_attestation_ownership(
                policy,
                {"desired_state": {"managed_paths": {"branch-policy.json": {"owner": "repository-owned"}}}},
                {"desired_state": {"managed_paths": {}}},
            )

        with self.assertRaisesRegex(
            ValueError, "DESTINATION_BRANCH_POLICY_ATTESTATION_MUST_BE_DESTINATION_OWNED"
        ):
            validate_destination_branch_policy_attestation_ownership(
                policy,
                {"desired_state": {"managed_paths": {}}},
                {"desired_state": {"managed_paths": {"branch-policy.json": {"owner": "bootstrap-managed"}}}},
            )

        validate_destination_branch_policy_attestation_ownership(
            policy,
            {"desired_state": {"managed_paths": {}}},
            {"desired_state": {"managed_paths": {"branch-policy.json": {"owner": "repository-owned"}}}},
        )
        validate_destination_branch_policy_attestation_ownership(
            policy,
            {"desired_state": {"managed_paths": {}}},
            {"desired_state": {"managed_paths": {}}},
        )

    def test_legacy_literal_branch_pattern_names_remain_supported(self):
        self.assertEqual(
            extract_destination_branch_pattern('BRANCH_PATTERN = r"^(main|fix/issue-[0-9]+)$"'),
            r"^(main|fix/issue-[0-9]+)$",
        )
        self.assertEqual(
            extract_destination_branch_pattern('PATTERN = r"^(main|docs/issue-[0-9]+)$"'),
            r"^(main|docs/issue-[0-9]+)$",
        )
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            extract_destination_branch_pattern(
                'PATTERN = r"^main$"\nBRANCH_PATTERN = r"^feat/issue-[0-9]+$"'
            )


    def test_invalid_git_ref_template_fails_closed_even_when_pattern_matches(self):
        contents, entries, attestation = self.make_fixture()
        attestation["branch_pattern"] = r"^\.hidden/issue-[1-9][0-9]*$"
        attestation["preferred_branch_template"] = ".hidden/issue-{issue_number}"
        contents["branch-policy.json"] = json.dumps(attestation, sort_keys=True).encode("utf-8")
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)

    def test_symlinked_support_file_fails_closed(self):
        contents, entries, _ = self.make_fixture()
        entries["scripts/branch_name_policy.py"]["mode"] = "120000"
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            self.load_fixture(contents, entries)


if __name__ == "__main__":
    unittest.main()
