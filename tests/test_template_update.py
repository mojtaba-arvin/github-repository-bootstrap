from __future__ import annotations

import copy
import hashlib
import json
import sys
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from template_update import (  # noqa: E402
    branch_content_matches_plan,
    extract_destination_branch_pattern,
    load_destination_branch_policy,
    template_update_branch_name,
    format_update_pr_body,
    api,
    graphql,
    create_pull_request_rest,
    existing_pr_update_commit_message,
    GitHubAPIError,
    destination_head_is_current,
    plan_update,
    load_applied_source_bases,
    agent_policy_preservation_verification,
    prepare_self_adoption_target_manifest,
    SELF_ADOPTION_COMMIT_MESSAGE,
    SELF_ADOPTION_PR_TITLE,
    gateway_child_update_required,
    gateway_child_plan_enabled,
    merge_source_components,
    destination_paths_to_read,
    validate_source_version_consistency,
    update_gateway_child_manifest,
    merge_existing_pr_trees,
    merge_agents_guidance_after_full_file_move,
    validate_existing_pr_context,
    target_merge_policy,
    resolve_update_pull_request,
    git_blob_sha,
    resolve_commit,
    validate_contract,
    validate_destination_manifest_for_update,
    load_destination_compatibility_contract,
    tree_map,
    main as template_update_main,
)
from adoption_contract import combine_composite_plan, canonical_plan_document  # noqa: E402
from github_api_client import CliGitHubApiClient, GitHubTokenApiClient, current_github_api_client, use_github_api_client
from check_commit_message import validate as validate_commit_message
from check_branch_name import valid_name


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


MANIFEST = __import__("json").loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
MANIFEST_SCHEMA = __import__("json").loads((ROOT / "bootstrap-manifest.schema.json").read_text(encoding="utf-8"))
MATRIX = __import__("json").loads((ROOT / "component-compatibility.json").read_text(encoding="utf-8"))
MATRIX_SCHEMA = __import__("json").loads((ROOT / "component-compatibility.schema.json").read_text(encoding="utf-8"))


class TemplateUpdateBranchAndPRBodyTests(unittest.TestCase):
    def test_consumer_update_branch_uses_canonical_issue_name(self):
        source_a = "a" * 40
        source_b = "b" * 40
        policy = {
            "contract": "bootstrap-no-slug-v1", "source_paths": [],
            "source_sha256": {}, "pattern": None,
        }
        branch_a = template_update_branch_name(397, source_a, destination_branch_policy=policy)
        branch_b = template_update_branch_name(397, source_b, destination_branch_policy=policy)
        self.assertEqual(branch_a, "chore/issue-397")
        self.assertEqual(branch_a, branch_b)
        self.assertTrue(valid_name(branch_a))

    def test_consumer_update_branch_rejects_missing_destination_policy(self):
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_REQUIRED"):
            template_update_branch_name(397, "a" * 40)

    def test_self_adoption_keeps_bootstrap_no_slug_branch_policy(self):
        self.assertEqual(
            template_update_branch_name(1100, "b" * 40, self_adoption=True),
            "chore/issue-1100",
        )

    def test_consumer_update_branch_uses_slug_required_destination_policy(self):
        policy = {
            "contract": "destination-branch-pattern-v1",
            "source_paths": ["scripts/check_branch_name.py"],
            "source_sha256": {"scripts/check_branch_name.py": "a" * 64},
            "pattern": r"^(main|chore/issue-[0-9]+-[a-z0-9]+(-[a-z0-9]+)*)$",
        }
        self.assertEqual(
            template_update_branch_name(451, "a" * 40, destination_branch_policy=policy),
            "chore/issue-451-update-shared-template",
        )

    def test_consumer_update_branch_uses_destination_no_slug_policy(self):
        policy = {
            "contract": "destination-branch-pattern-v1",
            "source_paths": ["scripts/check_branch_name.py"],
            "source_sha256": {"scripts/check_branch_name.py": "b" * 64},
            "pattern": r"^(main|chore/issue-[0-9]+)$",
        }
        self.assertEqual(
            template_update_branch_name(451, "a" * 40, destination_branch_policy=policy),
            "chore/issue-451",
        )

    def test_destination_branch_pattern_is_parsed_without_executing_source(self):
        source = """import re
PATTERN = re.compile(
    r"^(main|chore/issue-[0-9]+-"
    r"[a-z0-9]+(-[a-z0-9]+)*)$"
)
"""
        expected = r"^(main|chore/issue-[0-9]+-[a-z0-9]+(-[a-z0-9]+)*)$"
        self.assertEqual(extract_destination_branch_pattern(source), expected)
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED"):
            extract_destination_branch_pattern("PATTERN = build_pattern()")

    def test_destination_branch_policy_binds_exact_validator_content(self):
        source = """import re
PATTERN = re.compile(
    r"^(main|chore/issue-[0-9]+-"
    r"[a-z0-9]+(-[a-z0-9]+)*)$"
)
""".encode()
        entries = {"scripts/check_branch_name.py": {"path": "scripts/check_branch_name.py", "sha": "c" * 40, "mode": "100644"}}
        with patch("template_update.tree_map", return_value=("d" * 40, entries)), patch(
            "template_update.decode_blob", return_value=source
        ):
            policy = load_destination_branch_policy("example/target", entries, {})
        self.assertEqual(policy["contract"], "destination-branch-pattern-v1")
        self.assertEqual(policy["source_paths"], ["scripts/check_branch_name.py"])
        self.assertEqual(policy["pattern"], r"^(main|chore/issue-[0-9]+-[a-z0-9]+(-[a-z0-9]+)*)$")
        self.assertEqual(policy["source_sha256"]["scripts/check_branch_name.py"], hashlib.sha256(source).hexdigest())

    def test_exact_bootstrap_default_policy_is_bound_by_source_blobs(self):
        paths = (
            "scripts/check_branch_name.py",
            "scripts/branch_name_policy.py",
            ".github/workflows/branch-name-enforcement.yml",
            ".github/hooks/branch-name-enforcement.json",
            "docs/branch-naming-policy.md",
            ".agents/skills/branch-naming/SKILL.md",
        )
        shas = {path: chr(ord("c") + index) * 40 for index, path in enumerate(paths)}
        entries = {
            path: {"path": path, "sha": shas[path], "mode": "100644"}
            for path in paths
        }
        source_entries = {
            path: {"path": path, "sha": shas[path], "mode": "100644"}
            for path in paths
        }
        contents = {path: f"immutable source bytes for {path}".encode() for path in paths}
        with patch(
            "template_update.decode_blob",
            side_effect=lambda repository, entry, cache: contents[entry["path"]],
        ):
            policy = load_destination_branch_policy(
                "example/target", entries, {}, source_entries=source_entries
            )
        self.assertEqual(policy["contract"], "bootstrap-no-slug-v1")
        self.assertEqual(policy["source_paths"], sorted(paths))
        self.assertEqual(
            policy["bootstrap_default_source_blobs"],
            {path: shas[path] for path in paths},
        )
        self.assertEqual(
            policy["source_sha256"],
            {path: hashlib.sha256(contents[path]).hexdigest() for path in paths},
        )

    def test_modified_default_validator_is_not_treated_as_bootstrap_default(self):
        paths = ("scripts/check_branch_name.py", "scripts/branch_name_policy.py")
        source_entries = {
            path: {"path": path, "sha": "c" * 40, "mode": "100644"}
            for path in paths
        }
        entries = {
            "scripts/check_branch_name.py": {
                "path": "scripts/check_branch_name.py", "sha": "d" * 40, "mode": "100644"
            },
            "scripts/branch_name_policy.py": {
                "path": "scripts/branch_name_policy.py", "sha": "c" * 40, "mode": "100644"
            },
        }
        with patch("template_update.decode_blob", return_value=b"PATTERN = build_pattern()"):
            with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
                load_destination_branch_policy(
                    "example/target", entries, {}, source_entries=source_entries
                )

    def test_literal_custom_validator_takes_precedence_over_default_validator(self):
        pattern_source = b'import re\nPATTERN = re.compile(r"^(main|feat/issue-[0-9]+-[a-z0-9]+)$")\n'
        entries = {
            "scripts/validate_branch_name.py": {
                "path": "scripts/validate_branch_name.py", "sha": "a" * 40, "mode": "100644"
            },
            "scripts/check_branch_name.py": {
                "path": "scripts/check_branch_name.py", "sha": "b" * 40, "mode": "100644"
            },
        }
        with patch("template_update.decode_blob", return_value=pattern_source):
            policy = load_destination_branch_policy("example/target", entries, {})
        self.assertEqual(policy["contract"], "destination-branch-pattern-v1")
        self.assertEqual(policy["source_paths"], ["scripts/validate_branch_name.py"])
        self.assertEqual(policy["pattern"], r"^(main|feat/issue-[0-9]+-[a-z0-9]+)$")

    def test_modified_loader_or_enforcement_workflow_fails_closed(self):
        source_paths = (
            "scripts/check_branch_name.py",
            "scripts/branch_name_policy.py",
            ".github/workflows/branch-name-enforcement.yml",
        )
        source_entries = {
            path: {"path": path, "sha": "c" * 40, "mode": "100644"}
            for path in source_paths
        }
        entries = {
            path: {"path": path, "sha": ("d" * 40 if path.endswith(".yml") else "c" * 40), "mode": "100644"}
            for path in source_paths
        }
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            load_destination_branch_policy(
                "example/target", entries, {}, source_entries=source_entries
            )

        entries[".github/workflows/branch-name-enforcement.yml"]["sha"] = "c" * 40
        entries["scripts/branch_name_policy.py"]["sha"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            load_destination_branch_policy(
                "example/target", entries, {}, source_entries=source_entries
            )

    def test_modified_informational_policy_document_fails_closed(self):
        paths = (
            "scripts/check_branch_name.py",
            "scripts/branch_name_policy.py",
            "docs/branch-naming-policy.md",
        )
        source_entries = {
            path: {"path": path, "sha": "c" * 40, "mode": "100644"}
            for path in paths
        }
        entries = {
            path: {"path": path, "sha": ("d" * 40 if path.endswith(".md") else "c" * 40), "mode": "100644"}
            for path in paths
        }
        with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
            load_destination_branch_policy(
                "example/target", entries, {}, source_entries=source_entries
            )

    def test_local_policy_document_prevents_default_fallback(self):
        paths = ("scripts/check_branch_name.py", "scripts/branch_name_policy.py")
        shas = {path: "c" * 40 for path in paths}
        entries = {
            path: {"path": path, "sha": shas[path], "mode": "100644"}
            for path in paths
        }
        entries["docs/governance/branch-naming.md"] = {
            "path": "docs/governance/branch-naming.md", "sha": "d" * 40, "mode": "100644"
        }
        source_entries = {
            path: {"path": path, "sha": shas[path], "mode": "100644"}
            for path in paths
        }
        with patch("template_update.decode_blob", return_value=b"same immutable source"):
            with self.assertRaisesRegex(ValueError, "DESTINATION_BRANCH_POLICY_UNSUPPORTED"):
                load_destination_branch_policy(
                    "example/target", entries, {}, source_entries=source_entries
                )

    def test_destination_branch_policy_fails_closed_for_unparseable_policy_markers(self):
        entries = {"docs/branch-naming-policy.md": {"path": "docs/branch-naming-policy.md", "sha": "f" * 40, "mode": "100644"}}
        with patch("template_update.tree_map", return_value=("d" * 40, entries)):
            with self.assertRaisesRegex(ValueError, "UNSUPPORTED"):
                load_destination_branch_policy("example/target", entries, {})

    def test_destination_branch_policy_uses_bootstrap_default_only_without_policy_markers(self):
        with patch("template_update.tree_map", return_value=("d" * 40, {})):
            policy = load_destination_branch_policy("example/target", {}, {})
        self.assertEqual(policy["contract"], "bootstrap-no-slug-v1")

    def test_branch_name_rejects_invalid_issue_or_source(self):
        with self.assertRaisesRegex(ValueError, "positive integer"):
            template_update_branch_name(0, "a" * 40)
        with self.assertRaisesRegex(ValueError, "full lowercase commit SHA"):
            template_update_branch_name(397, "A" * 40)

    def test_pr_body_contains_one_explicit_issue_field_and_merge_close_directive(self):
        body = format_update_pr_body(397, "Apply the compatible managed update.\n\n")
        self.assertEqual(body.count("Issue: #397"), 1)
        self.assertEqual(body.count("Closes #397"), 1)


    def test_canonical_plan_document_binds_destination_branch_policy(self):
        plan = {
            "status": "READY", "operations": [], "source_verification": [],
            "destination_verification": [], "adopt_identical": [],
            "reconciliation_evidence": [],
            "gateway_child_validation": {"status": "READY", "mode": "BOOTSTRAP_CHILD"},
            "agents_integration": {"status": "READY"}, "ownership": {},
            "preserved_destination_paths": [], "conflicts": [], "summary": {},
        }
        kwargs = {
            "target_repository": "example/target", "default_branch": "main",
            "destination_base_sha": "b" * 40,
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "c" * 40,
            "gateway_source": {
                "repository": "mojtaba-arvin/github-agent-gateway",
                "commit": "d" * 40, "version": "0.4.0",
            },
            "profile": "standard-agent",
        }
        without_policy = canonical_plan_document(**kwargs, plan=plan)
        plan["destination_branch_policy"] = {
            "contract": "destination-branch-pattern-v1",
            "source_paths": ["scripts/check_branch_name.py"],
            "source_sha256": {"scripts/check_branch_name.py": "e" * 64},
            "pattern": r"^chore/issue-[0-9]+-[a-z0-9]+$",
        }
        with_policy = canonical_plan_document(**kwargs, plan=plan)
        self.assertNotEqual(without_policy, with_policy)
        self.assertEqual(with_policy["plan"]["destination_branch_policy"]["pattern"], r"^chore/issue-[0-9]+-[a-z0-9]+$")


class DestinationCompatibilityContractTests(unittest.TestCase):
    def setUp(self):
        self.repository = "example/legacy-project"
        self.source_matrix = {"source": "pinned"}
        self.source_matrix_schema = {"schema": "pinned"}
        self.cache = {}

    def test_legacy_destination_without_both_matrix_files_uses_pinned_validation_scaffold(self):
        with patch("template_update.load_json_blob") as load:
            matrix, schema = load_destination_compatibility_contract(
                self.repository, {}, self.cache, self.source_matrix, self.source_matrix_schema
            )
        self.assertIs(matrix, self.source_matrix)
        self.assertIs(schema, self.source_matrix_schema)
        load.assert_not_called()

    def test_destination_with_both_matrix_files_keeps_validating_its_own_pair(self):
        entries = {
            "component-compatibility.json": {"type": "blob", "mode": "100644"},
            "component-compatibility.schema.json": {"type": "blob", "mode": "100644"},
        }
        loaded = {
            "component-compatibility.json": {"matrix": "destination"},
            "component-compatibility.schema.json": {"schema": "destination"},
        }
        with patch(
            "template_update.load_json_blob",
            side_effect=lambda _repo, _entries, path, _cache: loaded[path],
        ) as load:
            matrix, schema = load_destination_compatibility_contract(
                self.repository, entries, self.cache, self.source_matrix, self.source_matrix_schema
            )
        self.assertEqual(matrix, loaded["component-compatibility.json"])
        self.assertEqual(schema, loaded["component-compatibility.schema.json"])
        self.assertEqual(
            [call.args[2] for call in load.call_args_list],
            ["component-compatibility.json", "component-compatibility.schema.json"],
        )

    def test_partial_destination_matrix_fails_closed(self):
        for entries in (
            {"component-compatibility.json": {"type": "blob", "mode": "100644"}},
            {"component-compatibility.schema.json": {"type": "blob", "mode": "100644"}},
        ):
            with self.subTest(entries=sorted(entries)):
                with self.assertRaisesRegex(ValueError, "must both exist or both be absent"):
                    load_destination_compatibility_contract(
                        self.repository, entries, self.cache, self.source_matrix, self.source_matrix_schema
                    )


class TemplateUpdatePlanTests(unittest.TestCase):
    def test_immutable_source_version_matches_manifest_component_version(self):
        manifest = {
            "desired_state": {
                "components": {
                    "github-repository-bootstrap": {"version": "0.2.2"}
                }
            }
        }
        self.assertEqual(validate_source_version_consistency("0.2.2\n", manifest), "0.2.2")

    def test_immutable_source_version_mismatch_fails_closed(self):
        manifest = {
            "desired_state": {
                "components": {
                    "github-repository-bootstrap": {"version": "0.2.2"}
                }
            }
        }
        with self.assertRaisesRegex(ValueError, "VERSION does not match"):
            validate_source_version_consistency("0.2.1\n", manifest)

    def test_immutable_source_version_missing_metadata_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "version.*missing"):
            validate_source_version_consistency("0.2.2\n", {})

    def setUp(self):
        self.old = b"previous baseline\n"
        self.new = b"updated baseline\n"
        self.path = ".github/agent-tasks/test.sh"
        self.source = {
            "schema_version": 2,
            "desired_state": {
                "managed_paths": {
                    self.path: {
                        "owner": "bootstrap-managed",
                        "source_path": self.path,
                        "sha256": digest(self.new),
                    }
                }
            },
        }
        self.destination = {
            "schema_version": 2,
            "desired_state": {
                "managed_paths": {
                    self.path: {
                        "owner": "bootstrap-managed",
                        "source_path": self.path,
                        "sha256": digest(self.old),
                    },
                    "README.md": {"owner": "repository-owned"},
                    "scripts/owner-policy.sh": {"owner": "owner-managed"},
                }
            },
            "applied_state": {"status": "NOT_RECORDED", "operations": []},
        }
        self.common = {
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "a" * 40,
            "target_base_sha": "b" * 40,
        }

    def plan(self, destination_files=None, destination_modes=None, source_files=None, reconciliation_bases=None):
        return plan_update(
            copy.deepcopy(self.destination),
            copy.deepcopy(self.source),
            destination_files if destination_files is not None else {self.path: self.old},
            source_files if source_files is not None else {self.path: self.new},
            destination_modes if destination_modes is not None else {self.path: "100644"},
            {self.path: "100644"},
            reconciliation_bases=reconciliation_bases,
            **self.common,
        )

    def test_applied_source_base_merges_disjoint_destination_edits_and_tracks_source_digest(self):
        path = self.path
        base = b"first\nold baseline\nlast\n"
        source_content = b"first\nnew baseline\nlast\n"
        destination_content = b"first local\nold baseline\nlast\n"
        destination = copy.deepcopy(self.destination)
        destination["desired_state"]["managed_paths"][path]["sha256"] = digest(base)
        destination["applied_state"] = {
            "status": "APPLIED",
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "c" * 40,
            "operations": [],
        }
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"][path]["sha256"] = digest(source_content)
        result = plan_update(
            destination, source, {path: destination_content}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            source_commit="d" * 40, target_base_sha="e" * 40,
            reconciliation_bases={path: base},
        )
        self.assertEqual(result["status"], "READY")
        merged = result["operations"][0]["content"]
        self.assertEqual(merged, b"first local\nnew baseline\nlast\n")
        updated_entry = result["updated_manifest"]["desired_state"]["managed_paths"][path]
        self.assertEqual(updated_entry["sha256"], digest(merged))
        self.assertEqual(updated_entry["source_sha256"], digest(source_content))
        self.assertEqual(result["reconciliation_evidence"][0]["kind"], "THREE_WAY_MERGE")

    def test_applied_source_base_overlapping_edits_remain_blocked(self):
        path = self.path
        base = b"first\nold baseline\nlast\n"
        source_content = b"first\nnew source\nlast\n"
        destination_content = b"first\nnew local\nlast\n"
        destination = copy.deepcopy(self.destination)
        destination["desired_state"]["managed_paths"][path]["sha256"] = digest(base)
        destination["applied_state"] = {
            "status": "APPLIED",
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "c" * 40,
            "operations": [],
        }
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"][path]["sha256"] = digest(source_content)
        result = plan_update(
            destination, source, {path: destination_content}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            source_commit="d" * 40, target_base_sha="e" * 40,
            reconciliation_bases={path: base},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["conflicts"][0]["reconciliation_reason"], "THREE_WAY_CONFLICT")

    def test_untracked_branch_policy_file_is_preserved_and_marked_repository_owned(self):
        path = ".agents/skills/branch-naming/SKILL.md"
        source = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {
                path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(b"shared policy\n")}
            }},
        }
        destination = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {}},
            "applied_state": {"status": "NOT_RECORDED", "operations": []},
        }
        local = b"destination-specific branch policy\n"
        result = plan_update(
            destination, source, {path: local}, {path: b"shared policy\n"},
            {path: "100644"}, {path: "100644"},
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            source_commit="a" * 40, target_base_sha="b" * 40,
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["preserved_untracked_paths"], [path])
        self.assertEqual(result["updated_manifest"]["desired_state"]["managed_paths"][path], {
            "owner": "repository-owned"
        })

    def test_load_applied_source_bases_requires_exact_manifest_digest(self):
        path = self.path
        base = b"previous baseline\n"
        manifest = {
            "applied_state": {
                "status": "APPLIED",
                "source_repository": "mojtaba-arvin/github-repository-bootstrap",
                "source_commit": "c" * 40,
            },
            "desired_state": {"managed_paths": {
                path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(base)}
            }},
        }
        ancestry = SimpleNamespace(returncode=0, stdout=b"")
        shown = SimpleNamespace(returncode=0, stdout=base)
        with patch("template_update.run_source_git", side_effect=[ancestry, shown]) as run:
            bases = load_applied_source_bases(Path("."), manifest, "d" * 40)
        self.assertEqual(bases, {path: base})
        self.assertEqual(run.call_count, 2)

        manifest["desired_state"]["managed_paths"][path]["sha256"] = "0" * 64
        with patch("template_update.run_source_git", side_effect=[ancestry, shown]):
            self.assertEqual(load_applied_source_bases(Path("."), manifest, "d" * 40), {})

    def test_git_database_api_failure_is_not_masked_by_undefined_flag(self):
        failed = SimpleNamespace(returncode=1, stdout="", stderr="HTTP 403: Resource not accessible by integration")
        with use_github_api_client(CliGitHubApiClient()), patch("github_api_client.subprocess.run", return_value=failed):
            with self.assertRaises(GitHubAPIError):
                api("POST", "repos/example/project/git/blobs", {"content": "eA==", "encoding": "base64"})

    def test_graphql_cli_failure_preserves_sanitized_diagnostic(self):
        failed = SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="HTTP 403: Resource not accessible by integration",
        )
        with use_github_api_client(CliGitHubApiClient()), patch("github_api_client.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(GitHubAPIError, "HTTP 403: Resource not accessible by integration"):
                graphql("query { viewer { login } }", {})

    def test_graphql_cli_failure_redacts_token_like_values(self):
        failed = SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="HTTP 401 token=ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        )
        with use_github_api_client(CliGitHubApiClient()), patch("github_api_client.subprocess.run", return_value=failed):
            with self.assertRaises(GitHubAPIError) as raised:
                graphql("query { viewer { login } }", {})
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz0123456789", str(raised.exception))
        self.assertIn("[REDACTED]", str(raised.exception))

    def test_rest_pull_request_creation_validates_requested_head_and_base(self):
        response = {
            "number": 343,
            "html_url": "https://github.com/example/project/pull/343",
            "head": {"ref": "chore/issue-1"},
            "base": {"ref": "main"},
        }
        with use_github_api_client(CliGitHubApiClient()), patch("github_api_client.subprocess.run", return_value=SimpleNamespace(
            returncode=0, stdout=__import__("json").dumps(response), stderr=""
        )) as mocked:
            result = create_pull_request_rest(
                "example/project",
                title="Template update",
                body="Review the update",
                head="chore/issue-1",
                base="main",
            )
        self.assertEqual(result["number"], 343)
        self.assertEqual(mocked.call_args.args[0][:5], [
            "gh", "api", "repos/example/project/pulls", "--method", "POST"
        ])
        self.assertIn('"head":"chore/issue-1"', mocked.call_args.kwargs["input"])

    def test_rest_pull_request_creation_rejects_mismatched_response(self):
        response = {
            "number": 343,
            "html_url": "https://github.com/example/project/pull/343",
            "head": {"ref": "unexpected"},
            "base": {"ref": "main"},
        }
        with use_github_api_client(CliGitHubApiClient()), patch("github_api_client.subprocess.run", return_value=SimpleNamespace(
            returncode=0, stdout=__import__("json").dumps(response), stderr=""
        )):
            with self.assertRaisesRegex(GitHubAPIError, "did not match the requested head/base"):
                create_pull_request_rest(
                    "example/project",
                    title="Template update",
                    body="Review the update",
                    head="expected",
                    base="main",
                )

    def test_rest_pull_request_creation_surfaces_github_rejection(self):
        failed = SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="HTTP 422: Validation Failed",
        )
        with use_github_api_client(CliGitHubApiClient()), patch("github_api_client.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(GitHubAPIError, "HTTP 422: Validation Failed"):
                create_pull_request_rest(
                    "example/project",
                    title="Template update",
                    body="Review the update",
                    head="feature",
                    base="main",
                )


    def test_injected_client_handles_graphql_and_rest_without_cli(self):
        class FakeClient:
            def __init__(self):
                self.calls = []

            def graphql(self, query, variables):
                self.calls.append(("graphql", query, variables))
                return {"viewer": {"login": "fake"}}

            def rest(self, method, endpoint, payload=None):
                self.calls.append(("rest", method, endpoint, payload))
                return {"ok": True}

        client = FakeClient()
        with use_github_api_client(client):
            self.assertEqual(graphql("query { viewer { login } }", {}), {"viewer": {"login": "fake"}})
            self.assertEqual(api("POST", "repos/example/project/git/blobs", {"content": "eA=="}), {"ok": True})
        self.assertEqual([call[0] for call in client.calls], ["graphql", "rest"])

    def test_destination_client_requires_github_token(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "GITHUB_TOKEN or GH_TOKEN is required"):
                current_github_api_client()

    def test_destination_client_falls_back_to_legacy_gh_token(self):
        with patch.dict("os.environ", {"GH_TOKEN": "legacy-workflow-token"}, clear=True):
            client = current_github_api_client()
        self.assertIsInstance(client, GitHubTokenApiClient)
        self.assertEqual(client.token, "legacy-workflow-token")

    def test_destination_client_prefers_github_token_over_legacy_gh_token(self):
        with patch.dict(
            "os.environ",
            {"GITHUB_TOKEN": "current-workflow-token", "GH_TOKEN": "legacy-workflow-token"},
            clear=True,
        ):
            client = current_github_api_client()
        self.assertEqual(client.token, "current-workflow-token")

    def test_destination_client_uses_github_token_and_bounded_graphql_transport(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"data":{"viewer":{"login":"workflow"}}}'
        with patch.dict("os.environ", {"GITHUB_TOKEN": "ghp_abcdefghijklmnopqrstuvwxyz0123456789"}):
            with patch("github_api_client.urlopen", return_value=response) as mocked:
                client = current_github_api_client()
                self.assertIsInstance(client, GitHubTokenApiClient)
                self.assertEqual(client.graphql("query { viewer { login } }", {}), {"viewer": {"login": "workflow"}})
        request = mocked.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/graphql")
        self.assertEqual(request.get_header("Authorization"), "Bearer ghp_abcdefghijklmnopqrstuvwxyz0123456789")

    def test_destination_client_http_integration_uses_real_http_stack(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                self.server.requests.append((self.path, self.headers.get("Authorization"), payload))
                response = (
                    {"data": {"viewer": {"login": "workflow"}}}
                    if self.path == "/graphql"
                    else {"sha": "a" * 40}
                )
                body = json.dumps(response).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.requests = []
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            client = GitHubTokenApiClient("integration-token")
            client.API_ROOT = f"http://127.0.0.1:{server.server_port}"
            self.assertEqual(
                client.graphql("query { viewer { login } }", {}),
                {"viewer": {"login": "workflow"}},
            )
            self.assertEqual(
                client.rest("POST", "repos/example/project/git/blobs", {"content": "dGVzdA==", "encoding": "base64"}),
                {"sha": "a" * 40},
            )
            self.assertEqual(
                server.requests,
                [
                    ("/graphql", "Bearer integration-token", {"query": "query { viewer { login } }", "variables": {}}),
                    ("/repos/example/project/git/blobs", "Bearer integration-token", {"content": "dGVzdA==", "encoding": "base64"}),
                ],
            )
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

    def test_main_requires_explicit_cli_selection_for_local_maintainer(self):
        cli_client = CliGitHubApiClient()
        with (
            patch("template_update.CliGitHubApiClient", return_value=cli_client),
            patch("template_update.create_update_pr", return_value={"status": "NOOP"}) as update,
            redirect_stdout(StringIO()),
        ):
            result = template_update_main([
                "--target-repository", "example/project",
                "--source-sha", "a" * 40,
                "--client", "cli",
            ])
        self.assertEqual(result, 0)
        update.assert_called_once()

    def test_destination_client_rejects_unreviewed_routes(self):
        client = GitHubTokenApiClient("test-token")
        with self.assertRaisesRegex(ValueError, "permits only reviewed"):
            client.rest("DELETE", "repos/example/project/git/refs/heads/main")
        with self.assertRaisesRegex(ValueError, "permits only reviewed"):
            client.rest("GET", "repos/example/project/issues")

    def test_destination_client_redacts_token_and_preserves_http_status(self):
        from urllib.error import HTTPError
        token = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
        failure = HTTPError(
            "https://api.github.com/graphql", 401, "Unauthorized", {},
            __import__("io").BytesIO(json.dumps({"message": f"token={token}"}).encode()),
        )
        with patch("github_api_client.urlopen", side_effect=failure):
            with use_github_api_client(GitHubTokenApiClient(token)):
                with self.assertRaises(GitHubAPIError) as raised:
                    graphql("query { viewer { login } }", {})
        self.assertEqual(raised.exception.status_code, 401)
        self.assertNotIn(token, str(raised.exception))
        self.assertNotIn('{"message"', str(raised.exception))
        self.assertIn("[REDACTED]", str(raised.exception))

    def test_destination_client_preserves_all_supported_http_status_codes(self):
        from urllib.error import HTTPError
        for status_code in (401, 403, 404, 409, 422, 429):
            with self.subTest(status_code=status_code):
                failure = HTTPError(
                    "https://api.github.com/repos/example/project/git/refs",
                    status_code, "Rejected", {},
                    __import__("io").BytesIO(b'{"message":"Invalid request"}'),
                )
                with patch("github_api_client.urlopen", side_effect=failure):
                    with use_github_api_client(GitHubTokenApiClient("test-token")):
                        with self.assertRaises(GitHubAPIError) as raised:
                            api("POST", "repos/example/project/git/refs", {"ref": "refs/heads/test"})
                self.assertEqual(raised.exception.status_code, status_code)
                self.assertNotIn('{"message"', str(raised.exception))
                self.assertIn(f"HTTP {status_code}", str(raised.exception))

    def test_clean_managed_file_is_replaced_and_manifest_baseline_advances(self):
        result = self.plan()
        self.assertEqual(result["status"], "READY")
        self.assertEqual(len(result["operations"]), 1)
        operation = result["operations"][0]
        self.assertEqual(operation["action"], "replace")
        self.assertEqual(operation["content"], self.new)
        updated = result["updated_manifest"]
        self.assertEqual(updated["desired_state"]["managed_paths"][self.path]["sha256"], digest(self.new))
        self.assertEqual(updated["desired_state"]["managed_paths"]["README.md"]["owner"], "repository-owned")
        self.assertEqual(updated["desired_state"]["managed_paths"]["scripts/owner-policy.sh"]["owner"], "owner-managed")
        self.assertEqual(updated["applied_state"]["status"], "APPLIED")
        self.assertEqual(updated["applied_state"]["source_repository"], self.common["source_repository"])
        self.assertEqual(updated["applied_state"]["source_commit"], self.common["source_commit"])
        self.assertEqual(updated["applied_state"]["destination_base_sha"], self.common["target_base_sha"])

    def test_already_current_file_is_noop(self):
        destination = copy.deepcopy(self.destination)
        destination["desired_state"]["managed_paths"][self.path]["sha256"] = digest(self.new)
        destination["applied_state"].update({
            "source_repository": self.common["source_repository"],
            "source_commit": self.common["source_commit"],
            "destination_base_sha": self.common["target_base_sha"],
        })
        result = plan_update(
            destination, self.source, {self.path: self.new}, {self.path: self.new},
            {self.path: "100644"}, {self.path: "100644"}, **self.common,
        )
        self.assertEqual(result["status"], "NOOP")
        self.assertEqual(result["operations"], [])

    def test_agent_policy_preservation_verification_reports_valid_customization(self):
        source_policy = b'{"schema_version":1,"trusted_actor_ids":[],"enabled_task_types":["inspect","test","build"]}\n'
        destination_policy = b'{"schema_version":1,"trusted_actor_ids":[6056661],"enabled_task_types":["inspect","test","build"]}\n'
        result = agent_policy_preservation_verification(
            ".github/agent-policy.json", digest(source_policy), destination_policy, "100644", None,
        )
        self.assertEqual(result["status"], "PRESERVED_CUSTOMIZATION")
        self.assertEqual(result["actual_sha256"], digest(destination_policy))
        self.assertEqual(result["planned_sha256"], digest(destination_policy))
        self.assertIsNone(agent_policy_preservation_verification(
            ".github/agent-policy.json", digest(source_policy), destination_policy, "100644", {"path": ".github/agent-policy.json"},
        ))
        self.assertIsNone(agent_policy_preservation_verification(
            ".github/agent-policy.json", digest(source_policy), destination_policy, "120000", None,
        ))

    def test_target_trusted_actor_allowlist_is_preserved_and_update_is_idempotent(self):
        path = ".github/agent-policy.json"
        source_policy = b'{\n  "schema_version": 1,\n  "trusted_actor_ids": [],\n  "enabled_task_types": ["inspect", "test", "build"]\n}\n'
        destination_policy = b'{\n  "schema_version": 1,\n  "trusted_actor_ids": [6056661],\n  "enabled_task_types": ["inspect", "test", "build"]\n}\n'
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"][path] = {
            "owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_policy)
        }
        destination = copy.deepcopy(self.destination)
        destination["desired_state"]["managed_paths"][path] = {
            "owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_policy)
        }
        files = {self.path: self.old, path: destination_policy}
        source_files = {self.path: self.new, path: source_policy}
        result = plan_update(
            destination, source, files, source_files,
            {self.path: "100644", path: "100644"},
            {self.path: "100644", path: "100644"},
            **self.common,
        )
        self.assertEqual(result["status"], "READY", result)
        self.assertFalse(any(item["path"] == path for item in result["operations"]))
        self.assertEqual(
            result["updated_manifest"]["desired_state"]["managed_paths"][path]["sha256"],
            digest(destination_policy),
        )
        second = plan_update(
            result["updated_manifest"], source,
            {self.path: self.new, path: destination_policy}, source_files,
            {self.path: "100644", path: "100644"},
            {self.path: "100644", path: "100644"},
            **self.common,
        )
        self.assertEqual(second["status"], "NOOP")
        self.assertEqual(second["operations"], [])

    def test_unrelated_agent_policy_drift_remains_blocked(self):
        path = ".github/agent-policy.json"
        source_policy = b'{\n  "schema_version": 1,\n  "trusted_actor_ids": [],\n  "enabled_task_types": ["inspect", "test", "build"]\n}\n'
        drifted_policy = b'{\n  "schema_version": 1,\n  "trusted_actor_ids": [6056661],\n  "enabled_task_types": ["inspect", "shell"]\n}\n'
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"][path] = {
            "owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_policy)
        }
        destination = copy.deepcopy(self.destination)
        destination["desired_state"]["managed_paths"][path] = {
            "owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_policy)
        }
        result = plan_update(
            destination, source, {self.path: self.old, path: drifted_policy},
            {self.path: self.new, path: source_policy},
            {self.path: "100644", path: "100644"},
            {self.path: "100644", path: "100644"},
            **self.common,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn({"path": path, "reason": "MANAGED_PATH_DRIFT"}, result["conflicts"])

    def test_local_drift_blocks_the_entire_update(self):
        result = self.plan(destination_files={self.path: b"local edit\n"})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["conflicts"], [{"path": self.path, "reason": "MANAGED_PATH_DRIFT"}])

    def test_declared_legacy_workflow_reconciliation_merges_disjoint_changes_and_is_idempotent(self):
        path = ".github/workflows/agent-task.yml"
        base = b"line-a\nline-b\nline-c\n"
        source_content = b"line-a\nsource-addition\nline-b\nline-c\n"
        destination_content = b"line-a\nline-b\ndestination-addition\nline-c\n"
        rule = {
            "version": 1,
            "migration_id": "legacy-agent-workflow-v1",
            "base_sha256": digest(base),
            "base_source_path": "migration-bases/legacy-agent-workflow-v1.yml",
        }
        source = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {
                path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_content)}
            }},
        }
        destination = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {
                path: {
                    "owner": "bootstrap-managed",
                    "source_path": path,
                    "sha256": digest(base),
                    "reconciliation": rule,
                }
            }},
            "applied_state": {"status": "NOT_RECORDED", "operations": []},
        }
        result = plan_update(
            destination, source,
            {path: destination_content}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            reconciliation_bases={path: base}, **self.common,
        )
        self.assertEqual(result["status"], "READY", result)
        expected = b"line-a\nsource-addition\nline-b\ndestination-addition\nline-c\n"
        self.assertEqual(result["operations"][0]["content"], expected)
        self.assertEqual(result["reconciliation_evidence"][0]["migration_id"], "legacy-agent-workflow-v1")
        self.assertTrue(result["reconciliation_evidence"][0]["preserved_destination_changes"])
        self.assertEqual(
            result["updated_manifest"]["desired_state"]["managed_paths"][path]["reconciliation"],
            rule,
        )

        repeated = plan_update(
            result["updated_manifest"], source,
            {path: expected}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            reconciliation_bases={path: base}, **self.common,
        )
        self.assertEqual(repeated["status"], "NOOP", repeated)
        self.assertEqual(repeated["operations"], [])

    def test_declared_reconciliation_blocks_overlapping_edits(self):
        path = ".github/workflows/agent-task.yml"
        base = b"line-a\nline-b\n"
        source_content = b"line-a\nsource-change\n"
        destination_content = b"line-a\ndestination-change\n"
        rule = {
            "version": 1,
            "migration_id": "legacy-agent-workflow-v1",
            "base_sha256": digest(base),
            "base_source_path": "migration-bases/legacy-agent-workflow-v1.yml",
        }
        source = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_content)}
        }}}
        destination = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(base), "reconciliation": rule}
        }}}
        result = plan_update(
            destination, source,
            {path: destination_content}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            reconciliation_bases={path: base}, **self.common,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["operations"], [])
        self.assertEqual(result["conflicts"][0]["reconciliation_reason"], "THREE_WAY_CONFLICT")

    def test_declared_reconciliation_rejects_missing_or_mismatched_base(self):
        path = ".github/workflows/agent-task.yml"
        base = b"verified base\n"
        source_content = b"new source\n"
        destination_content = b"local destination\n"
        rule = {
            "version": 1,
            "migration_id": "legacy-agent-workflow-v1",
            "base_sha256": digest(b"another base\n"),
            "base_source_path": "migration-bases/legacy-agent-workflow-v1.yml",
        }
        source = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(source_content)}
        }}}
        destination = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(base), "reconciliation": rule}
        }}}
        mismatch = plan_update(
            destination, source,
            {path: destination_content}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            reconciliation_bases={path: base}, **self.common,
        )
        self.assertEqual(mismatch["status"], "BLOCKED")
        self.assertEqual(mismatch["operations"], [])
        self.assertEqual(mismatch["conflicts"][0]["reconciliation_reason"], "INVALID_RECONCILIATION_RULE")

        missing = plan_update(
            destination, source,
            {path: destination_content}, {path: source_content},
            {path: "100644"}, {path: "100644"},
            reconciliation_bases={}, **self.common,
        )
        self.assertEqual(missing["status"], "BLOCKED")
        self.assertEqual(missing["operations"], [])
        self.assertEqual(missing["conflicts"][0]["reconciliation_reason"], "RECONCILIATION_BASE_MISSING")

    def test_repository_owned_and_owner_managed_paths_are_never_replaced(self):
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"]["README.md"] = {
            "owner": "bootstrap-managed", "source_path": "README.md", "sha256": digest(b"upstream")
        }
        destination = copy.deepcopy(self.destination)
        destination["desired_state"]["managed_paths"]["README.md"] = {"owner": "repository-owned"}
        destination["desired_state"]["managed_paths"]["scripts/owner-policy.sh"] = {"owner": "owner-managed"}
        destination["desired_state"]["managed_paths"][".github/agent-gateway.json"] = {"owner": "externally-managed"}
        destination["desired_state"]["managed_paths"][".github/agent-gateway-skill.json"] = {"owner": "externally-managed"}
        source["desired_state"]["managed_paths"][".github/agent-gateway.json"] = {"owner": "externally-managed"}
        source["desired_state"]["managed_paths"][".github/agent-gateway-skill.json"] = {"owner": "externally-managed"}
        source["desired_state"]["managed_paths"]["scripts/owner-policy.sh"] = {
            "owner": "bootstrap-managed", "source_path": "scripts/owner-policy.sh", "sha256": digest(b"upstream policy")
        }
        result = plan_update(
            destination, source,
            {self.path: self.old, "README.md": b"local readme", "scripts/owner-policy.sh": b"local policy", ".github/agent-gateway.json": b"consumer gateway config", ".github/agent-gateway-skill.json": b"consumer skill lock"},
            {self.path: self.new, "README.md": b"upstream", "scripts/owner-policy.sh": b"upstream policy", ".github/agent-gateway.json": b"bootstrap must not replace", ".github/agent-gateway-skill.json": b"bootstrap must not replace lock"},
            {self.path: "100644", "README.md": "100644", "scripts/owner-policy.sh": "100644", ".github/agent-gateway.json": "100644", ".github/agent-gateway-skill.json": "100644"},
            {self.path: "100644", "README.md": "100644", "scripts/owner-policy.sh": "100644"},
            **self.common,
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual([item["path"] for item in result["operations"]], [self.path])
        self.assertEqual(result["updated_manifest"]["desired_state"]["managed_paths"]["README.md"], {"owner": "repository-owned"})
        self.assertEqual(result["updated_manifest"]["desired_state"]["managed_paths"]["scripts/owner-policy.sh"], {"owner": "owner-managed"})
        self.assertEqual(result["updated_manifest"]["desired_state"]["managed_paths"][".github/agent-gateway.json"], {"owner": "externally-managed"})
        self.assertEqual(result["updated_manifest"]["desired_state"]["managed_paths"][".github/agent-gateway-skill.json"], {"owner": "externally-managed"})

    def test_new_managed_file_is_created_only_when_destination_path_is_absent(self):
        source = copy.deepcopy(self.source)
        new_path = ".github/agent-tasks/new.sh"
        source["desired_state"]["managed_paths"][new_path] = {
            "owner": "bootstrap-managed", "source_path": new_path, "sha256": digest(b"new file")
        }
        result = plan_update(
            self.destination, source, {self.path: self.old},
            {self.path: self.new, new_path: b"new file"},
            {self.path: "100644"},
            {self.path: "100644", new_path: "100755"},
            **self.common,
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual({item["action"] for item in result["operations"]}, {"replace", "create"})
        self.assertEqual(result["updated_manifest"]["desired_state"]["managed_paths"][new_path]["sha256"], digest(b"new file"))

    def test_untracked_existing_path_is_a_conflict_not_an_overwrite(self):
        source = copy.deepcopy(self.source)
        new_path = ".github/agent-tasks/new.sh"
        source["desired_state"]["managed_paths"][new_path] = {
            "owner": "bootstrap-managed", "source_path": new_path, "sha256": digest(b"upstream")
        }
        result = plan_update(
            self.destination, source,
            {self.path: self.old, new_path: b"owner file"},
            {self.path: self.new, new_path: b"upstream"},
            {self.path: "100644", new_path: "100644"},
            {self.path: "100644", new_path: "100644"},
            **self.common,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn({"path": new_path, "reason": "UNTRACKED_DESTINATION_PATH"}, result["conflicts"])

    def test_removed_source_managed_path_fails_closed_instead_of_deleting(self):
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"] = {}
        result = plan_update(
            copy.deepcopy(self.destination), source, {self.path: self.old}, {},
            {self.path: "100644"}, {}, **self.common,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn({"path": self.path, "reason": "SOURCE_OWNERSHIP_RETIRED"}, result["conflicts"])

    def test_unsafe_source_path_is_rejected(self):
        source = copy.deepcopy(self.source)
        source["desired_state"]["managed_paths"]["../escape"] = {
            "owner": "bootstrap-managed", "source_path": "../escape", "sha256": digest(b"unsafe")
        }
        result = plan_update(
            self.destination, source, {self.path: self.old},
            {self.path: self.new, "../escape": b"unsafe"},
            {self.path: "100644"}, {self.path: "100644", "../escape": "100644"},
            **self.common,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn({"path": "../escape", "reason": "UNSAFE_SOURCE_PATH"}, result["conflicts"])

    def test_malformed_source_sha_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "full lowercase 40-character"):
            plan_update(
                self.destination, self.source, {self.path: self.old}, {self.path: self.new},
                {self.path: "100644"}, {self.path: "100644"},
                source_repository=self.common["source_repository"],
                source_commit="not-a-sha",
                target_base_sha=self.common["target_base_sha"],
            )

    def test_older_destination_component_pin_is_valid_input_for_upgrade(self):
        older = copy.deepcopy(MANIFEST)
        older["gateway"]["commit"] = "615e6e0984dedf5e53482ea3496f52fda0089c64"
        older["gateway"]["skill_version"] = "0.1.0-dev.10"
        older["desired_state"]["components"]["github-agent-gateway"]["commit"] = "615e6e0984dedf5e53482ea3496f52fda0089c64"
        older["desired_state"]["components"]["github-agent-gateway"]["version"] = "0.1.0-dev.10"
        validate_contract(
            older, MANIFEST_SCHEMA, MATRIX, MATRIX_SCHEMA, older["repository"],
            check_component_compatibility=False,
        )
        with self.assertRaisesRegex(ValueError, "component compatibility contract invalid"):
            validate_contract(older, MANIFEST_SCHEMA, MATRIX, MATRIX_SCHEMA, older["repository"])

    def test_component_merge_upgrades_gateway_pin_and_preserves_destination_only_components(self):
        destination = copy.deepcopy(MANIFEST)
        source = copy.deepcopy(MANIFEST)
        destination["desired_state"]["components"]["github-agent-gateway"]["version"] = "0.1.0-dev.7"
        destination["desired_state"]["components"]["github-agent-gateway"]["commit"] = "7" * 40
        destination["desired_state"]["components"]["consumer-extension"] = {
            "repository": "example/extension", "version": "1.2.3",
            "channel": "stable", "commit": "8" * 40,
        }
        applied_source = "9" * 40
        updated = merge_source_components(destination, source, source_commit=applied_source)
        gateway = updated["desired_state"]["components"]["github-agent-gateway"]
        self.assertEqual(
            updated["desired_state"]["components"]["github-repository-bootstrap"]["commit"],
            source["desired_state"]["components"]["github-repository-bootstrap"]["commit"],
        )
        self.assertNotEqual(
            updated["desired_state"]["components"]["github-repository-bootstrap"]["commit"],
            applied_source,
        )
        self.assertEqual(updated["applied_state"], destination["applied_state"])
        self.assertEqual(gateway, source["desired_state"]["components"]["github-agent-gateway"])
        self.assertEqual(
            updated["desired_state"]["components"]["consumer-extension"],
            destination["desired_state"]["components"]["consumer-extension"],
        )
        self.assertEqual(
            destination["desired_state"]["components"]["github-agent-gateway"]["version"],
            "0.1.0-dev.7",
        )

    def test_component_merge_backfills_admin_contract_without_source_observations(self):
        destination = copy.deepcopy(MANIFEST)
        destination.pop("repository_administration")
        source = copy.deepcopy(MANIFEST)
        source_admin = source["repository_administration"]
        source_admin["observed"]["status"] = "OBSERVED"
        source_admin["observed"]["observed_at"] = "2026-12-17T00:00:00Z"
        source_admin["observed"]["settings"]["allow_auto_merge"] = True
        source_admin["reconciliation"]["status"] = "APPLIED_VERIFIED"
        source_admin["reconciliation"]["request_id"] = "source-repository-request"

        updated = merge_source_components(destination, source, source_commit=source["desired_state"]["components"]["github-repository-bootstrap"]["commit"])
        admin = updated["repository_administration"]
        self.assertEqual(admin["desired"], source_admin["desired"])
        self.assertEqual(admin["observed"]["status"], "NOT_OBSERVED")
        self.assertIsNone(admin["observed"]["observed_at"])
        self.assertEqual(
            admin["observed"]["settings"],
            {
                "allow_auto_merge": None,
                "delete_branch_on_merge": None,
                "allow_merge_commit": None,
                "allow_rebase_merge": None,
                "allow_squash_merge": None,
            },
        )
        self.assertEqual(admin["observed"]["rulesets"], "UNVERIFIED")
        self.assertEqual(admin["reconciliation"]["status"], "NOT_REQUESTED")
        self.assertEqual(admin["reconciliation"]["gateway_operation"], "NOT_APPLICABLE")
        self.assertIsNone(admin["reconciliation"]["request_id"])
        self.assertEqual(admin["reconciliation"]["readback"], "NOT_ATTEMPTED")

    def test_component_merge_preserves_destination_admin_observation_and_evidence(self):
        destination = copy.deepcopy(MANIFEST)
        destination_admin = destination["repository_administration"]
        destination_admin["desired"]["delete_branch_on_merge"] = False
        destination_admin["observed"]["status"] = "OBSERVED"
        destination_admin["observed"]["observed_at"] = "2026-12-17T01:02:03Z"
        destination_admin["observed"]["settings"]["allow_auto_merge"] = True
        destination_admin["reconciliation"]["status"] = "APPLIED_VERIFIED"
        destination_admin["reconciliation"]["request_id"] = "target-request"
        expected = copy.deepcopy(destination_admin)
        source = copy.deepcopy(MANIFEST)
        source["repository_administration"]["observed"]["settings"]["allow_auto_merge"] = False
        source["repository_administration"]["reconciliation"]["request_id"] = "source-request"

        updated = merge_source_components(destination, source, source_commit=source["desired_state"]["components"]["github-repository-bootstrap"]["commit"])
        self.assertEqual(updated["repository_administration"], expected)
        self.assertIs(updated["repository_administration"]["desired"]["delete_branch_on_merge"], False)

    def test_component_merge_preserves_explicit_false_branch_deletion_policy(self):
        destination = copy.deepcopy(MANIFEST)
        destination["repository_administration"]["desired"]["delete_branch_on_merge"] = False
        source = copy.deepcopy(MANIFEST)
        source["repository_administration"]["desired"]["delete_branch_on_merge"] = True

        updated = merge_source_components(
            destination,
            source,
            source_commit=source["desired_state"]["components"]["github-repository-bootstrap"]["commit"],
        )

        self.assertIs(updated["repository_administration"]["desired"]["delete_branch_on_merge"], False)
        self.assertEqual(
            updated["repository_administration"]["desired"],
            destination["repository_administration"]["desired"],
        )

    def make_gateway_child_validation(self, manifest):
        source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "repository_id": 1485549376,
            "visibility": "public",
            "app_id": 6081322,
            "version": "0.1.0",
        }
        qualification = {
            "qualified": True,
            "status": "GATEWAY_INSTANCE_QUALIFIED",
            "gateway": {
                "repository": source["repository"],
                "repository_id": source["repository_id"],
                "visibility": source["visibility"],
                "ref": source["commit"],
                "skill_version": source["version"],
            },
            "target": {
                "repository": manifest["repository"],
                "repository_id": 1459775151,
                "visibility": "public",
            },
            "installation": {
                "verified": True,
                "app_id": source["app_id"],
                "installation_id": 189590100,
                "permissions": {"actions": "write", "contents": "read", "metadata": "read"},
            },
            "attestation": {"digest": {"algorithm": "sha256", "value": "f" * 64}},
        }
        paths = (
            ".github/agent-gateway.json",
            ".github/agent-gateway-skill.json",
            ".github/agent-capabilities.md",
        )
        return {
            "status": "READY",
            "source": source,
            "qualification": qualification,
            "files": [
                {"path": path, "owner": "externally-managed", "after_sha256": digest((ROOT / path).read_bytes())}
                for index, path in enumerate(paths, start=1)
            ],
        }

    def test_gateway_child_manifest_preserves_stronger_task_v1_qualification_and_attestation(self):
        manifest = copy.deepcopy(MANIFEST)
        manifest["repository"] = "mojtaba-arvin/agent-native"
        manifest["gateway"] = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "72b81a9ec8310aa73dbd326dd56f411b64bac384",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "skill_version": "0.1.0-rc.5",
            "enabled_task_types": ["inspect", "test", "build"],
            "workflow_source": ".github/workflows/agent-task.yml",
            "initialization_protocol": "gateway-request:v1",
            "child_bundle": {"qualification_attestation_sha256": "a" * 64},
        }
        verification = manifest.setdefault("verification", {})
        evidence = verification.setdefault("evidence", {})
        evidence["gateway_instance_qualification"] = {
            "status": "GATEWAY_INSTANCE_QUALIFIED",
            "gateway_ref": "72b81a9ec8310aa73dbd326dd56f411b64bac384",
            "gateway_skill_version": "0.1.0-rc.5",
            "target_repository_id": 1459775151,
            "installation_id": 189590100,
            "app_id": 6081322,
            "permissions": {"actions": "write", "contents": "read", "metadata": "read"},
            "qualification_request_id": "previous-qualification",
        }
        evidence["gateway_task_v1"] = {
            "status": "VERIFIED",
            "end_to_end_gateway_status": "VERIFIED",
            "tasks": [{"execution": "VERIFIED"} for _ in range(3)],
        }
        old_qualification = copy.deepcopy(evidence["gateway_instance_qualification"])
        old_task_evidence = copy.deepcopy(evidence["gateway_task_v1"])
        validation = self.make_gateway_child_validation(manifest)
        validation["qualification"]["installation"]["permissions"] = {
            "contents": "read", "metadata": "read"
        }

        updated = update_gateway_child_manifest(manifest, validation)

        gateway = updated["gateway"]
        self.assertEqual(gateway["commit"], validation["source"]["commit"])
        self.assertEqual(gateway["skill_version"], validation["source"]["version"])
        self.assertEqual(gateway["child_bundle"]["status"], "INSTALLED_QUALIFIED")
        self.assertEqual(gateway["child_bundle"]["source_commit"], validation["source"]["commit"])
        self.assertEqual(gateway["child_bundle"]["skill_version"], validation["source"]["version"])
        self.assertEqual(gateway["child_bundle"]["qualification_attestation_sha256"], "a" * 64)
        self.assertEqual(
            gateway["child_bundle"]["files"],
            {item["path"]: item["after_sha256"] for item in validation["files"]},
        )
        for item in validation["files"]:
            path = item["path"]
            self.assertEqual(updated["desired_state"]["managed_paths"][path]["owner"], "externally-managed")
            self.assertEqual(updated["desired_state"]["managed_paths"][path]["sha256"], item["after_sha256"])
        evidence = updated["verification"]["evidence"]
        self.assertEqual(evidence["gateway_instance_qualification"], old_qualification)
        self.assertEqual(
            evidence["gateway_child_read_only_qualification"]["attestation_sha256"],
            "f" * 64,
        )
        self.assertEqual(evidence["gateway_child_read_only_qualification"]["permissions"], {
            "contents": "read", "metadata": "read"
        })
        self.assertEqual(evidence["gateway_task_v1"], old_task_evidence)
        self.assertEqual(gateway["enabled_task_types"], manifest["gateway"]["enabled_task_types"])

    def test_rc5_to_rc7_adopter_transition_preserves_policy_and_refreshes_child_digests(self):
        source_manifest = copy.deepcopy(MANIFEST)
        destination = copy.deepcopy(MANIFEST)
        destination["repository"] = "mojtaba-arvin/agent-native"
        destination["default_branch"] = "main"
        destination["desired_state"]["components"]["github-repository-bootstrap"] = {
            "repository": "mojtaba-arvin/github-repository-bootstrap",
            "version": "0.1.0-dev.38",
            "commit": "6365e6090bc072d291e34fc4259aee15bfef34d1",
        }
        destination["desired_state"]["components"]["github-agent-gateway"] = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "version": "0.1.0-rc.5",
            "commit": "72b81a9ec8310aa73dbd326dd56f411b64bac384",
        }
        destination["desired_state"]["components"]["consumer-extension"] = {
            "repository": "example/consumer-extension",
            "version": "1.2.3",
            "channel": "stable",
            "commit": "8" * 40,
        }
        destination["gateway"] = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "72b81a9ec8310aa73dbd326dd56f411b64bac384",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "skill_version": "0.1.0-rc.5",
            "enabled_task_types": ["inspect", "test", "build"],
            "workflow_source": ".github/workflows/agent-task.yml",
            "initialization_protocol": "gateway-request:v1",
            "child_bundle": {
                "status": "INSTALLED_QUALIFIED",
                "source_commit": "72b81a9ec8310aa73dbd326dd56f411b64bac384",
                "skill_version": "0.1.0-rc.5",
                "files": {
                    ".github/agent-gateway.json": "1" * 64,
                    ".github/agent-gateway-skill.json": "2" * 64,
                    ".github/agent-capabilities.md": "3" * 64,
                },
                "qualification_attestation_sha256": "a" * 64,
            },
        }
        evidence = destination.setdefault("verification", {}).setdefault("evidence", {})
        old_qualification = {
            "status": "GATEWAY_INSTANCE_QUALIFIED",
            "gateway_ref": "72b81a9ec8310aa73dbd326dd56f411b64bac384",
            "gateway_skill_version": "0.1.0-rc.5",
            "target_repository_id": 1459775151,
            "installation_id": 189590100,
            "app_id": 6081322,
            "permissions": {"actions": "write", "contents": "read", "metadata": "read"},
            "qualification_request_id": "previous-rc5-qualification",
        }
        evidence["gateway_instance_qualification"] = copy.deepcopy(old_qualification)
        evidence["gateway_task_v1"] = {
            "status": "VERIFIED",
            "end_to_end_gateway_status": "VERIFIED",
            "tasks": [{"execution": "VERIFIED"} for _ in range(3)],
        }

        validation = self.make_gateway_child_validation(destination)
        validation["qualification"]["installation"]["permissions"] = {
            "contents": "read", "metadata": "read"
        }

        self.assertTrue(gateway_child_update_required(source_manifest, destination))
        self.assertTrue(gateway_child_plan_enabled(source_manifest, destination, None))
        self.assertTrue(gateway_child_plan_enabled(source_manifest, destination, validation))

        updated = update_gateway_child_manifest(destination, validation)
        merged = merge_source_components(updated, source_manifest, source_commit=source_manifest["desired_state"]["components"]["github-repository-bootstrap"]["commit"])
        expected_files = {
            path: digest((ROOT / path).read_bytes())
            for path in (
                ".github/agent-gateway.json",
                ".github/agent-gateway-skill.json",
                ".github/agent-capabilities.md",
            )
        }

        self.assertEqual(merged["default_branch"], "main")
        self.assertEqual(merged["gateway"]["commit"], "86ae19a2c69c68d4b313d5480046d1590668b8ba")
        self.assertEqual(merged["gateway"]["skill_version"], "0.1.0")
        self.assertEqual(merged["gateway"]["child_bundle"]["source_commit"], "86ae19a2c69c68d4b313d5480046d1590668b8ba")
        self.assertEqual(merged["gateway"]["child_bundle"]["skill_version"], "0.1.0")
        self.assertEqual(merged["gateway"]["child_bundle"]["files"], expected_files)
        self.assertEqual(merged["gateway"]["child_bundle"]["qualification_attestation_sha256"], "a" * 64)
        self.assertEqual(merged["verification"]["evidence"]["gateway_instance_qualification"], old_qualification)
        self.assertEqual(
            merged["verification"]["evidence"]["gateway_child_read_only_qualification"]["attestation_sha256"],
            "f" * 64,
        )
        self.assertEqual(
            merged["verification"]["evidence"]["gateway_child_read_only_qualification"]["permissions"],
            {"contents": "read", "metadata": "read"},
        )
        self.assertEqual(
            merged["desired_state"]["components"]["github-agent-gateway"],
            source_manifest["desired_state"]["components"]["github-agent-gateway"],
        )
        self.assertEqual(
            merged["desired_state"]["components"]["github-repository-bootstrap"],
            source_manifest["desired_state"]["components"]["github-repository-bootstrap"],
        )
        self.assertEqual(
            merged["desired_state"]["components"]["consumer-extension"],
            destination["desired_state"]["components"]["consumer-extension"],
        )
        self.assertEqual(merged["gateway"]["enabled_task_types"], ["inspect", "test", "build"])

        source_policy = b'{"schema_version":1,"trusted_actor_ids":[],"enabled_task_types":["inspect","test","build"]}\n'
        destination_policy = b'{"schema_version":1,"trusted_actor_ids":[6056661],"enabled_task_types":["inspect","test","build"]}\n'
        policy = agent_policy_preservation_verification(
            ".github/agent-policy.json", digest(source_policy), destination_policy, "100644", None,
        )
        self.assertEqual(policy["status"], "PRESERVED_CUSTOMIZATION")
        self.assertEqual(json.loads(destination_policy)["trusted_actor_ids"], [6056661])

    def test_gateway_child_read_only_qualification_is_separate_when_no_persistent_qualification_exists(self):
        manifest = copy.deepcopy(MANIFEST)
        manifest["repository"] = "mojtaba-arvin/agent-native"
        manifest["gateway"] = {"enabled_task_types": ["inspect", "test", "build"]}
        validation = self.make_gateway_child_validation(manifest)
        validation["qualification"]["installation"]["permissions"] = {
            "contents": "read", "metadata": "read"
        }

        updated = update_gateway_child_manifest(manifest, validation)

        evidence = updated["verification"]["evidence"]
        self.assertNotIn("gateway_instance_qualification", evidence)
        self.assertEqual(
            evidence["gateway_child_read_only_qualification"]["attestation_sha256"],
            "f" * 64,
        )
        self.assertNotIn("qualification_attestation_sha256", updated["gateway"]["child_bundle"])
        self.assertEqual(updated["gateway"]["enabled_task_types"], ["inspect", "test", "build"])

    def test_gateway_child_manifest_replaces_persistent_qualification_only_with_full_write_grant(self):
        manifest = copy.deepcopy(MANIFEST)
        manifest["repository"] = "mojtaba-arvin/agent-native"
        manifest["gateway"] = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "commit": "4" * 40,
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "skill_version": "0.1.0-dev.19",
            "child_bundle": {"qualification_attestation_sha256": "a" * 64},
        }
        evidence = manifest.setdefault("verification", {}).setdefault("evidence", {})
        evidence["gateway_instance_qualification"] = {
            "status": "GATEWAY_INSTANCE_QUALIFIED",
            "gateway_ref": "4" * 40,
            "gateway_skill_version": "0.1.0-dev.19",
            "target_repository_id": 1459775151,
            "installation_id": 189590100,
            "app_id": 6081322,
            "permissions": {"actions": "write", "contents": "read", "metadata": "read"},
            "qualification_request_id": "previous-task-v1-qualification",
        }
        old_qualification = copy.deepcopy(evidence["gateway_instance_qualification"])
        validation = self.make_gateway_child_validation(manifest)
        full_write_permissions = {
            "actions": "write",
            "contents": "write",
            "issues": "write",
            "pull_requests": "write",
            "workflows": "write",
            "metadata": "read",
        }
        validation["qualification"]["installation"]["permissions"] = full_write_permissions

        updated = update_gateway_child_manifest(manifest, validation)

        current = updated["verification"]["evidence"]["gateway_instance_qualification"]
        self.assertEqual(current["permissions"], full_write_permissions)
        self.assertEqual(current["attestation_sha256"], "f" * 64)
        self.assertEqual(current["previous_qualification"], old_qualification)
        self.assertEqual(
            updated["gateway"]["child_bundle"]["qualification_attestation_sha256"],
            "f" * 64,
        )

    def test_source_manifest_and_component_matrix_must_agree_before_mutation(self):
        validate_contract(MANIFEST, MANIFEST_SCHEMA, MATRIX, MATRIX_SCHEMA, MANIFEST["repository"])
        invalid = copy.deepcopy(MANIFEST)
        invalid["desired_state"]["components"]["github-repository-bootstrap"]["commit"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "component compatibility contract invalid"):
            validate_contract(invalid, MANIFEST_SCHEMA, MATRIX, MATRIX_SCHEMA, MANIFEST["repository"])

    def test_unsupported_gateway_protocol_combination_fails_closed(self):
        invalid_matrix = copy.deepcopy(MATRIX)
        invalid_matrix["components"]["github-agent-gateway"]["contracts"]["request_protocol"] = "gateway-request:v2"
        with self.assertRaisesRegex(ValueError, "component compatibility contract invalid"):
            validate_contract(MANIFEST, MANIFEST_SCHEMA, invalid_matrix, MATRIX_SCHEMA, MANIFEST["repository"])

    def test_wrong_repository_identity_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "repository identity"):
            validate_contract(MANIFEST, MANIFEST_SCHEMA, MATRIX, MATRIX_SCHEMA, "other/repository")

    def test_moving_refs_are_rejected_before_github_api_access(self):
        with patch("template_update.graphql") as mocked:
            with self.assertRaisesRegex(ValueError, "immutable full commit SHA"):
                resolve_commit("owner/repository", "main")
            mocked.assert_not_called()

    def test_updater_uses_graphql_for_reads_and_limits_rest_to_git_database_writes(self):
        template_source = (ROOT / "scripts/github-repository-bootstrap/template_update.py").read_text(encoding="utf-8")
        access_source = (ROOT / "scripts/github-repository-bootstrap/repository_access.py").read_text(encoding="utf-8")
        source = template_source + "\n" + access_source
        self.assertIn("current_github_api_client().graphql(query, variables)", access_source)
        self.assertIn('target_meta.get("isDisabled")', template_source)
        self.assertNotIn('["gh", "auth", "status"]', source)
        client_source = (ROOT / "scripts/github-repository-bootstrap/github_api_client.py").read_text(encoding="utf-8")
        self.assertIn("class GitHubApiClient(Protocol)", client_source)
        self.assertIn("class CliGitHubApiClient", client_source)
        self.assertIn("class GitHubTokenApiClient", client_source)
        self.assertIn("GITHUB_TOKEN", client_source)
        self.assertIn("def use_github_api_client", client_source)
        self.assertIn('f"repos/{repository}/pulls"', source)
        self.assertIn("create_pull_request_rest(", source)
        self.assertNotIn("mutation($input:CreatePullRequestInput!", source)
        self.assertNotIn('api("GET"', source)
        self.assertIn("REST fallback is restricted to Git Database writes", source)
        self.assertIn("isDisabled", source)
        self.assertIn('target_meta.get("isDisabled")', source)
        self.assertIn("tree_map requires an explicit bounded set of paths", source)

    def test_tree_map_normalizes_graphql_integer_modes_and_enum_types(self):
        graphql_entries = [
            [
                {"name": "AGENTS.md", "mode": 33188, "type": "BLOB", "oid": "b" * 40},
                {"name": "nested", "mode": 16384, "type": "TREE", "oid": "c" * 40},
            ],
            [
                {"name": "file.txt", "mode": 33261, "type": "BLOB", "oid": "d" * 40},
            ],
        ]
        with (
            patch("repository_access.graphql_commit", return_value={"tree": {"oid": "a" * 40}}),
            patch("repository_access.graphql_tree_entries", side_effect=graphql_entries),
        ):
            _, entries = tree_map(
                "owner/repository", "e" * 40, {"AGENTS.md", "nested/file.txt"}
            )

        self.assertEqual(entries["AGENTS.md"]["type"], "blob")
        self.assertEqual(entries["AGENTS.md"]["mode"], "100644")
        self.assertEqual(entries["nested"]["type"], "tree")
        self.assertEqual(entries["nested"]["mode"], "40000")
        self.assertEqual(entries["nested/file.txt"]["type"], "blob")
        self.assertEqual(entries["nested/file.txt"]["mode"], "100755")

    def test_tree_map_preserves_already_canonical_string_modes(self):
        with (
            patch("repository_access.graphql_commit", return_value={"tree": {"oid": "a" * 40}}),
            patch("repository_access.graphql_tree_entries", return_value=[
                {"name": "AGENTS.md", "mode": "100644", "type": "BLOB", "oid": "b" * 40},
            ]),
        ):
            _, entries = tree_map("owner/repository", "e" * 40, {"AGENTS.md"})
        self.assertEqual(entries["AGENTS.md"]["mode"], "100644")
        self.assertEqual(entries["AGENTS.md"]["type"], "blob")

    def test_destination_head_must_match_the_planned_immutable_sha(self):
        self.assertTrue(destination_head_is_current("a" * 40, "a" * 40))
        self.assertFalse(destination_head_is_current("a" * 40, "b" * 40))
        self.assertFalse(destination_head_is_current("a" * 40, None))

    def test_interrupted_branch_is_resumable_only_when_parent_and_content_match(self):
        expected = {"bootstrap-manifest.json": b"manifest", self.path: self.new}
        self.assertTrue(branch_content_matches_plan("b" * 40, "b" * 40, expected, dict(expected)))
        self.assertFalse(branch_content_matches_plan("c" * 40, "b" * 40, expected, dict(expected)))
        self.assertFalse(branch_content_matches_plan("b" * 40, "b" * 40, expected, {
            "bootstrap-manifest.json": b"manifest", self.path: b"unexpected"
        }))

    def test_exact_sha_resolution_must_return_the_same_sha(self):
        with patch("template_update.graphql", return_value={"repository": {"object": {"oid": "c" * 40}}}):
            with self.assertRaisesRegex(ValueError, "exact requested source commit"):
                resolve_commit("owner/repository", "a" * 40)


    def test_gateway_child_plan_accepts_verified_result_for_unchanged_pin(self):
        gateway = {"version": "0.1.0-dev.19", "commit": "4e860a14efc0376661e05930d1394481d61162fd"}
        source = {"desired_state": {"components": {"github-agent-gateway": gateway}}}
        destination = copy.deepcopy(source)

        self.assertFalse(gateway_child_update_required(source, destination))
        self.assertFalse(gateway_child_plan_enabled(source, destination, None))
        self.assertTrue(gateway_child_plan_enabled(source, destination, {"status": "VERIFIED"}))

        changed = copy.deepcopy(destination)
        changed["desired_state"]["components"]["github-agent-gateway"]["commit"] = "a" * 40
        self.assertTrue(gateway_child_update_required(source, changed))
        self.assertTrue(gateway_child_plan_enabled(source, changed, None))

        changed["desired_state"]["components"].pop("github-agent-gateway")
        self.assertTrue(gateway_child_update_required(source, changed))

        source_without_gateway = {"desired_state": {"components": {}}}
        self.assertFalse(gateway_child_update_required(source_without_gateway, destination))
        self.assertFalse(gateway_child_plan_enabled(source_without_gateway, destination, {"status": "VERIFIED"}))





    def test_merge_source_components_preserves_destination_owned_task_workflow_digest(self):
        path = ".github/workflows/agent-task.yml"
        workflow = b"on:\r\n  workflow_dispatch:\r\n"
        expected = hashlib.sha1(workflow.replace(b"\r\n", b"\n")).hexdigest()
        for owner in ("owner-managed", "repository-owned"):
            with self.subTest(owner=owner):
                destination = copy.deepcopy(MANIFEST)
                source = copy.deepcopy(MANIFEST)
                destination["desired_state"]["managed_paths"][path] = {"owner": owner}
                destination["desired_state"]["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"] = "1" * 40
                source["desired_state"]["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"] = "2" * 40

                updated = merge_source_components(
                    destination,
                    source,
                    source_commit="c" * 40,
                    destination_files={path: workflow},
                )

                self.assertEqual(
                    updated["desired_state"]["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"],
                    expected,
                )

    def test_destination_paths_to_read_includes_destination_owned_task_workflow_only_for_reconciliation(self):
        for owner in ("owner-managed", "repository-owned"):
            with self.subTest(owner=owner):
                target = copy.deepcopy(MANIFEST)
                source = copy.deepcopy(MANIFEST)
                target["desired_state"]["managed_paths"][".github/workflows/agent-task.yml"] = {"owner": owner}
                target["desired_state"]["managed_paths"]["README.md"] = {"owner": owner}
                paths = destination_paths_to_read(target, source)
                self.assertIn(".github/workflows/agent-task.yml", paths)
                self.assertNotIn("README.md", paths)

    def test_merge_source_components_uses_source_task_workflow_digest_when_bootstrap_managed(self):
        path = ".github/workflows/agent-task.yml"
        destination = copy.deepcopy(MANIFEST)
        source = copy.deepcopy(MANIFEST)
        destination["desired_state"]["managed_paths"][path] = {"owner": "bootstrap-managed"}
        source_digest = "2" * 40
        source["desired_state"]["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"] = source_digest

        updated = merge_source_components(destination, source, source_commit="c" * 40)

        self.assertEqual(
            updated["desired_state"]["components"]["github-agent-gateway"]["contracts"]["task_workflow_normalized_sha1"],
            source_digest,
        )

    def test_merge_source_components_fails_closed_when_destination_owned_task_workflow_is_unreadable(self):
        path = ".github/workflows/agent-task.yml"
        destination = copy.deepcopy(MANIFEST)
        source = copy.deepcopy(MANIFEST)
        destination["desired_state"]["managed_paths"][path] = {"owner": "owner-managed"}

        with self.assertRaisesRegex(ValueError, "destination-owned Task workflow is missing"):
            merge_source_components(destination, source, source_commit="c" * 40, destination_files={})

    def test_gateway_child_manifest_preserves_destination_owned_capability_bundle_digest(self):
        path = ".github/agent-capabilities.md"
        for owner in ("owner-managed", "repository-owned"):
            with self.subTest(owner=owner):
                manifest = copy.deepcopy(MANIFEST)
                manifest["repository"] = "mojtaba-arvin/agent-native"
                preserved_entry = {
                    "owner": owner,
                    "sha256": "a" * 64,
                    "custom_policy": "keep-exactly",
                }
                manifest["desired_state"]["managed_paths"][path] = copy.deepcopy(preserved_entry)
                manifest["gateway"]["child_bundle"] = {"files": {path: "d" * 64}}
                prior_bundle_digest = manifest["gateway"]["child_bundle"]["files"][path]
                validation = self.make_gateway_child_validation(manifest)
                capability = next(item for item in validation["files"] if item["path"] == path)
                capability["owner"] = owner
                capability["after_sha256"] = "b" * 64
                external = next(item for item in validation["files"] if item["path"] == ".github/agent-gateway.json")
                external["after_sha256"] = "c" * 64

                updated = update_gateway_child_manifest(manifest, validation)

                self.assertEqual(updated["desired_state"]["managed_paths"][path], preserved_entry)
                self.assertEqual(updated["gateway"]["child_bundle"]["files"][path], prior_bundle_digest)
                self.assertEqual(updated["gateway"]["child_bundle"]["files"][".github/agent-gateway.json"], "c" * 64)
                self.assertEqual(
                    updated["desired_state"]["managed_paths"][".github/agent-gateway.json"]["owner"],
                    "externally-managed",
                )

    def test_gateway_child_manifest_rejects_owner_mismatch(self):
        manifest = copy.deepcopy(MANIFEST)
        manifest["repository"] = "mojtaba-arvin/agent-native"
        path = ".github/agent-capabilities.md"
        manifest["desired_state"]["managed_paths"][path]["owner"] = "owner-managed"
        validation = self.make_gateway_child_validation(manifest)

        with self.assertRaisesRegex(ValueError, "ownership changed"):
            update_gateway_child_manifest(manifest, validation)

    def test_composite_plan_preserves_matching_owner_managed_overlap(self):
        path = ".github/agent-capabilities.md"
        bootstrap = {
            "status": "READY", "operations": [], "source_verification": [],
            "destination_verification": [], "adopt_identical": [],
            "preserved_destination_paths": [path],
            "preserved_destination_owners": {path: "owner-managed"},
            "conflicts": [], "summary": {"create": 0, "adopt_identical": 0, "preserved": 1, "conflicts": 0},
        }
        gateway = {
            "status": "READY", "operations": [], "source_verification": [],
            "destination_verification": [], "adopt_identical": [],
            "preserved_destination_paths": [path],
            "conflicts": [], "summary": {"create": 0, "adopt_identical": 0, "preserved": 1, "conflicts": 0},
            "gateway_child_validation": {
                "status": "READY", "mode": "BOOTSTRAP_CHILD",
                "files": [{"path": path, "owner": "owner-managed", "after_sha256": "b" * 64}],
            },
        }

        result = combine_composite_plan(bootstrap, gateway, destination_base_sha="c" * 40)

        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["conflicts"], [])
        self.assertEqual(result["operations"], [])
        self.assertIn(path, result["preserved_destination_paths"])
        self.assertEqual(result["ownership"]["preserved_overlaps"], [path])

    def test_composite_plan_blocks_mismatched_active_ownership_overlap(self):
        path = ".github/agent-capabilities.md"
        bootstrap = {
            "status": "READY", "operations": [], "source_verification": [],
            "destination_verification": [], "adopt_identical": [],
            "preserved_destination_paths": [path],
            "preserved_destination_owners": {path: "owner-managed"},
            "conflicts": [], "summary": {"create": 0, "adopt_identical": 0, "preserved": 1, "conflicts": 0},
        }
        gateway = {
            "status": "READY", "operations": [], "source_verification": [],
            "destination_verification": [], "adopt_identical": [],
            "preserved_destination_paths": [],
            "conflicts": [], "summary": {"create": 0, "adopt_identical": 0, "preserved": 0, "conflicts": 0},
            "gateway_child_validation": {
                "status": "READY", "mode": "BOOTSTRAP_CHILD",
                "files": [{"path": path, "owner": "externally-managed", "after_sha256": "b" * 64}],
            },
        }

        result = combine_composite_plan(bootstrap, gateway, destination_base_sha="c" * 40)

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["conflicts"][0]["reason"], "BOOTSTRAP_GATEWAY_OWNERSHIP_OVERLAP")


class DestinationManifestSchemaUpdateTests(unittest.TestCase):
    def setUp(self):
        self.source_schema = copy.deepcopy(MANIFEST_SCHEMA)
        self.destination_schema = json.loads(
            (ROOT / "migration-bases/bootstrap-manifest-schema-v2.json").read_text(encoding="utf-8")
        )
        self.matrix = copy.deepcopy(MATRIX)
        self.matrix_schema = copy.deepcopy(MATRIX_SCHEMA)
        self.manifest = copy.deepcopy(MANIFEST)
        self.manifest["repository"] = "example/legacy-project"
        self.manifest["repository_administration"]["desired"]["delete_branch_on_merge"] = False

    def test_existing_manifest_uses_pinned_source_schema_before_managed_schema_update(self):
        with self.assertRaisesRegex(ValueError, "manifest contract invalid"):
            validate_contract(
                self.manifest,
                self.destination_schema,
                self.matrix,
                self.matrix_schema,
                "example/legacy-project",
                check_component_compatibility=False,
            )

        validate_destination_manifest_for_update(
            self.manifest,
            self.destination_schema,
            self.source_schema,
            self.matrix,
            self.matrix_schema,
            "example/legacy-project",
        )

    def test_manifest_invalid_under_pinned_source_schema_still_fails_closed(self):
        invalid = copy.deepcopy(self.manifest)
        invalid["repository_administration"]["desired"]["delete_branch_on_merge"] = "false"
        with self.assertRaisesRegex(ValueError, "manifest contract invalid"):
            validate_destination_manifest_for_update(
                invalid,
                self.destination_schema,
                self.source_schema,
                self.matrix,
                self.matrix_schema,
                "example/legacy-project",
            )

    def test_unsupported_destination_schema_draft_fails_closed(self):
        unsupported = copy.deepcopy(self.destination_schema)
        unsupported["$schema"] = "http://json-schema.org/draft-07/schema#"
        with self.assertRaisesRegex(ValueError, "destination manifest schema uses an unsupported JSON Schema draft"):
            validate_destination_manifest_for_update(
                self.manifest,
                unsupported,
                self.source_schema,
                self.matrix,
                self.matrix_schema,
                "example/legacy-project",
            )

    def test_exact_historical_schema_base_updates_and_conflicting_custom_edit_blocks(self):
        path = "bootstrap-manifest.schema.json"
        base = (ROOT / "migration-bases/bootstrap-manifest-schema-v2.json").read_bytes()
        source = (ROOT / path).read_bytes()
        source_manifest = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {
                path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(source)}
            }},
        }
        destination_manifest = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {
                path: {"owner": "bootstrap-managed", "source_path": path, "sha256": digest(base)}
            }},
        }
        common = {
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "a" * 40,
            "target_base_sha": "b" * 40,
        }

        ready = plan_update(
            destination_manifest,
            source_manifest,
            {path: base},
            {path: source},
            {path: "100644"},
            {path: "100644"},
            **common,
        )
        self.assertEqual(ready["status"], "READY", ready)
        self.assertEqual([item["path"] for item in ready["operations"]], [path])
        self.assertEqual(ready["operations"][0]["content"], source)

        custom = base.replace(
            b'"delete_branch_on_merge": {\n              "const": true',
            b'"delete_branch_on_merge": {\n              "const": false',
            1,
        )
        self.assertNotEqual(custom, base)
        destination_manifest["applied_state"] = {
            "status": "APPLIED",
            "source_repository": common["source_repository"],
            "source_commit": "c" * 40,
            "operations": [],
        }
        blocked = plan_update(
            destination_manifest,
            source_manifest,
            {path: custom},
            {path: source},
            {path: "100644"},
            {path: "100644"},
            reconciliation_bases={path: base},
            **common,
        )
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["operations"], [])
        self.assertEqual(blocked["conflicts"][0]["path"], path)


class SelfAdoptionTargetManifestTests(unittest.TestCase):
    def test_self_adoption_preserves_all_destination_metadata(self):
        target = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {
                ".github/agent-policy.json": {
                    "owner": "bootstrap-managed",
                    "sha256": "1" * 64,
                    "reconciliation": {"status": "accepted", "evidence": "issue-123"},
                },
                "README.md": {"owner": "repository-owned"},
                "scripts/owner.sh": {"owner": "owner-managed"},
                ".github/agent-gateway.json": {"owner": "externally-managed"},
            }},
            "template_provenance": {"used": False, "status": "OWNER_CREATED"},
            "template_distribution": {"source": "repository-root"},
            "applied_state": {"status": "NOT_RECORDED", "operations": []},
            "identity": {"trusted_actor_ids": []},
            "observed_state": {"status": "NOT_OBSERVED"},
        }
        release = {
            "tag_name": "v0.1.0-dev.8",
            "source_commit": "a" * 40,
            "published_at": "2026-12-10T18:00:00Z",
            "release_name": "0.1.0-dev.8",
            "release_url": "",
        }
        planned = copy.deepcopy(target)
        planned["applied_state"] = {
            "status": "APPLIED",
            "source_repository": "mojtaba-arvin/github-repository-bootstrap",
            "source_commit": "a" * 40,
            "destination_base_sha": "a" * 40,
            "operations": [],
        }
        updated = prepare_self_adoption_target_manifest(
            target,
            planned,
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            release=release,
            destination_base_sha="a" * 40,
            candidate_sha="b" * 40,
        )
        self.assertEqual(updated["desired_state"], target["desired_state"])
        self.assertEqual(updated["identity"], target["identity"])
        self.assertEqual(updated["observed_state"], target["observed_state"])
        self.assertEqual(updated["applied_state"], planned["applied_state"])
        self.assertEqual(updated["template_provenance"]["status"], "SELF_ADOPTED")
        self.assertEqual(updated["template_distribution"]["source"], "versioned-self-adoption")

    def test_self_adoption_messages_are_stable_and_policy_compliant(self):
        for message in (SELF_ADOPTION_COMMIT_MESSAGE, SELF_ADOPTION_PR_TITLE):
            self.assertEqual(message, message.lower())
            self.assertNotIn(".", message)
            self.assertRegex(message, r"^[a-z]+\([a-z0-9-]+\): [a-z0-9][a-z0-9 -]*$")



    def test_destination_client_reads_exact_commit_compare_route(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"status":"diverged"}'
        base = "a" * 40
        head = "b" * 40
        with patch("github_api_client.urlopen", return_value=response) as mocked:
            result = GitHubTokenApiClient("test-token").rest(
                "GET", f"repos/example/project/compare/{base}...{head}"
            )
        self.assertEqual(result["status"], "diverged")
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertTrue(request.full_url.endswith(f"/compare/{base}...{head}"))

    def test_destination_client_only_allows_non_force_existing_branch_updates(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"object":{"sha":"' + b"c" * 40 + b'"}}'
        with patch("github_api_client.urlopen", return_value=response) as mocked:
            result = GitHubTokenApiClient("test-token").rest(
                "PATCH",
                "repos/example/project/git/refs/heads/feat/issue-1",
                {"sha": "c" * 40, "force": False},
            )
        self.assertEqual(result["object"]["sha"], "c" * 40)
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "PATCH")
        self.assertIn(b'"force":false', request.data)
        client = GitHubTokenApiClient("test-token")
        with self.assertRaisesRegex(ValueError, "reviewed"):
            client.rest(
                "PATCH",
                "repos/example/project/git/refs/heads/feat/issue-1-update",
                {"sha": "c" * 40, "force": True},
            )



class ExistingAdoptionPullRequestMergeTests(unittest.TestCase):
    @staticmethod
    def entry(content: bytes, mode: str = "100644"):
        return {"content": content, "mode": mode}

    def test_pr_only_change_is_preserved(self):
        base = {"new-file.md": None}
        pull = {"new-file.md": self.entry(b"adoption\n")}
        current = {"new-file.md": None}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertEqual(conflicts, [])
        self.assertEqual(merged["new-file.md"], pull["new-file.md"])

    def test_default_only_change_is_preserved(self):
        base = {"AGENTS.md": self.entry(b"base\n")}
        pull = {"AGENTS.md": self.entry(b"base\n")}
        current = {"AGENTS.md": self.entry(b"default policy\n")}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertEqual(conflicts, [])
        self.assertEqual(merged["AGENTS.md"], current["AGENTS.md"])

    def test_non_overlapping_text_changes_merge_without_conflict(self):
        base = {"AGENTS.md": self.entry(b"first\nsecond\nthird\nfourth\nfifth\n")}
        pull = {"AGENTS.md": self.entry(b"first\nadoption guidance\nthird\nfourth\nfifth\n")}
        current = {"AGENTS.md": self.entry(b"first\nsecond\nthird\ndefault policy\nfifth\n")}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertEqual(conflicts, [])
        self.assertEqual(
            merged["AGENTS.md"]["content"],
            b"first\nadoption guidance\nthird\ndefault policy\nfifth\n",
        )

    def test_overlapping_text_changes_are_blocked(self):
        base = {"AGENTS.md": self.entry(b"policy\n")}
        pull = {"AGENTS.md": self.entry(b"adoption policy\n")}
        current = {"AGENTS.md": self.entry(b"new default policy\n")}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertNotIn("AGENTS.md", merged)
        self.assertEqual(conflicts, [{"path": "AGENTS.md", "reason": "CONTENT_CONFLICT"}])

    def test_delete_modify_conflict_is_blocked(self):
        base = {"AGENTS.md": self.entry(b"base\n")}
        pull = {"AGENTS.md": None}
        current = {"AGENTS.md": self.entry(b"updated\n")}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertEqual(merged, {})
        self.assertEqual(conflicts, [{"path": "AGENTS.md", "reason": "DELETE_MODIFY_CONFLICT"}])

    def test_binary_overlap_is_blocked(self):
        base = {"artifact.bin": self.entry(b"\x00base")}
        pull = {"artifact.bin": self.entry(b"\x00pull")}
        current = {"artifact.bin": self.entry(b"\x00current")}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertEqual(merged, {})
        self.assertEqual(conflicts, [{"path": "artifact.bin", "reason": "CONTENT_CONFLICT"}])

    def test_divergent_mode_changes_are_blocked(self):
        base = {"script.sh": self.entry(b"echo ok\n", "100644")}
        pull = {"script.sh": self.entry(b"echo ok\n", "100755")}
        current = {"script.sh": self.entry(b"echo ok\n", "120000")}
        merged, conflicts = merge_existing_pr_trees(base, pull, current)
        self.assertEqual(merged, {})
        self.assertEqual(conflicts, [{"path": "script.sh", "reason": "UNSUPPORTED_FILE_MODE"}])

    def test_identical_changes_from_both_sides_are_idempotent(self):
        same = self.entry(b"same\n")
        merged, conflicts = merge_existing_pr_trees(
            {"AGENTS.md": self.entry(b"base\n")},
            {"AGENTS.md": same},
            {"AGENTS.md": same},
        )
        self.assertEqual(conflicts, [])
        self.assertEqual(merged["AGENTS.md"], same)


    def test_agents_guidance_is_transplanted_when_full_file_moves(self):
        base = b"# Full repository guide\n\nKeep every existing rule.\n"
        skill = (
            "<!-- github-repository-bootstrap:skill-catalog:start -->\n"
            "## Bootstrap Agent Skills\n\nLoad the public catalog.\n"
            "<!-- github-repository-bootstrap:skill-catalog:end -->"
        )
        gateway = (
            "<!-- github-agent-gateway:required-operation-routing:start -->\n"
            "## Required operation routing\n\nUse the configured Gateway.\n"
            "<!-- github-agent-gateway:required-operation-routing:end -->"
        )
        pull = base + b"\n" + skill.encode() + b"\n\n" + gateway.encode() + b"\n"
        current = b"# Compact guide\n\nRead AGENTS.full.md for the complete policy.\n"
        merged = merge_agents_guidance_after_full_file_move(base, pull, current, base)
        self.assertIsNotNone(merged)
        self.assertTrue(merged.startswith(current.rstrip() + b"\n\n"))
        self.assertIn(skill.encode(), merged)
        self.assertIn(gateway.encode(), merged)
        self.assertNotIn(b"# Full repository guide", merged)

    def test_agents_guidance_move_requires_exact_full_file_preservation(self):
        base = b"# Original full guide\n"
        pull = base + b"\n<!-- github-repository-bootstrap:skill-catalog:start -->x<!-- github-repository-bootstrap:skill-catalog:end -->"
        current = b"# Compact guide\nRead AGENTS.full.md.\n"
        self.assertIsNone(
            merge_agents_guidance_after_full_file_move(base, pull, current, b"# changed full guide\n")
        )

    def test_git_blob_sha_matches_git_object_hash(self):
        content = b"hello\n"
        expected = hashlib.sha1(b"blob " + str(len(content)).encode("ascii") + b"\0" + content).hexdigest()
        self.assertEqual(git_blob_sha(content), expected)


    def test_existing_pr_apply_replay_requires_exact_marker_and_single_parent_when_base_is_ancestor(self):
        repository = "example/video-service"
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption-46101c07f463",
            "head_sha": "d" * 40,
        }
        destination = "b" * 40
        applied_head = "e" * 40
        digest = "c" * 64
        idempotency_key = "template-update-v1:" + "f" * 64
        marker = (
            "Bootstrap-Existing-PR-Update: 398:397:"
            f"{context['head_sha']}:{destination}:{digest}:{idempotency_key}"
        )
        pull = {
            "state": "OPEN",
            "headRefName": context["head_branch"],
            "headRefOid": applied_head,
            "baseRefName": "develop",
            "headRepository": {"nameWithOwner": repository},
            "baseRepository": {"nameWithOwner": repository},
            "body": "Closes #397",
            "url": "https://github.com/example/video-service/pull/398",
        }
        issue = {"state": "OPEN", "body": "Machine correlation marker: adoption"}
        policy = {
            "allowed_merge_methods": ["rebase"],
            "required_linear_history": False,
            "applicable_ruleset_ids": [27708604],
        }
        with (
            patch("template_update.graphql_pull", return_value=pull),
            patch("template_update.graphql_issue", return_value=issue),
            patch("template_update.graphql_ref", return_value={"target": {"oid": applied_head}}),
            patch("template_update.graphql_commit", return_value={
                "message": marker,
                "parents": {"nodes": [{"oid": context["head_sha"]}]},
            }),
            patch("template_update.api_get_compare", return_value={
                "merge_base_commit": {"sha": destination}, "files": []
            }),
            patch("template_update.target_merge_policy", return_value=policy),
        ):
            state = validate_existing_pr_context(
                repository,
                "develop",
                destination,
                context,
                expected_plan_digest=digest,
                idempotency_key=idempotency_key,
            )
        self.assertTrue(state["already_applied"])
        self.assertTrue(state["base_is_ancestor"])
        self.assertEqual(state["merge_policy"]["allowed_merge_methods"], ["rebase"])
        self.assertEqual(state["applied_head_sha"], applied_head)
        self.assertEqual(state["pull_request_number"], 398)

    def test_existing_pr_replay_rejects_redundant_two_parent_commit_on_rebase_only_target(self):
        repository = "example/video-service"
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption-46101c07f463",
            "head_sha": "d" * 40,
        }
        destination = "b" * 40
        applied_head = "e" * 40
        digest = "c" * 64
        idempotency_key = "template-update-v1:" + "f" * 64
        marker = (
            "Bootstrap-Existing-PR-Update: 398:397:"
            f"{context['head_sha']}:{destination}:{digest}:{idempotency_key}"
        )
        pull = {
            "state": "OPEN", "headRefName": context["head_branch"],
            "headRefOid": applied_head, "baseRefName": "develop",
            "headRepository": {"nameWithOwner": repository},
            "baseRepository": {"nameWithOwner": repository},
            "body": "Closes #397", "url": "https://github.com/example/video-service/pull/398",
        }
        issue = {"state": "OPEN", "body": "Machine correlation marker: adoption"}
        with (
            patch("template_update.graphql_pull", return_value=pull),
            patch("template_update.graphql_issue", return_value=issue),
            patch("template_update.graphql_ref", return_value={"target": {"oid": applied_head}}),
            patch("template_update.graphql_commit", return_value={
                "message": marker,
                "parents": {"nodes": [
                    {"oid": context["head_sha"]}, {"oid": destination}
                ]},
            }),
            patch("template_update.api_get_compare", return_value={
                "merge_base_commit": {"sha": destination}, "files": []
            }),
            patch("template_update.target_merge_policy", return_value={
                "allowed_merge_methods": ["rebase"],
                "required_linear_history": False,
                "applicable_ruleset_ids": [27708604],
            }),
        ):
            state = validate_existing_pr_context(
                repository, "develop", destination, context,
                expected_plan_digest=digest, idempotency_key=idempotency_key,
            )
        self.assertEqual(
            state["merge_policy_conflict"]["code"],
            "EXISTING_PR_NONLINEAR_APPLY",
        )
        self.assertFalse(state.get("already_applied", False))

    def test_rebase_only_target_blocks_non_ancestor_base_before_apply(self):
        repository = "example/video-service"
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption",
            "head_sha": "d" * 40,
        }
        destination = "b" * 40
        pull = {
            "state": "OPEN",
            "headRefName": context["head_branch"],
            "headRefOid": context["head_sha"],
            "baseRefName": "develop",
            "headRepository": {"nameWithOwner": repository},
            "baseRepository": {"nameWithOwner": repository},
            "body": "Closes #397",
            "url": "https://github.com/example/video-service/pull/398",
        }
        issue = {"state": "OPEN", "body": "Machine correlation marker: adoption"}
        with (
            patch("template_update.graphql_pull", return_value=pull),
            patch("template_update.graphql_issue", return_value=issue),
            patch("template_update.graphql_ref", return_value={"target": {"oid": context["head_sha"]}}),
            patch("template_update.api_get_compare", return_value={
                "merge_base_commit": {"sha": "a" * 40}, "files": []
            }),
            patch("template_update.target_merge_policy", return_value={
                "allowed_merge_methods": ["rebase"],
                "required_linear_history": False,
                "applicable_ruleset_ids": [27708604],
            }),
        ):
            state = validate_existing_pr_context(repository, "develop", destination, context)
        self.assertFalse(state["base_is_ancestor"])
        self.assertEqual(
            state["merge_policy_conflict"]["code"],
            "LINEAR_HEAD_REQUIRES_BASE_ANCESTOR",
        )



class TargetMergePolicyTests(unittest.TestCase):
    def repository_methods(self, methods):
        return {
            "mergeCommitAllowed": "merge" in methods,
            "squashMergeAllowed": "squash" in methods,
            "rebaseMergeAllowed": "rebase" in methods,
        }

    def test_merge_only_squash_only_rebase_only_and_mixed_repository_settings(self):
        cases = (
            (["merge"], ["merge"]),
            (["squash"], ["squash"]),
            (["rebase"], ["rebase"]),
            (["merge", "squash", "rebase"], ["merge", "squash", "rebase"]),
        )
        for configured, expected in cases:
            with self.subTest(configured=configured):
                with (
                    patch("template_update.repository_snapshot", return_value=self.repository_methods(configured)),
                    patch("template_update.api_get_repository_rulesets", return_value=[]),
                ):
                    policy = target_merge_policy("owner/repo", "main")
                self.assertEqual(policy["allowed_merge_methods"], expected)
                self.assertFalse(policy["required_linear_history"])

    def test_active_base_ruleset_intersects_allowed_methods_and_enforces_linear_history(self):
        summaries = [{"id": 27708604, "target": "branch", "enforcement": "active"}]
        detail = {
            "id": 27708604,
            "target": "branch",
            "enforcement": "active",
            "conditions": {
                "ref_name": {
                    "include": ["refs/heads/main"],
                    "exclude": [],
                }
            },
            "rules": [
                {"type": "pull_request", "parameters": {
                    "allowed_merge_methods": ["rebase"],
                    "required_review_thread_resolution": True,
                }},
                {"type": "required_linear_history"},
            ],
        }
        with (
            patch("template_update.repository_snapshot", return_value=self.repository_methods(["merge", "squash", "rebase"])),
            patch("template_update.api_get_repository_rulesets", return_value=summaries),
            patch("template_update.api_get_repository_ruleset", return_value=detail),
        ):
            policy = target_merge_policy("owner/repo", "main")
        self.assertEqual(policy["allowed_merge_methods"], ["rebase"])
        self.assertTrue(policy["required_linear_history"])
        self.assertEqual(policy["applicable_ruleset_ids"], [27708604])

    def test_ruleset_for_another_branch_does_not_change_base_merge_policy(self):
        summaries = [{"id": 27363699, "target": "branch", "enforcement": "active"}]
        detail = {
            "id": 27363699,
            "target": "branch",
            "enforcement": "active",
            "conditions": {
                "ref_name": {
                    "include": ["refs/heads/main"],
                    "exclude": [],
                }
            },
            "rules": [
                {"type": "allowed_merge_methods", "parameters": {"allowed_merge_methods": ["rebase"]}}
            ],
        }
        with (
            patch("template_update.repository_snapshot", return_value=self.repository_methods(["merge", "squash"])),
            patch("template_update.api_get_repository_rulesets", return_value=summaries),
            patch("template_update.api_get_repository_ruleset", return_value=detail),
        ):
            policy = target_merge_policy("owner/repo", "research/reboot-core")
        self.assertEqual(policy["allowed_merge_methods"], ["merge", "squash"])
        self.assertEqual(policy["applicable_ruleset_ids"], [])




class ExistingPRCommitMessageTests(unittest.TestCase):
    def test_existing_pr_update_message_has_bounded_subject_and_real_newlines(self):
        message = existing_pr_update_commit_message(
            398,
            397,
            "6e261c9d717a64349d7d1c0fc95abc30c60bd9c8",
            "56c81a9490ee870126adc4c5443c04064cd2054e",
            "8e125087ab69009c58f6016bb5e5f2d0cc457609",
            "babb1aa20df75169f7b91d3187eaf01e15b265473a6f331a23367021e7300f42",
            "template-update-v1:410852998ddcf7caf7d852823b5b33d9ab232d6f20ca6234cb0b3092c911647d",
        )
        subject, marker = message.split("\n\n")
        self.assertLessEqual(len(subject), 100)
        self.assertTrue(subject.startswith("chore(template): update existing pull request 398"))
        self.assertNotIn("\n", subject)
        self.assertNotIn("\n", marker)
        self.assertIn("\n\n", message)
        self.assertEqual(validate_commit_message(message), [])
        self.assertTrue(marker.startswith("Bootstrap-Existing-PR-Update: 398:397:"))
        self.assertIn("template-update-v1:", marker)


class ExistingPullRequestReadbackTests(unittest.TestCase):
    def setUp(self):
        self.repository = "example/video-service"
        self.branch = "chore/issue-397-bootstrap-adoption"
        self.head = "e" * 40
        self.pull = {
            "number": 398,
            "url": "https://github.com/example/video-service/pull/398",
            "state": "OPEN",
            "headRefName": self.branch,
            "headRefOid": self.head,
            "baseRefName": "develop",
        }

    def test_existing_pr_is_read_back_without_creating_a_second_pr(self):
        existing = {"pull_request_number": 398}
        with (
            patch("template_update.graphql_pull", return_value=self.pull) as read_pr,
            patch("template_update.create_pull_request_rest") as create_pr,
        ):
            result = resolve_update_pull_request(
                self.repository,
                existing_pr_state=existing,
                branch_name=self.branch,
                target_default="develop",
                new_commit_sha=self.head,
                title="unused",
                body="unused",
            )
        self.assertEqual(result["number"], 398)
        read_pr.assert_called_once_with(self.repository, 398)
        create_pr.assert_not_called()

    def test_existing_pr_readback_retries_transient_stale_snapshot(self):
        stale = {**self.pull, "headRefOid": "f" * 40}
        with (
            patch("template_update.graphql_pull", side_effect=[stale, stale, self.pull]) as read_pr,
            patch("template_update.time.sleep") as sleep,
            patch("template_update.create_pull_request_rest") as create_pr,
        ):
            result = resolve_update_pull_request(
                self.repository,
                existing_pr_state={"pull_request_number": 398},
                branch_name=self.branch,
                target_default="develop",
                new_commit_sha=self.head,
                title="unused",
                body="unused",
            )
        self.assertEqual(result["headRefOid"], self.head)
        self.assertEqual(read_pr.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        create_pr.assert_not_called()

    def test_existing_pr_readback_fails_closed_after_bounded_polling(self):
        stale = {**self.pull, "headRefOid": "f" * 40}
        with (
            patch("template_update.graphql_pull", return_value=stale) as read_pr,
            patch("template_update.time.sleep") as sleep,
            patch("template_update.create_pull_request_rest") as create_pr,
        ):
            with self.assertRaisesRegex(ValueError, "after bounded polling"):
                resolve_update_pull_request(
                    self.repository,
                    existing_pr_state={"pull_request_number": 398},
                    branch_name=self.branch,
                    target_default="develop",
                    new_commit_sha=self.head,
                    title="unused",
                    body="unused",
                )
        self.assertEqual(read_pr.call_count, 5)
        self.assertEqual(sleep.call_count, 4)
        create_pr.assert_not_called()

    def test_new_update_still_creates_and_reads_back_one_pr(self):
        created = {"number": 399}
        with (
            patch("template_update.create_pull_request_rest", return_value=created) as create_pr,
            patch("template_update.graphql_pull", return_value={**self.pull, "number": 399}) as read_pr,
        ):
            result = resolve_update_pull_request(
                self.repository,
                existing_pr_state=None,
                branch_name=self.branch,
                target_default="develop",
                new_commit_sha=self.head,
                title="new PR",
                body="body",
            )
        self.assertEqual(result["number"], 399)
        create_pr.assert_called_once()
        read_pr.assert_called_once_with(self.repository, 399)



if __name__ == "__main__":
    unittest.main()
