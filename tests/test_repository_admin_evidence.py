from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "github-repository-bootstrap"))

from repository_admin_evidence import build_fleet_report, desired_delete_branch_on_merge, record_repository_admin_evidence


def manifest(delete_branch_on_merge=True):
    return {
        "repository": "mojtaba-arvin/resilient-delivery",
        "repository_administration": {
            "contract_version": 1,
            "desired": {
                "allow_auto_merge": True,
                "delete_branch_on_merge": delete_branch_on_merge,
                "merge_methods": "PRESERVE_EXISTING",
                "rulesets": "PRESERVE_EXISTING",
            },
            "observed": {
                "status": "NOT_OBSERVED",
                "observed_at": None,
                "settings": {
                    "allow_auto_merge": None,
                    "delete_branch_on_merge": None,
                    "allow_merge_commit": None,
                    "allow_rebase_merge": None,
                    "allow_squash_merge": None,
                },
                "rulesets": "UNVERIFIED",
            },
            "reconciliation": {
                "status": "NOT_REQUESTED",
                "gateway_operation": "NOT_APPLICABLE",
                "request_id": None,
                "readback": "NOT_ATTEMPTED",
            },
        },
    }


def audit(**overrides):
    value = {
        "repository": "mojtaba-arvin/resilient-delivery",
        "status": "MATCH",
        "audit_status": "OBSERVED",
        "merged_pr_number": 120,
        "merge_sha": "a" * 40,
        "request_id": "audit-resilient-delivery-01",
        "idempotency_key": "b" * 64,
        "observed_at": "2026-12-18T06:00:00Z",
        "manifest_blob_sha": "c" * 40,
        "target_repository_id": 123456,
        "gateway_sha": "d" * 40,
        "rulesets_sha256": "e" * 64,
        "branch_protection_state": "NOT_CONFIGURED",
        "rulesets": "PRESERVED",
        "settings": {
            "allow_auto_merge": True,
            "delete_branch_on_merge": True,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "allow_squash_merge": True,
        },
    }
    value.update(overrides)
    return value


class RepositoryAdminEvidenceTests(unittest.TestCase):
    def test_branch_deletion_policy_helper_defaults_true_and_preserves_false(self):
        self.assertIs(desired_delete_branch_on_merge({"repository": "example/repo"}), True)
        self.assertIs(desired_delete_branch_on_merge(manifest()), True)
        self.assertIs(desired_delete_branch_on_merge(manifest(False)), False)

    def test_branch_deletion_policy_helper_rejects_non_boolean_override(self):
        invalid = manifest()
        invalid["repository_administration"]["desired"]["delete_branch_on_merge"] = "false"
        with self.assertRaisesRegex(ValueError, "must be a boolean"):
            desired_delete_branch_on_merge(invalid)

    def test_false_branch_deletion_override_records_not_requested_when_observed_matches(self):
        settings = audit()["settings"] | {"delete_branch_on_merge": False}
        result = record_repository_admin_evidence(
            manifest(False), audit(status="MATCH", settings=settings)
        )
        admin = result["repository_administration"]
        self.assertEqual(admin["reconciliation"]["status"], "NOT_REQUESTED")
        self.assertEqual(admin["reconciliation"]["readback"], "MATCH")
        self.assertIs(admin["observed"]["settings"]["delete_branch_on_merge"], False)

    def test_false_branch_deletion_override_mismatch_requires_update(self):
        result = record_repository_admin_evidence(
            manifest(False), audit(status="MATCH")
        )
        admin = result["repository_administration"]
        self.assertEqual(admin["reconciliation"]["status"], "NEEDS_UPDATE")
        self.assertEqual(admin["reconciliation"]["readback"], "MISMATCH")

    def test_same_audit_recomputes_when_desired_branch_policy_changes(self):
        original = record_repository_admin_evidence(manifest(), audit())
        changed = manifest(False)
        changed["repository_administration"]["observed"] = copy.deepcopy(
            original["repository_administration"]["observed"]
        )
        changed["repository_administration"]["reconciliation"] = copy.deepcopy(
            original["repository_administration"]["reconciliation"]
        )
        result = record_repository_admin_evidence(changed, audit())
        admin = result["repository_administration"]
        self.assertEqual(admin["reconciliation"]["status"], "NEEDS_UPDATE")
        self.assertEqual(admin["reconciliation"]["readback"], "MISMATCH")

    def test_false_branch_deletion_override_can_be_applied_verified_with_auto_merge(self):
        settings = audit()["settings"] | {"allow_auto_merge": False, "delete_branch_on_merge": False}
        gh024 = {
            "request_id": "gh024-resilient-delivery-false-override",
            "issue_number": 8085,
            "terminal_status": "ok",
            "run_url": "https://github.com/example/run/3",
            "result_url": "https://github.com/example/issue/3#issuecomment-3",
            "result_sha256": "f" * 64,
            "readback_value": True,
            "readback_at": "2026-12-18T06:01:00Z",
            "authorization_issue_number": 747,
            "data": {"verified": True, "allow_auto_merge": True},
        }
        result = record_repository_admin_evidence(
            manifest(False), audit(status="NEEDS_UPDATE", settings=settings), gh024
        )
        admin = result["repository_administration"]
        self.assertEqual(admin["reconciliation"]["status"], "APPLIED_VERIFIED")
        self.assertEqual(admin["reconciliation"]["readback"], "MATCH")
        self.assertIs(admin["observed"]["settings"]["delete_branch_on_merge"], False)

    def test_mismatched_branch_deletion_policy_never_becomes_applied_verified(self):
        gh024 = {
            "request_id": "gh024-resilient-delivery-policy-mismatch",
            "issue_number": 8086,
            "terminal_status": "ok",
            "run_url": "https://github.com/example/run/4",
            "result_url": "https://github.com/example/issue/4#issuecomment-4",
            "result_sha256": "f" * 64,
            "readback_value": True,
            "readback_at": "2026-12-18T06:01:00Z",
            "authorization_issue_number": 747,
            "data": {"verified": True, "allow_auto_merge": True},
        }
        result = record_repository_admin_evidence(
            manifest(False), audit(status="NEEDS_UPDATE"), gh024
        )
        self.assertEqual(result["repository_administration"]["reconciliation"]["status"], "UNKNOWN")

    def test_desired_branch_deletion_policy_must_be_boolean(self):
        invalid = manifest()
        invalid["repository_administration"]["desired"]["delete_branch_on_merge"] = "false"
        with self.assertRaisesRegex(ValueError, "supported baseline"):
            record_repository_admin_evidence(invalid, audit())

    def test_existing_true_settings_record_observed_without_mutation(self):
        original = manifest()
        result = record_repository_admin_evidence(original, audit())
        self.assertEqual(original["repository_administration"]["observed"]["status"], "NOT_OBSERVED")
        admin = result["repository_administration"]
        self.assertEqual(admin["observed"]["status"], "OBSERVED")
        self.assertEqual(admin["observed"]["evidence"]["source_merged_pr_number"], 120)
        self.assertEqual(admin["reconciliation"]["status"], "NOT_REQUESTED")
        self.assertEqual(admin["reconciliation"]["gateway_operation"], "NOT_APPLICABLE")
        self.assertEqual(admin["reconciliation"]["readback"], "MATCH")

    def test_applied_verified_requires_terminal_success_and_true_readback(self):
        gh024 = {
            "request_id": "gh024-resilient-delivery-01",
            "issue_number": 8081,
            "terminal_status": "ok",
            "run_url": "https://github.com/example/run/1",
            "result_url": "https://github.com/example/issue/1#issuecomment-1",
            "result_sha256": "f" * 64,
            "readback_value": True,
            "readback_at": "2026-12-18T06:01:00Z",
            "authorization_issue_number": 747,
            "data": {"verified": True, "allow_auto_merge": True},
        }
        result = record_repository_admin_evidence(manifest(), audit(), gh024)
        self.assertEqual(result["repository_administration"]["reconciliation"]["status"], "APPLIED_VERIFIED")
        self.assertEqual(result["repository_administration"]["reconciliation"]["terminal_evidence"]["terminal_status"], "ok")

    def test_authorized_gh024_can_verify_false_to_true_transition(self):
        settings = audit()["settings"] | {"allow_auto_merge": False}
        gh024 = {
            "request_id": "gh024-resilient-delivery-transition",
            "issue_number": 8082,
            "terminal_status": "ok",
            "run_url": "https://github.com/example/run/2",
            "result_url": "https://github.com/example/issue/2#issuecomment-2",
            "result_sha256": "f" * 64,
            "readback_value": True,
            "readback_at": "2026-12-18T06:01:00Z",
            "authorization_issue_number": 747,
            "data": {"verified": True, "allow_auto_merge": True},
        }
        result = record_repository_admin_evidence(
            manifest(), audit(status="NEEDS_UPDATE", settings=settings), gh024
        )
        self.assertEqual(result["repository_administration"]["reconciliation"]["status"], "APPLIED_VERIFIED")
        self.assertEqual(result["repository_administration"]["reconciliation"]["readback"], "MATCH")

    def test_failed_gh024_never_becomes_applied_verified_even_when_readback_is_true(self):
        gh024 = {
            "request_id": "gh024-failed-01",
            "issue_number": 8084,
            "terminal_status": "failed",
            "run_url": None,
            "result_url": "https://github.com/example/issue/8084",
            "result_sha256": "f" * 64,
            "readback_value": True,
            "readback_at": "2026-12-18T06:01:00Z",
            "authorization_issue_number": 747,
            "data": {"verified": False, "allow_auto_merge": False},
        }
        result = record_repository_admin_evidence(manifest(), audit(), gh024)
        self.assertEqual(result["repository_administration"]["reconciliation"]["status"], "UNKNOWN")
        self.assertEqual(result["repository_administration"]["reconciliation"]["readback"], "MATCH")

    def test_false_setting_without_authorization_waits_for_explicit_approval(self):
        settings = audit()["settings"] | {"allow_auto_merge": False}
        result = record_repository_admin_evidence(manifest(), audit(status="NEEDS_UPDATE", settings=settings))
        self.assertEqual(result["repository_administration"]["reconciliation"]["status"], "AWAITING_ADMIN_AUTHORIZATION")
        self.assertEqual(result["repository_administration"]["reconciliation"]["readback"], "MISMATCH")

    def test_audit_retry_is_idempotent_and_different_request_is_rejected(self):
        first = record_repository_admin_evidence(manifest(), audit())
        retry = record_repository_admin_evidence(first, audit())
        self.assertEqual(first, retry)
        with self.assertRaisesRegex(ValueError, "different audit request"):
            record_repository_admin_evidence(first, audit(request_id="audit-retry-02", idempotency_key="9" * 64))

    def test_audit_must_bind_exact_target(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            record_repository_admin_evidence(manifest(), audit(repository="mojtaba-arvin/other"))

    def test_audit_requires_complete_immutable_identifiers(self):
        with self.assertRaisesRegex(ValueError, "manifest_blob_sha"):
            record_repository_admin_evidence(manifest(), audit(manifest_blob_sha=None))

    def test_applied_verified_rejects_malformed_terminal_digest(self):
        gh024 = {
            "request_id": "gh024-invalid-digest",
            "issue_number": 8081,
            "terminal_status": "ok",
            "run_url": "https://github.com/example/run/1",
            "result_url": "https://github.com/example/issue/1#issuecomment-1",
            "result_sha256": "z" * 64,
            "readback_value": True,
            "readback_at": "2026-12-18T06:01:00Z",
            "authorization_issue_number": 747,
            "data": {"verified": True, "allow_auto_merge": True},
        }
        result = record_repository_admin_evidence(manifest(), audit(), gh024)
        self.assertEqual(result["repository_administration"]["reconciliation"]["status"], "UNKNOWN")

    def test_fleet_report_enumerates_missing_targets_and_rejects_duplicate_manifests(self):
        current = record_repository_admin_evidence(manifest(), audit())
        report = build_fleet_report(
            ["mojtaba-arvin/resilient-delivery", "mojtaba-arvin/health-monitoring-helmet"],
            [current],
            generated_at="2026-12-18T06:02:00Z",
            source_commit="a" * 40,
        )
        self.assertEqual(len(report["targets"]), 2)
        self.assertEqual(report["targets"][0]["status"], "OBSERVED")
        self.assertEqual(report["targets"][1], {"repository": "mojtaba-arvin/health-monitoring-helmet", "status": "NOT_RECORDED"})
        with self.assertRaisesRegex(ValueError, "duplicate manifest"):
            build_fleet_report(
                ["mojtaba-arvin/resilient-delivery"],
                [current, copy.deepcopy(current)],
                generated_at="2026-12-18T06:02:00Z",
                source_commit="a" * 40,
            )

    def test_legacy_audit_is_persisted_without_inventing_desired_state(self):
        legacy = {"repository": "mojtaba-arvin/resilient-delivery", "schema_version": 2}
        result = record_repository_admin_evidence(
            legacy,
            audit(status="NOT_CONFIGURED", audit_status="NOT_CONFIGURED"),
        )
        admin = result["repository_administration"]
        self.assertIsNone(admin["desired"])
        self.assertEqual(admin["observed"]["status"], "NOT_CONFIGURED")
        self.assertEqual(admin["observed"]["settings"]["allow_auto_merge"], True)
        self.assertEqual(admin["reconciliation"]["status"], "NOT_REQUESTED")

    def test_fleet_report_reports_legacy_manifest_without_admin_contract(self):
        legacy = {"repository": "mojtaba-arvin/resilient-delivery", "schema_version": 2}
        report = build_fleet_report(
            ["mojtaba-arvin/resilient-delivery"],
            [legacy],
            generated_at="2026-12-18T06:02:00Z",
            source_commit="a" * 40,
        )
        self.assertEqual(report["targets"][0]["status"], "NOT_CONFIGURED")
        self.assertIsNone(report["targets"][0]["desired"])

    def test_fleet_report_rejects_unconfigured_manifest(self):
        other = copy.deepcopy(manifest())
        other["repository"] = "mojtaba-arvin/unconfigured"
        with self.assertRaisesRegex(ValueError, "unconfigured repositories"):
            build_fleet_report(
                ["mojtaba-arvin/resilient-delivery"],
                [other],
                generated_at="2026-12-18T06:02:00Z",
                source_commit="a" * 40,
            )


if __name__ == "__main__":
    unittest.main()
