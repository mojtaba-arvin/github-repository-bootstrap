from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "tests/fixtures/gateway-request-v1.schema.json"
GATEWAY_REPOSITORY = "mojtaba-arvin/github-agent-gateway"
GATEWAY_SKILL_VERSION = "0.3.3"
BOOTSTRAP_TEMPLATE_SOURCE = "653aa7f005ee95a56cbf709ace7608cde36ac82a"
GATEWAY_REF = "8b0b156156411db9cc4ba964e71cbe420a0dc75a"
SCHEMA_BLOB_SHA = "fdc187eb8e39cbf139d4db69e296edfd389370dc"
SCHEMA_SHA256 = "d8a1e2d7a7a44cd1a7138d9ea5010bbb36917b220a53aa3f2109b047e494a3e9"


class GatewayPinnedRequestSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw_schema = SCHEMA_PATH.read_bytes()
        cls.schema = json.loads(cls.raw_schema)
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def test_fixture_is_a_content_pinned_gateway_v1_schema_and_config_lock_is_consistent(self):
        config = json.loads((ROOT / ".github/agent-gateway.json").read_text(encoding="utf-8"))
        lock = json.loads((ROOT / ".github/agent-gateway-skill.json").read_text(encoding="utf-8"))
        self.assertEqual(config["gateway_repository"], GATEWAY_REPOSITORY)
        self.assertEqual(config["gateway_ref"], GATEWAY_REF)
        self.assertEqual(config["gateway_skill_version"], GATEWAY_SKILL_VERSION)
        self.assertEqual(lock["source"]["repository_config"], ".github/agent-gateway.json")
        self.assertEqual(lock["source"]["ref_field"], "gateway_ref")
        self.assertEqual(lock["source"]["ref"], GATEWAY_REF)
        self.assertEqual(lock["version"], GATEWAY_SKILL_VERSION)
        self.assertEqual(lock["source"]["path"], "skills/github-agent-gateway/SKILL.md")
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["properties"]["request_id"]["pattern"], "^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")
        self.assertIn("rest.refs.delete", self.schema["properties"]["operation"]["enum"])
        self.assertIn("workflow.dispatch", self.schema["properties"]["operation"]["enum"])
        self.assertIn("rest.releases.publish_from_workflow", self.schema["properties"]["operation"]["enum"])
        self.assertIn("gateway.instance.qualify", self.schema["properties"]["operation"]["enum"])
        git_blob = hashlib.sha1(b"blob " + str(len(self.raw_schema)).encode("ascii") + b"\0" + self.raw_schema).hexdigest()
        self.assertEqual(git_blob, SCHEMA_BLOB_SHA)
        self.assertEqual(hashlib.sha256(self.raw_schema).hexdigest(), SCHEMA_SHA256)

    def test_gateway_v033_allows_current_source_for_template_updates_but_keeps_initial_adoption_allowlist(self):
        params = self.schema["allOf"][0]["then"]["properties"]["params"]["oneOf"]
        initial_preview = next(item for item in params if item["properties"]["operation"].get("const") == "preview")
        template_update_preview = next(item for item in params if item["properties"]["operation"].get("const") == "template_update_preview")
        self.assertEqual(initial_preview["properties"]["source_commit"]["const"], "f15d9003f51495a3998a972b7306a77f71852492")
        self.assertNotIn("const", template_update_preview["properties"]["source_commit"])
    def test_generated_ref_delete_envelope_passes_the_pinned_gateway_schema(self):
        envelope = {
            "schema_version": 1,
            "request_id": "bootstrap-ref-delete-20261211-174200-a1b2c3d4",
            "operation": "rest.refs.delete",
            "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
            "params": {
                "ref": "heads/obsolete-branch",
                "expected_sha": "1" * 40,
                "expected_default_branch_sha": "2" * 40,
                "lifecycle_disposition": "DELETE",
                "lifecycle_evidence": "Reviewed heads/obsolete-branch at " + "1" * 40 + "; no unique content or active dependencies remain.",
            },
        }
        self.validator.validate(envelope)

    def test_generated_batch_authorized_ref_delete_envelope_passes(self):
        envelope = {
            "schema_version": 1,
            "request_id": "bootstrap-batch-ref-delete-20261214-174200-a1b2c3d4",
            "operation": "rest.refs.delete",
            "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
            "params": {
                "ref": "heads/obsolete-branch",
                "expected_sha": "1" * 40,
                "expected_default_branch_sha": "2" * 40,
                "lifecycle_disposition": "DELETE",
                "lifecycle_evidence": "Reviewed heads/obsolete-branch at " + "1" * 40 + "; no unique content or active dependencies remain.",
                "confirm_no_linked_issue_work": True,
                "batch_authorization_issue_number": 563,
                "batch_authorization_sha256": "a" * 64,
                "batch_authorization_default_branch": "main",
            },
        }
        self.validator.validate(envelope)

    def test_batch_authorization_fields_must_be_supplied_as_a_complete_tuple(self):
        base = {
            "schema_version": 1,
            "request_id": "bootstrap-batch-ref-delete-20261214-174200-a1b2c3d4",
            "operation": "rest.refs.delete",
            "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
            "params": {
                "ref": "heads/obsolete-branch",
                "expected_sha": "1" * 40,
                "expected_default_branch_sha": "2" * 40,
                "lifecycle_disposition": "DELETE",
                "lifecycle_evidence": "Reviewed heads/obsolete-branch at " + "1" * 40 + "; no unique content or active dependencies remain.",
                "confirm_no_linked_issue_work": True,
                "batch_authorization_issue_number": 563,
                "batch_authorization_sha256": "a" * 64,
            },
        }
        with self.assertRaises(ValidationError):
            self.validator.validate(base)

    def test_generated_gateway_qualification_envelope_passes_the_pinned_schema(self):
        envelope = {
            "schema_version": 1,
            "request_id": "bootstrap-qualify-20261211-174200-a1b2c3d4",
            "operation": "gateway.instance.qualify",
            "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
            "params": {
                "instance_config": {
                    "schema_version": 1,
                    "gateway_repository": GATEWAY_REPOSITORY,
                    "gateway_repository_id": 1485549376,
                    "gateway_app_id": 6081322,
                    "gateway_ref": GATEWAY_REF,
                    "gateway_visibility": "public",
                    "gateway_skill_version": GATEWAY_SKILL_VERSION,
                },
                "required_permissions": {
                    "contents": "write",
                    "issues": "write",
                    "pull_requests": "read",
                },
            },
        }
        self.validator.validate(envelope)

    def test_existing_pr_template_update_preview_envelope_passes(self):
        envelope = {
            "schema_version": 1,
            "request_id": "prefetchguard-template-preview-dev18-existing-pr",
            "operation": "bootstrap.adoption",
            "target": {"repository": "mojtaba-arvin/prefetchguard"},
            "params": {
                "contract_version": 1,
                "operation": "template_update_preview",
                "source_commit": BOOTSTRAP_TEMPLATE_SOURCE,
                "existing_pr": {
                    "pull_request_number": 359,
                    "tracking_issue_number": 358,
                    "head_branch": "chore/issue-358-template-update-81f72f0ed35a",
                    "head_sha": "05f34a158bfe51c94133d769f335feaaca93b996",
                },
            },
        }
        self.validator.validate(envelope)

    def test_existing_pr_template_update_apply_envelope_passes(self):
        envelope = {
            "schema_version": 1,
            "request_id": "prefetchguard-template-apply-dev18-existing-pr",
            "operation": "bootstrap.adoption",
            "target": {"repository": "mojtaba-arvin/prefetchguard"},
            "params": {
                "contract_version": 1,
                "operation": "template_update_apply",
                "source_commit": BOOTSTRAP_TEMPLATE_SOURCE,
                "destination_base_sha": "9eaa000000000000000000000000000000000000",
                "plan_digest": "a" * 64,
                "idempotency_key": "prefetchguard-template-update-apply-dev19-20261212",
                "existing_pr": {
                    "pull_request_number": 359,
                    "tracking_issue_number": 358,
                    "head_branch": "chore/issue-358-template-update-81f72f0ed35a",
                    "head_sha": "05f34a158bfe51c94133d769f335feaaca93b996",
                },
            },
        }
        self.validator.validate(envelope)

    def test_repository_admin_audit_envelope_passes_the_pinned_gateway_schema(self):
        envelope = {
            "schema_version": 1,
            "request_id": "bootstrap-admin-audit-20261218-000001",
            "operation": "bootstrap.adoption",
            "target": {"repository": "mojtaba-arvin/health-monitoring-helmet"},
            "params": {
                "contract_version": 1,
                "operation": "repository_admin_audit",
                "merged_pr_number": 713,
                "merge_sha": "a" * 40,
            },
        }
        self.validator.validate(envelope)

    def test_timezone_offset_is_rejected_in_identifier_and_must_be_rebuilt(self):
        envelope = {
            "schema_version": 1,
            "request_id": "openstrategist-portfolio-20261211-1742+04:00",
            "operation": "rest.refs.delete",
            "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
            "params": {"ref": "heads/obsolete-branch", "expected_sha": "1" * 40},
        }
        with self.assertRaises(ValidationError):
            self.validator.validate(envelope)

    def test_unknown_operation_and_extra_envelope_fields_fail_closed(self):
        base = {
            "schema_version": 1,
            "request_id": "bootstrap-ref-delete-20261211-174200-a1b2c3d4",
            "operation": "not.registered",
            "target": {"repository": "mojtaba-arvin/github-repository-bootstrap"},
            "params": {},
        }
        with self.assertRaises(Exception):
            self.validator.validate(base)
        base["operation"] = "rest.refs.delete"
        base["actor_id"] = "6056661"
        with self.assertRaises(Exception):
            self.validator.validate(base)

    def test_skill_routing_fixtures_cover_every_gateway_preflight_outcome(self):
        fixture = json.loads((ROOT / "tests/fixtures/agent-skill-routing.json").read_text(encoding="utf-8"))
        cases = {item["id"]: item for item in fixture["cases"]}
        expected = {
            "gateway-required-operation": "classify-and-select-exact-registered-capability",
            "gateway-instance-from-config": "use-exact-configured-instance-and-pinned-ref",
            "gateway-invalid-timezone-id": "rebuild-id-before-inbox-write",
            "gateway-pinned-schema-unavailable": "fail-closed-without-inbox-issue",
            "gateway-request-rejected": "inspect-rejection-and-preserve-failure",
            "gateway-capability-missing": "report-missing-capability-no-alternate-api",
            "gateway-success-readback": "require-terminal-result-and-target-readback",
        }
        for case_id, behavior in expected.items():
            with self.subTest(case=case_id):
                self.assertEqual(cases[case_id]["expected_skills"], ["github-operation-routing"])
                self.assertEqual(cases[case_id]["expected_gateway_behavior"], behavior)


if __name__ == "__main__":
    unittest.main()
