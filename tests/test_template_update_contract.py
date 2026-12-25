from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from github_api_client import current_github_api_client
import template_update
from template_update import branch_tree_matches_plan
from template_update_contract import (
    apply_template_update,
    idempotency_key_for_preview,
    preview_template_update,
)


class FakeClient:
    def __init__(self):
        self.calls = []

    def graphql(self, query, variables):
        self.calls.append(("graphql", query, variables))
        return {}

    def rest(self, method, endpoint, payload=None):
        self.calls.append((method, endpoint, payload))
        return {}


class TemplateUpdateContractTests(unittest.TestCase):
    def test_reconciliation_bases_are_loaded_from_destination_tree(self):
        manifest = {
            "desired_state": {
                "managed_paths": {
                    "bootstrap-manifest.schema.json": {
                        "reconciliation": {
                            "base_source_path": "migration-bases/bootstrap-manifest-schema-v2.json"
                        }
                    },
                    "missing.txt": {
                        "reconciliation": {"base_source_path": "migration-bases/missing.json"}
                    },
                }
            }
        }
        self.assertEqual(
            template_update.reconciliation_base_paths(manifest),
            {
                "migration-bases/bootstrap-manifest-schema-v2.json",
                "migration-bases/missing.json",
            },
        )
        destination_tree = {
            "migration-bases/bootstrap-manifest-schema-v2.json": {
                "type": "blob", "mode": "100644", "sha": "7" * 40
            }
        }
        with patch(
            "template_update.decode_blob",
            return_value=b"destination-snapshot-base",
        ) as decode:
            bases = template_update.load_reconciliation_bases(
                self.target, manifest, destination_tree, {}
            )

        self.assertEqual(
            bases,
            {"bootstrap-manifest.schema.json": b"destination-snapshot-base"},
        )
        decode.assert_called_once_with(
            self.target,
            destination_tree["migration-bases/bootstrap-manifest-schema-v2.json"],
            {},
        )

    def setUp(self):
        self.client = FakeClient()
        self.gateway_child = {"schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY"}
        self.target = "example/consumer"
        self.source = "mojtaba-arvin/github-repository-bootstrap"
        self.source_sha = "a" * 40
        self.base_sha = "b" * 40
        self.digest = "c" * 64
        self.plan = {
            "status": "READY",
            "plan_id": self.digest,
            "destination_base_sha": self.base_sha,
            "changed_paths": ["bootstrap-manifest.json", ".github/workflows/test.yml"],
            "no_writes": True,
            "writes_performed": False,
        }

    def test_self_adoption_plan_changes_manifest_only_and_preserves_managed_paths(self):
        target_manifest = {
            "desired_state": {
                "managed_paths": {
                    "bootstrap-manifest.schema.json": {
                        "owner": "bootstrap-managed",
                        "reconciliation": {"migration_id": "update-policy-v1"},
                    }
                }
            },
            "applied_state": {"status": "APPLIED", "operations": [{"kind": "prior"}]},
            "template_provenance": {"status": "PREVIOUS"},
        }
        plan = template_update.build_self_adoption_manifest_only_plan(
            target_manifest,
            source_repository="mojtaba-arvin/github-repository-bootstrap",
            source_commit="a" * 40,
            destination_base_sha="b" * 40,
        )
        self.assertEqual(plan["status"], "READY")
        self.assertEqual(plan["operations"], [])
        self.assertEqual(plan["conflicts"], [])
        self.assertEqual(plan["changed_paths"], ["bootstrap-manifest.json"])
        self.assertEqual(plan["updated_manifest"]["desired_state"], target_manifest["desired_state"])
        self.assertEqual(
            plan["updated_manifest"]["applied_state"]["operations"],
            target_manifest["applied_state"]["operations"],
        )
        self.assertEqual(plan["updated_manifest"]["applied_state"]["source_commit"], "a" * 40)
        self.assertEqual(plan["updated_manifest"]["applied_state"]["destination_base_sha"], "b" * 40)

    def test_self_adoption_requires_candidate_to_be_ancestor_of_destination_base(self):
        root = Path("/tmp/bootstrap-self-adoption-test")
        candidate = "a" * 40
        destination = "b" * 40
        with patch(
            "template_update.run_source_git",
            return_value=SimpleNamespace(returncode=0),
        ) as git:
            template_update.verify_self_adoption_candidate_in_destination(root, candidate, destination)
        git.assert_called_once_with(
            root, "merge-base", "--is-ancestor", candidate, destination, check=False
        )
        with patch(
            "template_update.run_source_git",
            return_value=SimpleNamespace(returncode=1),
        ):
            with self.assertRaisesRegex(ValueError, "SELF_ADOPTION_CANDIDATE_NOT_IN_DESTINATION"):
                template_update.verify_self_adoption_candidate_in_destination(root, candidate, destination)

    def ready_preview(self):
        return {
            "schema_version": 1,
            "status": "READY",
            "target_repository": self.target,
            "source_repository": self.source,
            "source_commit": self.source_sha,
            "destination_base_sha": self.base_sha,
            "plan_digest": self.digest,
            "plan": dict(self.plan),
            "no_writes": True,
            "writes_performed": False,
        }

    def test_readback_requires_exact_git_modes_as_well_as_blob_content(self):
        path = ".github/scripts/check.sh"
        content = b"#!/bin/sh\necho ok\n"
        entries = {path: {"type": "blob", "mode": "100755"}}
        self.assertTrue(branch_tree_matches_plan(
            "b" * 40, "b" * 40, {path: content}, {path: "100755"}, entries, {path: content}
        ))
        self.assertFalse(branch_tree_matches_plan(
            "b" * 40, "b" * 40, {path: content}, {path: "100644"}, entries, {path: content}
        ))
        self.assertFalse(branch_tree_matches_plan(
            "c" * 40, "b" * 40, {path: content}, {path: "100755"}, entries, {path: content}
        ))

    def test_preview_injects_client_and_enforces_read_only_result(self):
        def engine(*args, **kwargs):
            self.assertIs(current_github_api_client(), self.client)
            self.assertTrue(kwargs["preview_only"])
            self.assertIs(kwargs["gateway_child_result"], self.gateway_child)
            return dict(self.plan)

        with patch("template_update_contract.create_update_pr", side_effect=engine):
            preview = preview_template_update(
                target_repository=self.target,
                source_repository=self.source,
                source_commit=self.source_sha,
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
            )
        self.assertEqual(preview["status"], "READY")
        self.assertEqual(preview["plan_digest"], self.digest)
        self.assertEqual(preview["destination_base_sha"], self.base_sha)
        self.assertEqual(preview["changed_paths"], sorted(self.plan["changed_paths"]))
        self.assertTrue(preview["no_writes"])
        self.assertFalse(preview["writes_performed"])
        self.assertEqual(preview["idempotency_key"], idempotency_key_for_preview(preview))

    def test_non_ready_preview_outcomes_are_explicitly_read_only(self):
        manifest = {
            "schema_version": 2,
            "desired_state": {"managed_paths": {}, "components": {"github-agent-gateway": {"source_commit": "a" * 40}, "github-repository-bootstrap": {"version": "1.0.5"}}},
        }
        source_documents = {
            "bootstrap-manifest.json": manifest,
            "bootstrap-manifest.schema.json": {},
            "component-compatibility.json": {},
            "component-compatibility.schema.json": {},
        }
        target_manifest = {
            **manifest,
            "desired_state": {
                **manifest["desired_state"],
                "managed_paths": {
                    "bootstrap-manifest.schema.json": {
                        "owner": "bootstrap-managed",
                        "source_path": "bootstrap-manifest.schema.json",
                        "reconciliation": {
                            "version": 1,
                            "migration_id": "update-policy-v1",
                            "base_source_path": "migration-bases/bootstrap-manifest-schema-v2.json",
                            "base_sha256": "7" * 64,
                        },
                    }
                },
            },
        }
        source_snapshot = {"defaultBranchRef": {"name": "main"}}
        target_snapshot = {
            "isArchived": False,
            "isDisabled": False,
            "defaultBranchRef": {"name": "main", "target": {"oid": self.base_sha}},
        }
        target_tree = {
            "bootstrap-manifest.json": {"type": "blob", "mode": "100644", "sha": "d" * 40},
            "bootstrap-manifest.schema.json": {"type": "blob", "mode": "100644", "sha": "1" * 40},
            "component-compatibility.json": {"type": "blob", "mode": "100644", "sha": "2" * 40},
            "component-compatibility.schema.json": {"type": "blob", "mode": "100644", "sha": "3" * 40},
            "AGENTS.md": {"type": "blob", "mode": "100644", "sha": "e" * 40},
            "migration-bases/bootstrap-manifest-schema-v2.json": {"type": "blob", "mode": "100644", "sha": "4" * 40},
        }
        target_documents = {
            "bootstrap-manifest.json": target_manifest,
            "bootstrap-manifest.schema.json": {"schema_revision": "destination"},
            "component-compatibility.json": {"matrix_revision": "destination"},
            "component-compatibility.schema.json": {"matrix_schema_revision": "destination"},
        }

        for status in ("BLOCKED", "NOOP"):
            with self.subTest(status=status):
                self.client.calls.clear()
                plan = {
                    "status": status,
                    "destination_base_sha": self.base_sha,
                    "target_base_sha": self.base_sha,
                    "operations": [],
                    "no_writes": True,
                    "writes_performed": False,
                    "error_codes": ["MANAGED_PATH_DRIFT"] if status == "BLOCKED" else [],
                    "conflicts": [{"path": "managed.txt", "reason": "MANAGED_PATH_DRIFT"}]
                    if status == "BLOCKED" else [],
                    "updated_manifest": manifest,
                }
                with (
                    patch("template_update.verify_source_checkout", return_value=ROOT),
                    patch("template_update.repository_snapshot",
                          side_effect=[source_snapshot, target_snapshot]),
                    patch(
                        "template_update.local_source_tree_map",
                        return_value=("c" * 40, {"VERSION": {"type": "blob", "mode": "100644", "sha": "1" * 40}}),
                    ),
                    patch("template_update.decode_local_source_blob", return_value=b"1.0.5"),
                    patch("template_update.load_local_source_json",
                          side_effect=lambda _root, _tree, path, _cache: source_documents[path]),
                    patch("template_update.tree_map", return_value=("f" * 40, target_tree)),
                    patch(
                        "template_update.load_json_blob",
                        side_effect=lambda _repo, _tree, path, _cache: target_documents[path],
                    ),
                    patch("template_update.validate_contract") as validate_contract,
                    patch("template_update.gateway_component_pinned", return_value=True),
                    patch("template_update.gateway_child_plan_enabled", return_value=False),
                    patch(
                        "template_update.decode_blob",
                        side_effect=lambda _repo, entry, _cache: (
                            b"BASE_CONTENT" if entry.get("sha") == "4" * 40 else b"# Consumer guidance\n"
                        ),
                    ),
                    patch("template_update.plan_update", return_value=plan),
                    patch("template_update.merge_source_components", return_value=manifest),
                    patch("template_update_contract.create_update_pr", return_value=plan),
                ):
                    preview = preview_template_update(
                        target_repository=self.target,
                        source_repository=self.source,
                        source_commit=self.source_sha,
                        source_root=ROOT,
                        github_api_client=self.client,
                        gateway_child_result=self.gateway_child,
                    )

                self.assertEqual(preview["status"], status)
                self.assertEqual(preview["destination_base_sha"], self.base_sha)
                if status == "BLOCKED":
                    self.assertEqual(preview["error_code"], "MANAGED_PATH_DRIFT")
                    self.assertEqual(preview["error_codes"], ["MANAGED_PATH_DRIFT"])
                    self.assertEqual(preview["conflicts"], [{"reason": "MANAGED_PATH_DRIFT"}])
                    self.assertNotIn("path", preview["conflicts"][0])
                else:
                    self.assertNotIn("error_code", preview)
                    self.assertEqual(preview["conflicts"], [])
                self.assertTrue(preview["no_writes"])
                self.assertFalse(preview["writes_performed"])
                self.assertEqual(self.client.calls, [])

    def test_blocked_preview_without_reason_codes_has_safe_fallback(self):
        plan = {
            "status": "BLOCKED",
            "destination_base_sha": self.base_sha,
            "changed_paths": [],
            "operations": [],
            "conflicts": [],
            "no_writes": True,
            "writes_performed": False,
        }
        with patch("template_update_contract.create_update_pr", return_value=plan):
            preview = preview_template_update(
                target_repository=self.target,
                source_repository=self.source,
                source_commit=self.source_sha,
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
            )
        self.assertEqual(preview["error_code"], "BLOCKED_UNCLASSIFIED_PLAN")
        self.assertEqual(preview["conflicts"], [])
        self.assertTrue(preview["no_writes"])
        self.assertFalse(preview["writes_performed"])

    def test_preview_requires_gateway_child_before_calling_engine(self):
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "Gateway BOOTSTRAP_CHILD"):
                preview_template_update(
                    target_repository=self.target,
                    source_repository=self.source,
                    source_commit=self.source_sha,
                    source_root=ROOT,
                    github_api_client=self.client,
                )
        engine.assert_not_called()

    def test_preview_rejects_engine_write_contract_violation(self):
        bad = dict(self.plan, writes_performed=True)
        with patch("template_update_contract.create_update_pr", return_value=bad):
            with self.assertRaisesRegex(RuntimeError, "read-only contract"):
                preview_template_update(
                    target_repository=self.target,
                    source_repository=self.source,
                    source_commit=self.source_sha,
                    source_root=ROOT,
                    github_api_client=self.client,
                    gateway_child_result=self.gateway_child,
                )

    def test_non_ready_preview_outcomes_remain_explicitly_read_only(self):
        for status in ("BLOCKED", "NOOP"):
            with self.subTest(status=status):
                plan = {
                    "status": status,
                    "operations": [],
                    "conflicts": [],
                    "no_writes": True,
                    "writes_performed": False,
                }
                with patch("template_update_contract.create_update_pr", return_value=plan) as engine:
                    preview = preview_template_update(
                        target_repository=self.target,
                        source_repository=self.source,
                        source_commit=self.source_sha,
                        source_root=ROOT,
                        github_api_client=self.client,
                        gateway_child_result=self.gateway_child,
                    )
                self.assertEqual(preview["status"], status)
                self.assertTrue(preview["no_writes"])
                self.assertFalse(preview["writes_performed"])
                self.assertEqual(preview["plan"], plan)
                self.assertEqual(engine.call_count, 1)
                self.assertTrue(engine.call_args.kwargs["preview_only"])

    def test_apply_recomputes_exact_preview_and_returns_verified_pr(self):
        preview = self.ready_preview()
        key = idempotency_key_for_preview(preview)
        applied = {
            "status": "PULL_REQUEST_CREATED",
            "pull_request_url": "https://github.com/example/consumer/pull/42",
            "pull_request_number": 42,
            "head_sha": "d" * 40,
            "verified_paths": ["bootstrap-manifest.json", ".github/workflows/test.yml"],
        }

        def engine(*args, **kwargs):
            self.assertIs(current_github_api_client(), self.client)
            self.assertEqual(kwargs["expected_plan_digest"], self.digest)
            self.assertEqual(kwargs["expected_destination_base_sha"], self.base_sha)
            self.assertIs(kwargs["gateway_child_result"], self.gateway_child)
            return applied

        with patch("template_update_contract.create_update_pr", side_effect=engine):
            result = apply_template_update(
                preview,
                idempotency_key=key,
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
            )
        self.assertEqual(result["status"], "PULL_REQUEST_CREATED")
        self.assertEqual(result["head_sha"], "d" * 40)
        self.assertEqual(result["pull_request_number"], 42)
        self.assertFalse(result["no_writes"])
        self.assertTrue(result["writes_performed"])

    def test_apply_rejects_changed_payload_with_old_idempotency_key(self):
        preview = self.ready_preview()
        key = idempotency_key_for_preview(preview)
        preview["destination_base_sha"] = "e" * 40
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "idempotency key"):
                apply_template_update(
                    preview, idempotency_key=key, source_root=ROOT,
                    github_api_client=self.client, gateway_child_result=self.gateway_child,
                )
        engine.assert_not_called()

    def test_apply_rejects_tampered_digest_or_non_ready_preview(self):
        preview = self.ready_preview()
        preview["plan"] = dict(self.plan, plan_id="f" * 64)
        with self.assertRaisesRegex(ValueError, "plan and top-level digest"):
            apply_template_update(
                preview, idempotency_key="unused", source_root=ROOT,
                github_api_client=self.client, gateway_child_result=self.gateway_child,
            )
        preview["plan"] = dict(self.plan)
        preview["status"] = "BLOCKED"
        with self.assertRaisesRegex(ValueError, "READY"):
            apply_template_update(
                preview, idempotency_key="unused", source_root=ROOT,
                github_api_client=self.client, gateway_child_result=self.gateway_child,
            )

    def test_apply_forwards_explicit_trusted_commit_identity(self):
        preview = self.ready_preview()
        identity = {"name": "Mojtaba Arvin", "email": "mojtaba@example.com"}
        applied = {
            "status": "PULL_REQUEST_CREATED",
            "pull_request_url": "https://github.com/example/consumer/pull/42",
            "pull_request_number": 42,
            "head_sha": "d" * 40,
            "verified_paths": ["bootstrap-manifest.json"],
        }
        with patch("template_update_contract.create_update_pr", return_value=applied) as engine:
            apply_template_update(
                preview,
                idempotency_key=idempotency_key_for_preview(preview),
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
                commit_identity=identity,
            )
        self.assertEqual(engine.call_args.kwargs["commit_identity"], identity)

    def test_apply_rejects_invalid_commit_identity_before_writes(self):
        preview = self.ready_preview()
        invalid = {"name": "Mojtaba", "email": "not-an-email"}
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "trusted commit identity"):
                apply_template_update(
                    preview,
                    idempotency_key=idempotency_key_for_preview(preview),
                    source_root=ROOT,
                    github_api_client=self.client,
                    gateway_child_result=self.gateway_child,
                    commit_identity=invalid,
                )
        engine.assert_not_called()

    def test_apply_requires_gateway_child_before_any_engine_call(self):
        preview = self.ready_preview()
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "Gateway BOOTSTRAP_CHILD"):
                apply_template_update(
                    preview,
                    idempotency_key=idempotency_key_for_preview(preview),
                    source_root=ROOT,
                    github_api_client=self.client,
                )
        engine.assert_not_called()


    def test_existing_pr_preview_binds_exact_issue_branch_and_head(self):
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397",
            "head_sha": "d" * 40,
        }
        binding = {
            **context,
            "base_branch": "develop",
            "destination_base_sha": self.base_sha,
            "merge_base_sha": "e" * 40,
            "pr_delta": [{"path": "AGENTS.md", "action": "merge", "mode": "100644", "sha256": "f" * 64}],
        }
        plan = {**self.plan, "existing_pr": binding}

        def engine(*args, **kwargs):
            self.assertEqual(kwargs["existing_pr_context"], context)
            return plan

        with patch("template_update_contract.create_update_pr", side_effect=engine):
            preview = preview_template_update(
                target_repository=self.target,
                source_repository=self.source,
                source_commit=self.source_sha,
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
                existing_pr_context=context,
            )
        self.assertEqual(preview["existing_pr_context"], context)
        self.assertEqual(preview["plan"]["existing_pr"], binding)
        self.assertEqual(preview["idempotency_key"], idempotency_key_for_preview(preview))

    def test_existing_pr_apply_updates_the_same_pr_and_marks_write(self):
        preview = self.ready_preview()
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption-46101c07f463",
            "head_sha": "d" * 40,
        }
        preview["existing_pr_context"] = context
        preview["plan"]["existing_pr"] = {
            **context,
            "base_branch": "develop",
            "destination_base_sha": self.base_sha,
            "merge_base_sha": "e" * 40,
            "pr_delta": [],
        }
        key = idempotency_key_for_preview(preview)
        applied = {
            "status": "EXISTING_PR_UPDATED",
            "pull_request_url": "https://github.com/example/consumer/pull/398",
            "pull_request_number": 398,
            "head_sha": "f" * 40,
            "verified_paths": ["AGENTS.md", "bootstrap-manifest.json"],
        }

        def engine(*args, **kwargs):
            self.assertEqual(kwargs["existing_pr_context"], context)
            self.assertEqual(kwargs["expected_plan_digest"], self.digest)
            return applied

        with patch("template_update_contract.create_update_pr", side_effect=engine):
            result = apply_template_update(
                preview,
                idempotency_key=key,
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
            )
        self.assertEqual(result["status"], "EXISTING_PR_UPDATED")
        self.assertEqual(result["pull_request_number"], 398)
        self.assertFalse(result["no_writes"])
        self.assertTrue(result["writes_performed"])

    def test_existing_pr_apply_rejects_context_tampering(self):
        preview = self.ready_preview()
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption-46101c07f463",
            "head_sha": "d" * 40,
        }
        preview["existing_pr_context"] = context
        preview["plan"]["existing_pr"] = {
            **context,
            "base_branch": "develop",
            "destination_base_sha": self.base_sha,
            "merge_base_sha": "e" * 40,
            "pr_delta": [],
        }
        preview["existing_pr_context"] = {**context, "head_sha": "a" * 40}
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "context does not match"):
                apply_template_update(
                    preview,
                    idempotency_key=idempotency_key_for_preview(preview),
                    source_root=ROOT,
                    github_api_client=self.client,
                    gateway_child_result=self.gateway_child,
                )
        engine.assert_not_called()



    def test_existing_pr_apply_replay_is_success_without_additional_writes(self):
        preview = self.ready_preview()
        context = {
            "pull_request_number": 398,
            "tracking_issue_number": 397,
            "head_branch": "chore/issue-397-bootstrap-adoption-46101c07f463",
            "head_sha": "d" * 40,
        }
        preview["existing_pr_context"] = context
        preview["plan"]["existing_pr"] = {
            **context,
            "base_branch": "develop",
            "destination_base_sha": self.base_sha,
            "merge_base_sha": "e" * 40,
            "pr_delta": [],
        }
        replay = {
            "status": "EXISTING_PR_ALREADY_UPDATED",
            "pull_request_url": "https://github.com/example/consumer/pull/398",
            "pull_request_number": 398,
            "head_sha": "f" * 40,
            "verified_paths": [],
            "no_writes": True,
            "writes_performed": False,
        }
        with patch("template_update_contract.create_update_pr", return_value=replay) as engine:
            result = apply_template_update(
                preview,
                idempotency_key=idempotency_key_for_preview(preview),
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
            )
        self.assertEqual(result["status"], "EXISTING_PR_ALREADY_UPDATED")
        self.assertTrue(result["no_writes"])
        self.assertFalse(result["writes_performed"])
        self.assertEqual(engine.call_args.kwargs["idempotency_key"], idempotency_key_for_preview(preview))


    def test_pending_work_template_uses_job_level_writer_queue(self):
        for name in ("pending-actions.yml", "pending-actions-manual.yml"):
            workflow = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            workflow_header = workflow.split("\njobs:", 1)[0]
            self.assertNotIn("\nconcurrency:", workflow_header, name)
            self.assertIn(
                "    concurrency:\n"
                "      group: pending-actions-${{ github.repository }}\n"
                "      queue: single\n"
                "      cancel-in-progress: false\n",
                workflow,
                name,
            )

        actionlint_doc = (ROOT / ".agents/skills/ci-optimization/references/actionlint-concurrency-queue.md").read_text(encoding="utf-8")
        recovery_doc = (ROOT / "docs/architecture/pending-work-recovery.md").read_text(encoding="utf-8")
        for document in (actionlint_doc, recovery_doc):
            self.assertIn("job-level", document)
            self.assertIn("workflow-level", document)
            self.assertIn("cancel-in-progress: true", document)


if __name__ == "__main__":
    unittest.main()
