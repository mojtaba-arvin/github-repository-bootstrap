from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from branch_name_policy import BranchPolicyError, load_branch_name_policy
from enforce_branch_name import enforce_created_ref


class BranchNamePolicyResolutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        (self.root / "docs" / "governance").mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, relative: str, content: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_consumer_validator_takes_precedence_and_accepts_slugged_names(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n"
            "    return name == 'feat/issue-123-consumer-slug'\n",
        )
        self.write("docs/governance/branch-naming.md", "Consumer policy.\n")
        policy = load_branch_name_policy(self.root)
        self.assertEqual(policy.source, "consumer validator scripts/validate_branch_name.py")
        self.assertTrue(policy.accepts("feat/issue-123-consumer-slug"))
        self.assertFalse(policy.accepts("feat/issue-123"))

    def test_consumer_policy_without_validator_fails_closed(self):
        self.write("docs/governance/branch-naming.md", "Consumer policy.\n")
        with self.assertRaises(BranchPolicyError):
            load_branch_name_policy(self.root)

    def test_malformed_consumer_validator_fails_closed(self):
        self.write("scripts/validate_branch_name.py", "def unrelated(name):\n    return True\n")
        with self.assertRaises(BranchPolicyError):
            load_branch_name_policy(self.root)

    def test_validator_exception_and_non_boolean_result_fail_closed(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    raise RuntimeError('broken')\n",
        )
        policy = load_branch_name_policy(self.root)
        with self.assertRaises(BranchPolicyError):
            policy.accepts("feat/issue-123")
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return 1\n",
        )
        policy = load_branch_name_policy(self.root)
        with self.assertRaises(BranchPolicyError):
            policy.accepts("feat/issue-123")

    def test_missing_consumer_policy_uses_bootstrap_validator(self):
        self.write(
            "scripts/check_branch_name.py",
            "def valid_name(name):\n    return name == 'fix/issue-9'\n",
        )
        policy = load_branch_name_policy(self.root)
        self.assertEqual(policy.source, "Bootstrap default scripts/check_branch_name.py")
        self.assertTrue(policy.accepts("fix/issue-9"))
        self.assertFalse(policy.accepts("fix/issue-9-slug"))

    def test_custom_valid_slug_is_never_deleted(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return name == 'feat/issue-123-consumer-slug'\n",
        )
        calls = []
        def request(method, path, repository, token):
            calls.append((method, path))
        event = {
            "ref_type": "branch",
            "ref": "feat/issue-123-consumer-slug",
            "repository": {"default_branch": "main"},
        }
        result = enforce_created_ref(
            event, "owner/repo", "token", request, repository_root=self.root
        )
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])

    def test_malformed_custom_validator_never_triggers_delete(self):
        self.write("scripts/validate_branch_name.py", "def invalid(name):\n    return False\n")
        calls = []
        def request(method, path, repository, token):
            calls.append((method, path))
        event = {
            "ref_type": "branch",
            "ref": "feat/issue-123-consumer-slug",
            "repository": {"default_branch": "main"},
        }
        result = enforce_created_ref(
            event, "owner/repo", "token", request, repository_root=self.root
        )
        self.assertEqual(result, 2)
        self.assertEqual(calls, [])

    def test_rejected_custom_branch_is_reported_with_sha_without_delete(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return name == 'feat/issue-123-valid'\n",
        )
        calls = []

        def request(method, path, repository, token):
            calls.append((method, path))
            self.assertEqual(method, "GET")
            return {
                "ref": "refs/heads/feat/issue-123-invalid",
                "object": {"sha": "a" * 40},
            }

        event = {
            "ref_type": "branch",
            "ref": "feat/issue-123-invalid",
            "repository": {"default_branch": "main"},
        }
        result = enforce_created_ref(
            event, "owner/repo", "read-token", request, repository_root=self.root
        )
        self.assertEqual(result, 1)
        self.assertEqual(
            calls,
            [("GET", "git/ref/heads/feat/issue-123-invalid")],
        )

    def test_rejected_custom_branch_without_exact_sha_fails_closed(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return name == 'feat/issue-123-valid'\n",
        )
        calls = []

        def request(method, path, repository, token):
            calls.append((method, path))
            return {"ref": "refs/heads/feat/issue-123-invalid", "object": {}}

        event = {
            "ref_type": "branch",
            "ref": "feat/issue-123-invalid",
            "repository": {"default_branch": "main"},
        }
        result = enforce_created_ref(
            event, "owner/repo", "read-token", request, repository_root=self.root
        )
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "GET")

    def test_rejected_custom_branch_missing_ref_fails_closed_without_delete(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return name == 'feat/issue-123-valid'\n",
        )
        calls = []

        def request(method, path, repository, token):
            calls.append((method, path))
            raise urllib.error.HTTPError("url", 404, "not found", {}, None)

        event = {
            "ref_type": "branch",
            "ref": "feat/issue-123-invalid",
            "repository": {"default_branch": "main"},
        }
        result = enforce_created_ref(
            event, "owner/repo", "read-token", request, repository_root=self.root
        )
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "GET")

    def test_pull_request_event_accepts_consumer_slug_without_api_calls(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return name == 'chore/issue-411-bootstrap-template-update'\n",
        )
        calls = []
        event = {
            "repository": {"default_branch": "main"},
            "pull_request": {
                "head": {
                    "ref": "chore/issue-411-bootstrap-template-update",
                    "sha": "b" * 40,
                }
            },
        }
        result = enforce_created_ref(
            event,
            "owner/repo",
            "read-token",
            lambda *args: calls.append(args),
            repository_root=self.root,
            event_name="pull_request",
        )
        self.assertEqual(result, 0)
        self.assertEqual(calls, [])

    def test_pull_request_event_rejects_branch_and_reports_without_api_calls(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return False\n",
        )
        calls = []
        event = {
            "repository": {"default_branch": "main"},
            "pull_request": {
                "head": {
                    "ref": "invalid/branch",
                    "sha": "c" * 40,
                }
            },
        }
        result = enforce_created_ref(
            event,
            "owner/repo",
            "read-token",
            lambda *args: calls.append(args),
            repository_root=self.root,
            event_name="pull_request",
        )
        self.assertEqual(result, 1)
        self.assertEqual(calls, [])

    def test_pull_request_event_without_full_head_sha_fails_closed(self):
        self.write(
            "scripts/validate_branch_name.py",
            "def is_valid_branch_name(name):\n    return False\n",
        )
        event = {
            "repository": {"default_branch": "main"},
            "pull_request": {"head": {"ref": "invalid/branch", "sha": "short"}},
        }
        result = enforce_created_ref(
            event,
            "owner/repo",
            "read-token",
            repository_root=self.root,
            event_name="pull_request",
        )
        self.assertEqual(result, 2)

    def test_consumer_policy_py_error_list_validator_is_supported(self):
        self.write(
            "scripts/policy.py",
            "def validate_branch(name):\n"
            "    return [] if name == 'chore/issue-411-bootstrap-template-update' else ['invalid branch']\n",
        )
        self.write("docs/governance/branch-and-commit-policy.md", "Consumer policy.\n")
        policy = load_branch_name_policy(self.root)
        self.assertEqual(
            policy.source,
            "consumer policy scripts/policy.py::validate_branch",
        )
        self.assertTrue(policy.accepts("chore/issue-411-bootstrap-template-update"))
        self.assertFalse(policy.accepts("chore/issue-411"))

    def test_consumer_policy_py_malformed_error_list_fails_closed(self):
        self.write("scripts/policy.py", "def validate_branch(name):\n    return 'not a list'\n")
        policy = load_branch_name_policy(self.root)
        with self.assertRaises(BranchPolicyError):
            policy.accepts("chore/issue-411-bootstrap-template-update")

    def test_branch_and_commit_policy_without_validator_fails_closed(self):
        self.write(
            "docs/governance/branch-and-commit-policy.md",
            "Consumer branch policy is documented here.\n",
        )
        with self.assertRaises(BranchPolicyError):
            load_branch_name_policy(self.root)


    def test_consumer_javascript_validator_is_authoritative(self):
        self.write(
            "scripts/validate-branch-name.mjs",
            "const BRANCH_NAME_PATTERN = /^(main|(feat|fix|chore)\\/issue-[0-9]+-[a-z0-9]+(?:-[a-z0-9]+)*)$/;\n"
            "const branchName = process.argv[2] ?? \"\";\n"
            "process.exitCode = BRANCH_NAME_PATTERN.test(branchName) ? 0 : 1;\n",
        )
        self.write("docs/governance/branch-naming.md", "Consumer JavaScript policy.\n")
        self.write(
            "scripts/check_branch_name.py",
            "def valid_name(name):\n    return name == 'fix/issue-123'\n",
        )

        def run(command, **kwargs):
            self.assertEqual(command[0], "/usr/bin/node")
            self.assertEqual(command[1], str(self.root / "scripts/validate-branch-name.mjs"))
            self.assertEqual(kwargs, {
                "capture_output": True,
                "text": True,
                "timeout": 5,
                "check": False,
            })
            return subprocess.CompletedProcess(
                command,
                0 if command[-1] == "chore/issue-123-consumer-slug" else 1,
                "",
                "",
            )

        with patch("branch_name_policy.shutil.which", return_value="/usr/bin/node"), patch(
            "branch_name_policy.subprocess.run", side_effect=run
        ):
            policy = load_branch_name_policy(self.root)
            self.assertEqual(
                policy.source,
                "consumer validator scripts/validate-branch-name.mjs",
            )
            self.assertTrue(policy.accepts("chore/issue-123-consumer-slug"))
            self.assertFalse(policy.accepts("chore/issue-123"))

    def test_consumer_javascript_validator_fails_closed_without_node(self):
        self.write(
            "scripts/validate-branch-name.mjs",
            "const BRANCH_NAME_PATTERN = /^fix\\/issue-[0-9]+-[a-z0-9]+$/;\n",
        )
        self.write("docs/governance/branch-naming.md", "Consumer policy.\n")
        with patch("branch_name_policy.shutil.which", return_value=None):
            with self.assertRaisesRegex(BranchPolicyError, "Node.js is required"):
                load_branch_name_policy(self.root)

    def test_consumer_javascript_validator_unexpected_exit_fails_closed(self):
        self.write(
            "scripts/validate-branch-name.mjs",
            "const BRANCH_NAME_PATTERN = /^fix\\/issue-[0-9]+-[a-z0-9]+$/;\n",
        )
        with patch("branch_name_policy.shutil.which", return_value="/usr/bin/node"), patch(
            "branch_name_policy.subprocess.run",
            return_value=subprocess.CompletedProcess(["node"], 2, "", "error"),
        ):
            policy = load_branch_name_policy(self.root)
            with self.assertRaises(BranchPolicyError):
                policy.accepts("fix/issue-123-test")

    def test_consumer_javascript_validator_timeout_fails_closed(self):
        self.write(
            "scripts/validate-branch-name.mjs",
            "const BRANCH_NAME_PATTERN = /^fix\\/issue-[0-9]+-[a-z0-9]+$/;\n",
        )
        with patch("branch_name_policy.shutil.which", return_value="/usr/bin/node"), patch(
            "branch_name_policy.subprocess.run",
            side_effect=subprocess.TimeoutExpired(["node"], 5),
        ):
            policy = load_branch_name_policy(self.root)
            with self.assertRaises(BranchPolicyError):
                policy.accepts("fix/issue-123-test")

    def test_consumer_javascript_validator_symlink_fails_closed(self):
        target = self.write(
            "scripts/validator.mjs",
            "const BRANCH_NAME_PATTERN = /^fix\\/issue-[0-9]+$/;\n",
        )
        (self.root / "scripts" / "validate-branch-name.mjs").symlink_to(target)
        with patch("branch_name_policy.shutil.which", return_value="/usr/bin/node"):
            with self.assertRaises(BranchPolicyError):
                load_branch_name_policy(self.root)

if __name__ == "__main__":
    unittest.main()
