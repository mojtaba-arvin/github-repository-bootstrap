from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from github_api_client import current_github_api_client
from template_update_contract import (
    apply_template_update,
    idempotency_key_for_preview,
    preview_template_update,
)


class FakeClient:
    def graphql(self, query, variables):
        return {}

    def rest(self, method, endpoint, payload=None):
        return {}


class TemplateUpdateContractTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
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

    def test_preview_injects_client_and_enforces_read_only_result(self):
        def engine(*args, **kwargs):
            self.assertIs(current_github_api_client(), self.client)
            self.assertTrue(kwargs["preview_only"])
            return dict(self.plan)

        with patch("template_update_contract.create_update_pr", side_effect=engine):
            preview = preview_template_update(
                target_repository=self.target,
                source_repository=self.source,
                source_commit=self.source_sha,
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result={"schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY"},
            )
        self.assertEqual(preview["status"], "READY")
        self.assertEqual(preview["plan_digest"], self.digest)
        self.assertEqual(preview["destination_base_sha"], self.base_sha)
        self.assertEqual(preview["changed_paths"], sorted(self.plan["changed_paths"]))
        self.assertTrue(preview["no_writes"])
        self.assertFalse(preview["writes_performed"])
        self.assertEqual(preview["idempotency_key"], idempotency_key_for_preview(preview))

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
                    gateway_child_result={"schema_version": 1, "mode": "BOOTSTRAP_CHILD", "status": "READY"},
                )

    def test_apply_recomputes_exact_preview_and_returns_verified_pr(self):
        preview = preview_template_update(
            target_repository=self.target,
            source_repository=self.source,
            source_commit=self.source_sha,
            source_root=ROOT,
            github_api_client=self.client,
        {
            "schema_version": 1, "status": "READY",
            "target_repository": self.target, "source_repository": self.source,
            "source_commit": self.source_sha, "destination_base_sha": self.base_sha,
            "plan_digest": self.digest, "plan": dict(self.plan),
            "no_writes": True, "writes_performed": False,
        }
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
            return applied

        with patch("template_update_contract.create_update_pr", side_effect=engine):
            result = apply_template_update(
                preview, idempotency_key=key, source_root=ROOT,
                github_api_client=self.client,
            )
        self.assertEqual(result["status"], "PULL_REQUEST_CREATED")
        self.assertEqual(result["head_sha"], "d" * 40)
        self.assertEqual(result["pull_request_number"], 42)
        self.assertFalse(result["no_writes"])
        self.assertTrue(result["writes_performed"])

    def test_apply_rejects_changed_payload_with_old_idempotency_key(self):
        preview = {
            "schema_version": 1, "status": "READY",
            "target_repository": self.target, "source_repository": self.source,
            "source_commit": self.source_sha, "destination_base_sha": self.base_sha,
            "plan_digest": self.digest, "plan": dict(self.plan),
            "no_writes": True, "writes_performed": False,
        }
        key = idempotency_key_for_preview(preview)
        preview["destination_base_sha"] = "e" * 40
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "idempotency key"):
                apply_template_update(
                    preview, idempotency_key=key, source_root=ROOT,
                    github_api_client=self.client,
                )
        engine.assert_not_called()

    def test_apply_rejects_tampered_digest_or_non_ready_preview(self):
        preview = {
            "schema_version": 1, "status": "READY",
            "target_repository": self.target, "source_repository": self.source,
            "source_commit": self.source_sha, "destination_base_sha": self.base_sha,
            "plan_digest": self.digest, "plan": dict(self.plan, plan_id="f" * 64),
            "no_writes": True, "writes_performed": False,
        }
        with self.assertRaisesRegex(ValueError, "plan and top-level digest"):
            apply_template_update(
                preview, idempotency_key="unused", source_root=ROOT,
                github_api_client=self.client,
            )
        preview["plan"] = dict(self.plan)
        preview["status"] = "BLOCKED"
        with self.assertRaisesRegex(ValueError, "READY"):
            apply_template_update(
                preview, idempotency_key="unused", source_root=ROOT,
                github_api_client=self.client,
            )


if __name__ == "__main__":
    unittest.main()
