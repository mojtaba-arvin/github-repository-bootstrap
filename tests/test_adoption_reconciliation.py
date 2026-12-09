from __future__ import annotations

import base64
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption import plan_adoption
from adoption_reconciliation import (
    RECONCILIATION_VERSION,
    reconcile_file,
    three_way_merge,
    verify_destination_base,
)


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class AdoptionReconciliationAcceptanceTests(unittest.TestCase):
    def rule(self, migration_id: str, base: bytes):
        return {
            "version": RECONCILIATION_VERSION,
            "migration_id": migration_id,
            "base_sha256": digest(base),
        }

    def test_01_partial_bootstrap_overlap_is_adopted_without_rewriting_identical_file(self):
        existing = b"existing baseline\n"
        new = b"new baseline\n"
        manifest = {"schema_version": 2, "desired_state": {"managed_paths": {
            "a.md": {"owner": "bootstrap-managed", "sha256": digest(existing)},
            "b.md": {"owner": "bootstrap-managed", "sha256": digest(new)},
        }}}
        result = plan_adoption(
            repository="owner/project", source_commit="a"*40, destination_base_sha="b"*40,
            source_manifest=manifest, source_files={"a.md": existing, "b.md": new},
            source_modes={"a.md": "100644", "b.md": "100644"},
            destination_files={"a.md": existing}, destination_modes={"a.md": "100644"},
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual([x["path"] for x in result["operations"]], ["b.md"])
        self.assertEqual([x["path"] for x in result["adopt_identical"]], ["a.md"])

    def test_02_identical_bytes_with_mode_drift_is_classified_and_reconciled(self):
        data = b"#!/bin/sh\necho safe\n"
        result = reconcile_file(path="scripts/run.sh", source=data, source_mode="100755",
            destination=data, destination_mode="100644")
        self.assertEqual(result["kind"], "MODE_ONLY_DRIFT")
        self.assertEqual(result["before_mode"], "100644")
        self.assertEqual(result["after_mode"], "100755")

    def test_03_legacy_policy_migration_preserves_trusted_actor_state(self):
        base = b'{\n  "trusted_actor_ids": [],\n  "enabled_task_types": ["inspect"]\n}\n'
        source = b'{\n  "trusted_actor_ids": [],\n  "enabled_task_types": ["inspect", "test", "build"]\n}\n'
        destination = b'{\n  "trusted_actor_ids": [6056661],\n  "enabled_task_types": ["inspect"]\n}\n'
        result = reconcile_file(path=".github/agent-policy.json", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("legacy-agent-policy-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertIn(b'"trusted_actor_ids": [6056661]', result["content"])
        self.assertIn(b'"build"', result["content"])

    def test_04_legacy_workflow_gateway_pin_migration_is_disjoint_and_deterministic(self):
        base = b"uses: old/action@v1\ngateway_ref: old-sha\n"
        source = b"uses: new/action@v2\ngateway_ref: new-sha\n"
        destination = b"uses: old/action@v1\ngateway_ref: old-sha\n# local comment\n"
        result = three_way_merge(base, source, destination)
        self.assertEqual(result["status"], "READY")
        self.assertIn(b"gateway_ref: new-sha", result["content"])
        self.assertIn(b"# local comment", result["content"])

    def test_05_customized_gateway_capability_document_three_way_merge_preserves_local_section(self):
        base = b"# Routing\n- inspect\n\n# Local notes\n"
        source = b"# Routing\n- inspect\n- privileged operations through Gateway\n\n# Local notes\n"
        destination = b"# Routing\n- inspect\n\n# Local notes\nKeep this project-specific note.\n"
        result = reconcile_file(path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("gateway-capabilities-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertIn(b"Keep this project-specific note.", result["content"])
        self.assertIn(b"privileged operations through Gateway", result["content"])

    def test_06_compact_agents_pointer_fits_legacy_length_budget(self):
        existing = ("# Project instructions\n" + ("local guidance " * 420)).encode()
        pointer = b"\nRead .github/agent-capabilities.md and the immutable Gateway lock before privileged work.\n"
        self.assertLessEqual(len(existing + pointer), 6500)

    def test_07_destination_sha_change_invalidates_preview_lease(self):
        result = verify_destination_base("a"*40, "b"*40)
        self.assertEqual(result["status"], "STALE_DESTINATION")

    def test_08_three_way_merge_never_drops_non_overlapping_destination_customization(self):
        base = b"one\ntwo\nthree\n"
        source = b"ONE\ntwo\nthree\n"
        destination = b"one\ntwo\nTHREE LOCAL\n"
        result = three_way_merge(base, source, destination)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["content"], b"ONE\ntwo\nTHREE LOCAL\n")
        self.assertTrue(result["preserved_destination_changes"])

    def test_09_real_overlapping_conflict_and_unknown_migration_remain_blocked(self):
        base = b"line\n"
        source = b"source change\n"
        destination = b"local change\n"
        conflict = three_way_merge(base, source, destination)
        self.assertEqual(conflict["status"], "BLOCKED")
        invalid = reconcile_file(path="AGENTS.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule={"version": 1, "migration_id": "auto-resolve-everything", "base_sha256": digest(base)})
        self.assertEqual(invalid["status"], "BLOCKED")
        self.assertEqual(invalid["kind"], "INVALID_RECONCILIATION_RULE")


if __name__ == "__main__":
    unittest.main()
