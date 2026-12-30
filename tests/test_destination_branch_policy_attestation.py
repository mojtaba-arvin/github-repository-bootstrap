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
    extract_javascript_destination_branch_pattern,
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


    def test_default_policy_accepts_graphql_tree_oid_entries(self):
        contents = {
            "scripts/check_branch_name.py": (
                b'BRANCH_PATTERN = r"^(main|(?:fix|docs)/issue-[1-9][0-9]*)$"\\n'
            ),
            "scripts/branch_name_policy.py": b"from check_branch_name import valid_name\\n",
            ".github/workflows/branch-name-enforcement.yml": b"name: Branch enforcement\\non: [pull_request]\\n",
            ".github/hooks/branch-name-enforcement.json": b'{"version":1,"hook":"branch-name-enforcement"}\\n',
            ".agents/skills/branch-naming/SKILL.md": b"# Branch naming\\nUse type/issue-number.\\n",
            "docs/branch-naming-policy.md": b"# Branch naming policy\\nUse type/issue-number.\\n",
        }

        def tree_entry(path, content):
            blob = b"blob " + str(len(content)).encode("ascii") + b"\0" + content
            return {
                "path": path,
                "oid": hashlib.sha1(blob).hexdigest(),
                "mode": "100644",
                "type": "blob",
            }

        entries = {path: tree_entry(path, content) for path, content in contents.items()}
        source_entries = {path: dict(entry) for path, entry in entries.items()}
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, entry, cache: contents[entry["path"]],
        ):
            policy = load_destination_branch_policy(
                "example/target",
                entries,
                {},
                source_entries=source_entries,
            )

        self.assertEqual(policy["contract"], "bootstrap-no-slug-v1")
        self.assertIn("scripts/check_branch_name.py", policy["source_paths"])
        self.assertEqual(
            policy["bootstrap_default_source_blobs"]["scripts/check_branch_name.py"],
            entries["scripts/check_branch_name.py"]["oid"],
        )

    def _default_policy_tree_entry(self, path, content):
        blob = b"blob " + str(len(content)).encode("ascii") + b"\\0" + content
        return {"path": path, "oid": hashlib.sha1(blob).hexdigest(), "mode": "100644", "type": "blob"}

    def _default_policy_contents(self, historical_doc):
        return {
            "scripts/check_branch_name.py": b'BRANCH_PATTERN = r"^(main|(?:fix|docs)/issue-[1-9][0-9]*)$"\\n',
            "scripts/branch_name_policy.py": b"from check_branch_name import valid_name\\n",
            ".github/workflows/branch-name-enforcement.yml": b"name: Branch enforcement\\non: [pull_request]\\n",
            ".github/hooks/branch-name-enforcement.json": b'{"version":1,"hook":"branch-name-enforcement"}\\n',
            ".agents/skills/branch-naming/SKILL.md": b"# Branch naming\\nUse type/issue-number.\\n",
            "docs/branch-naming-policy.md": historical_doc,
        }

    def test_historical_bootstrap_default_doc_requires_exact_release_pair(self):
        root = Path(__file__).resolve().parents[1]
        historical_doc = (root / "migration-bases/bootstrap-branch-policy-v1.1.3.md").read_bytes()
        current_doc = b"# Current Bootstrap branch policy\\n"
        target_contents = self._default_policy_contents(historical_doc)
        source_contents = dict(target_contents)
        source_contents["docs/branch-naming-policy.md"] = current_doc
        entries = {
            path: self._default_policy_tree_entry(path, content)
            for path, content in target_contents.items()
        }
        source_entries = {
            path: self._default_policy_tree_entry(path, content)
            for path, content in source_contents.items()
        }
        # GitHub's tree OID is the source release's blob SHA; checkout line-ending
        # normalization must not be used to synthesize this API-provided identity.
        entries["docs/branch-naming-policy.md"]["oid"] = "4bc328ac911699805d68eb4908c67a56a51384fd"
        target_manifest = {
            "applied_state": {
                "source_repository": "mojtaba-arvin/github-repository-bootstrap",
                "source_commit": "944e2a687ca46dd47eab3f801056e1f9c04024bc",
            },
            "desired_state": {
                "components": {"github-repository-bootstrap": {"version": "1.1.3"}}
            },
        }
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, entry, cache: target_contents[entry["path"]],
        ):
            policy = load_destination_branch_policy(
                "example/target",
                entries,
                {},
                source_entries=source_entries,
                target_manifest=target_manifest,
                source_repository="mojtaba-arvin/github-repository-bootstrap",
            )
        self.assertEqual(policy["contract"], "bootstrap-no-slug-v1")
        self.assertEqual(
            policy["bootstrap_default_source_blobs"]["docs/branch-naming-policy.md"],
            entries["docs/branch-naming-policy.md"]["oid"],
        )

    def test_modified_historical_bootstrap_default_doc_remains_unsupported(self):
        root = Path(__file__).resolve().parents[1]
        historical_doc = (root / "migration-bases/bootstrap-branch-policy-v1.1.3.md").read_bytes()
        modified_doc = historical_doc + b"\\nLocal modification.\\n"
        current_doc = b"# Current Bootstrap branch policy\\n"
        target_contents = self._default_policy_contents(modified_doc)
        source_contents = dict(target_contents)
        source_contents["docs/branch-naming-policy.md"] = current_doc
        entries = {
            path: self._default_policy_tree_entry(path, content)
            for path, content in target_contents.items()
        }
        source_entries = {
            path: self._default_policy_tree_entry(path, content)
            for path, content in source_contents.items()
        }
        entries["docs/branch-naming-policy.md"]["oid"] = "f" * 40
        target_manifest = {
            "applied_state": {
                "source_repository": "mojtaba-arvin/github-repository-bootstrap",
                "source_commit": "944e2a687ca46dd47eab3f801056e1f9c04024bc",
            },
            "desired_state": {
                "components": {"github-repository-bootstrap": {"version": "1.1.3"}}
            },
        }
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, entry, cache: target_contents[entry["path"]],
        ):
            with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
                load_destination_branch_policy(
                    "example/target",
                    entries,
                    {},
                    source_entries=source_entries,
                    target_manifest=target_manifest,
                    source_repository="mojtaba-arvin/github-repository-bootstrap",
                )

    def test_historical_bootstrap_default_doc_requires_matching_applied_commit(self):
        root = Path(__file__).resolve().parents[1]
        historical_doc = (root / "migration-bases/bootstrap-branch-policy-v1.1.3.md").read_bytes()
        current_doc = b"# Current Bootstrap branch policy\\n"
        target_contents = self._default_policy_contents(historical_doc)
        source_contents = dict(target_contents)
        source_contents["docs/branch-naming-policy.md"] = current_doc
        entries = {
            path: self._default_policy_tree_entry(path, content)
            for path, content in target_contents.items()
        }
        source_entries = {
            path: self._default_policy_tree_entry(path, content)
            for path, content in source_contents.items()
        }
        entries["docs/branch-naming-policy.md"]["oid"] = "4bc328ac911699805d68eb4908c67a56a51384fd"
        target_manifest = {
            "applied_state": {
                "source_repository": "mojtaba-arvin/github-repository-bootstrap",
                "source_commit": "0" * 40,
            },
            "desired_state": {
                "components": {"github-repository-bootstrap": {"version": "1.1.3"}}
            },
        }
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, entry, cache: target_contents[entry["path"]],
        ):
            with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
                load_destination_branch_policy(
                    "example/target",
                    entries,
                    {},
                    source_entries=source_entries,
                    target_manifest=target_manifest,
                    source_repository="mojtaba-arvin/github-repository-bootstrap",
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


    def test_javascript_consumer_validator_is_parsed_without_execution_and_drives_slug_branch(self):
        pattern_source = (
            "const BRANCH_NAME_PATTERN = /^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)"
            "\\/issue-[0-9]+-[a-z0-9]+(?:-[a-z0-9]+)*)$/;\n"
            "const branchName = process.argv[2] ?? \"\";\n"
        )
        expected_pattern = (
            r"^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)"
            r"/issue-[0-9]+-[a-z0-9]+(?:-[a-z0-9]+)*)$"
        )
        self.assertEqual(
            extract_javascript_destination_branch_pattern(pattern_source),
            expected_pattern,
        )
        contents = {
            "scripts/validate-branch-name.mjs": pattern_source.encode("utf-8"),
            "docs/governance/branch-naming.md": (
                b"# Consumer branch policy\nThe JS validator is authoritative.\n"
            ),
        }

        def entry(path, content):
            blob = b"blob " + str(len(content)).encode("ascii") + b"\0" + content
            return {
                "path": path,
                "oid": hashlib.sha1(blob).hexdigest(),
                "mode": "100644",
                "type": "blob",
            }

        entries = {
            path: entry(path, content)
            for path, content in contents.items()
        }
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, tree_entry, cache: contents[tree_entry["path"]],
        ):
            policy = load_destination_branch_policy(
                "example/consumer",
                entries,
                {},
                source_entries={},
            )
        self.assertEqual(policy["contract"], "destination-branch-pattern-v1")
        self.assertEqual(policy["pattern"], expected_pattern)
        self.assertIn("scripts/validate-branch-name.mjs", policy["source_paths"])
        self.assertIn("docs/governance/branch-naming.md", policy["source_paths"])
        self.assertEqual(
            template_update_branch_name(
                385,
                "a" * 40,
                destination_branch_policy=policy,
            ),
            "chore/issue-385-update-shared-template",
        )

    def test_javascript_pattern_extractor_rejects_dynamic_and_duplicate_declarations(self):
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            extract_javascript_destination_branch_pattern(
                'const BRANCH_NAME_PATTERN = new RegExp("^fix/issue-" + suffix);\n'
            )
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            extract_javascript_destination_branch_pattern(
                "const BRANCH_NAME_PATTERN = /^fix\\/issue-[0-9]+$/;\n"
                "const BRANCH_NAME_PATTERN = /^docs\\/issue-[0-9]+$/;\n"
            )

    def test_attestation_accepts_hash_bound_javascript_validator(self):
        contents, entries, attestation = self.make_fixture()
        contents.pop("scripts/validate_branch_name.py")
        entries.pop("scripts/validate_branch_name.py")
        js = (
            b"const BRANCH_NAME_PATTERN = /^(main|feat\\/issue-[1-9][0-9]*)$/;\n"
            b"process.exitCode = BRANCH_NAME_PATTERN.test(process.argv[2] ?? \"\") ? 0 : 1;\n"
        )
        contents["scripts/validate-branch-name.mjs"] = js
        entries["scripts/validate-branch-name.mjs"] = {
            "path": "scripts/validate-branch-name.mjs",
            "oid": hashlib.sha1(b"blob " + str(len(js)).encode("ascii") + b"\\0" + js).hexdigest(),
            "mode": "100644",
            "type": "blob",
        }
        bound_files = {
            path: hashlib.sha256(content).hexdigest()
            for path, content in contents.items()
            if path != "branch-policy.json"
        }
        attestation["validator"] = {
            "path": "scripts/validate-branch-name.mjs",
            "sha256": bound_files["scripts/validate-branch-name.mjs"],
        }
        attestation["bound_files"] = bound_files
        contents["branch-policy.json"] = json.dumps(attestation, sort_keys=True).encode("utf-8")
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, tree_entry, cache: contents[tree_entry["path"]],
        ):
            policy = load_destination_branch_policy(
                "example/target",
                entries,
                {},
                source_entries={},
            )
        self.assertEqual(
            policy["validator_path"],
            "scripts/validate-branch-name.mjs",
        )

if __name__ == "__main__":
    unittest.main()
