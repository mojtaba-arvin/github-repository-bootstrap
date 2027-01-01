from __future__ import annotations

import base64
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/github-repository-bootstrap"))

from adoption import GATEWAY_CHILD_CONTEXT_PATHS, plan_adoption, plan_agents_guidance
from adoption_contract import select_gateway_capability_base, _is_exact_lockless_legacy_locator
from adoption_reconciliation import (
    RECONCILIATION_VERSION,
    GATEWAY_CAPABILITY_BASES,
    HISTORICAL_BOOTSTRAP_BRANCH_POLICY_DOCUMENTS,
    GATEWAY_CAPABILITIES_BASE_COMMIT,
    GATEWAY_CAPABILITIES_BASE_SHA256,
    GATEWAY_CAPABILITIES_SOURCE_SHA256,
    GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
    GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID,
    GATEWAY_ROUTING_START,
    GATEWAY_ROUTING_END,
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

    def test_03_legacy_policy_migration_preserves_trusted_actors_and_task_restrictions(self):
        base = (ROOT / "migration-bases/legacy-agent-policy-v1.json").read_bytes()
        source = (ROOT / ".github/agent-policy.json").read_bytes()
        destination = (
            b'{\n  "schema_version": 1,\n  "gateway_ref": "354fb3ceb133764a8842abcb1f9d8f0879bf51f9",\n'
            b'  "trusted_actor_ids": [6056661],\n  "enabled_task_types": ["inspect", "test"]\n}\n'
        )
        result = reconcile_file(path=".github/agent-policy.json", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("legacy-agent-policy-v1", base))
        self.assertEqual(result["status"], "READY")
        migrated = __import__("json").loads(result["content"])
        self.assertNotIn("gateway_ref", migrated)
        self.assertEqual(migrated["trusted_actor_ids"], [6056661])
        self.assertEqual(migrated["enabled_task_types"], ["inspect", "test"])
        self.assertEqual(result["retired_legacy_gateway_ref"], "354fb3ceb133764a8842abcb1f9d8f0879bf51f9")

    def test_04_legacy_workflow_migration_merges_against_the_verified_historical_blob(self):
        base = (ROOT / "migration-bases/legacy-agent-workflow-v1.yml").read_bytes()
        source = (ROOT / ".github/workflows/agent-task.yml").read_bytes()
        destination = base + b"\\n# target-local workflow note\\n"
        result = reconcile_file(path=".github/workflows/agent-task.yml", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("legacy-agent-workflow-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertIn(b"target-local workflow note", result["content"])
        self.assertEqual(result["migration_id"], "legacy-agent-workflow-v1")

    def test_04b_workflow_exactly_at_migration_base_is_replaced_by_source(self):
        base = (ROOT / "migration-bases/legacy-agent-workflow-v1.yml").read_bytes()
        source = (ROOT / ".github/workflows/agent-task.yml").read_bytes()
        result = reconcile_file(path=".github/workflows/agent-task.yml", source=source, source_mode="100644",
            destination=base, destination_mode="100644", base=base,
            rule=self.rule("legacy-agent-workflow-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["content"], source)

    def test_04c_plan_adoption_accepts_workflow_destination_equal_to_migration_base(self):
        path = ".github/workflows/agent-task.yml"
        base = (ROOT / "migration-bases/legacy-agent-workflow-v1.yml").read_bytes()
        source = (ROOT / path).read_bytes()
        rule = self.rule("legacy-agent-workflow-v1", base)
        manifest = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {"owner": "bootstrap-managed", "sha256": digest(source), "source_path": path,
                   "reconciliation": rule | {"base_source_path": "migration-bases/legacy-agent-workflow-v1.yml"}}
        }}}
        result = plan_adoption(
            repository="example/legacy", source_commit="a" * 40, destination_base_sha="b" * 40,
            source_manifest=manifest, source_files={path: source}, source_modes={path: "100644"},
            destination_files={path: base}, destination_modes={path: "100644"},
            reconciliation_bases={path: base}, reconciliation_rules={path: rule},
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual([item["path"] for item in result["operations"]], [path])
        self.assertEqual(result["reconciliation_evidence"][0]["kind"], "THREE_WAY_MERGE")


    def test_04d_legacy_inspect_task_equal_to_verified_base_is_normalized_to_source(self):
        path = ".github/agent-tasks/inspect.sh"
        base = (ROOT / "migration-bases/legacy-inspect-v1.sh").read_bytes()
        source = (ROOT / path).read_bytes()
        rule = self.rule("legacy-inspect-v1", base)
        result = reconcile_file(
            path=path,
            source=source,
            source_mode="100755",
            destination=base,
            destination_mode="100644",
            base=base,
            rule=rule,
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["content"], source)
        self.assertEqual(result["before_mode"], "100644")
        self.assertEqual(result["after_mode"], "100755")
        self.assertEqual(result["migration_id"], "legacy-inspect-v1")

    def test_04e_legacy_inspect_exact_snapshot_is_preserved_and_marked_repository_owned(self):
        path = ".github/agent-tasks/inspect.sh"
        base = (ROOT / "migration-bases/legacy-inspect-preserve-v1.sh").read_bytes()
        source = (ROOT / path).read_bytes()
        rule = self.rule("legacy-inspect-preserve-v1", base)
        result = reconcile_file(
            path=path, source=source, source_mode="100755",
            destination=base, destination_mode="100644", base=base, rule=rule,
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["kind"], "PRESERVED_REPOSITORY_OWNED")
        self.assertEqual(result["content"], base)
        self.assertEqual(result["mode"], "100644")
        self.assertEqual(result["before_mode"], result["after_mode"])
        self.assertEqual(result["migration_id"], "legacy-inspect-preserve-v1")

        manifest = {"schema_version": 2, "desired_state": {"managed_paths": {
            path: {
                "owner": "bootstrap-managed", "sha256": digest(source), "source_path": path,
                "reconciliation": {
                    "version": 1, "migration_id": "legacy-inspect-preserve-v1",
                    "base_source_path": "migration-bases/legacy-inspect-preserve-v1.sh",
                    "base_sha256": digest(base),
                },
            },
        }}}
        plan = plan_adoption(
            repository="owner/project", source_commit="a"*40, destination_base_sha="b"*40,
            source_manifest=manifest, source_files={path: source}, source_modes={path: "100755"},
            destination_files={path: base}, destination_modes={path: "100644"},
            reconciliation_bases={path: base}, reconciliation_rules={path: rule},
        )
        self.assertEqual(plan["status"], "READY")
        self.assertEqual(plan["operations"], [])
        self.assertEqual(plan["repository_owned_paths"], [path])
        self.assertIn(path, plan["preserved_destination_paths"])
        evidence = next(item for item in plan["reconciliation_evidence"] if item["path"] == path)
        self.assertEqual(evidence["owner"], "repository-owned")

    def test_04f_legacy_inspect_unknown_local_edit_fails_closed(self):
        path = ".github/agent-tasks/inspect.sh"
        base = (ROOT / "migration-bases/legacy-inspect-preserve-v1.sh").read_bytes()
        source = (ROOT / path).read_bytes()
        destination = base + b"\n# local edit\n"
        rule = self.rule("legacy-inspect-preserve-v1", base)
        result = reconcile_file(
            path=path, source=source, source_mode="100755",
            destination=destination, destination_mode="100644", base=base, rule=rule,
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["kind"], "UNRECOGNIZED_LEGACY_INSPECT_CUSTOMIZATION")

    def test_05_customized_gateway_capabilities_receive_only_pinned_routing_section(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v1.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        destination = base + b"\n\nKeep every local operation and note.\n"
        result = reconcile_file(path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("gateway-capabilities-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertIn(b"Keep every local operation and note.", result["content"])
        self.assertIn(b"## Required operation routing", result["content"])
        self.assertIn(b"<!-- github-agent-gateway:required-operation-routing:start -->", result["content"])
        again = reconcile_file(path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=result["content"], destination_mode="100644", base=base,
            rule=self.rule("gateway-capabilities-v1", base))
        self.assertEqual(again["status"], "READY")
        self.assertEqual(again["content"], result["content"])
        self.assertTrue(again["already_present"])

    def test_05b_historical_gateway_capabilities_v1_base_remains_verifiable(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v1.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        destination = base + b"\n\nPreserve this historical consumer note.\n"
        result = reconcile_file(path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("gateway-capabilities-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertIn(b"Preserve this historical consumer note.", result["content"])
        self.assertIn(b"## Required operation routing", result["content"])

    def test_05c_f0a74_legacy_gateway_capabilities_migrate_from_exact_historical_base(self):
        base = (ROOT / "migration-bases/gateway-capabilities-legacy-f0a74.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        destination = base + b"\n\nKeep this consumer-specific preface.\n"
        result = reconcile_file(path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("gateway-capabilities-legacy-f0a74-v1", base))
        self.assertEqual(result["status"], "READY")
        self.assertIn(b"Keep this consumer-specific preface.", result["content"])
        self.assertIn(b"<!-- github-agent-gateway:required-operation-routing:start -->", result["content"])

    def test_05d_gateway_child_routing_three_way_merge_preserves_local_section_edits(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        base_text = base.decode("utf-8")
        local_line = "- **Purpose:** qualify the operator-selected Gateway repository, immutable commit and Skill version, exact target repository, and the target's App installation before a Bootstrap parent consumes Gateway-owned files or performs a later operation."
        self.assertIn(local_line, base_text)
        destination = base_text.replace(
            local_line, local_line + " Preserve this adopter-owned service boundary.", 1
        ).encode("utf-8")

        result = reconcile_file(
            path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule(GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID, base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )

        self.assertEqual(result["status"], "READY")
        self.assertTrue(result["preserved_destination_changes"])
        self.assertIn(b"Preserve this adopter-owned service boundary.", result["content"])
        self.assertIn(b"### GH-025", result["content"])
        self.assertEqual(result["content"].count(GATEWAY_ROUTING_START.encode("utf-8")), 1)
        self.assertEqual(result["content"].count(GATEWAY_ROUTING_END.encode("utf-8")), 1)

    def test_05e_large_customized_gateway_capabilities_are_reconciled_without_truncation(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        target_size = 24_795
        destination = base + b"\n\n" + (b"x" * (target_size - len(base) - 2))
        self.assertEqual(len(destination), target_size)

        result = reconcile_file(
            path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule(GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID, base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )

        self.assertEqual(result["status"], "READY")
        self.assertIn(b"x" * 512, result["content"])
        self.assertGreater(len(result["content"]), 20_000)
        self.assertLessEqual(len(result["content"]), 65_536)

        again = reconcile_file(
            path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=result["content"], destination_mode="100644", base=base,
            rule=self.rule(GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID, base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )
        self.assertEqual(again["status"], "READY")
        self.assertEqual(again["content"], result["content"])

    def test_05f_gateway_capabilities_above_documented_byte_bound_fail_closed(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        destination = base + b"\n\n" + (b"x" * (65_537 - len(base) - 2))

        result = reconcile_file(
            path=".github/agent-capabilities.md", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule(GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID, base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "GATEWAY_CAPABILITIES_SIZE_LIMIT")

    def test_06_agents_pointer_is_idempotent_at_6473_characters_and_never_truncates(self):
        prefix = "# Project instructions\\nCanonical skills live in root .agents/skills/.\\nGitHub operations: .github/agent-capabilities.md\\n"
        existing = (prefix + ("x" * (6473 - len(prefix)))).encode()
        result = plan_agents_guidance(existing)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "noop")
        self.assertEqual(result["content"], existing)
        too_long = plan_agents_guidance(("# Project instructions\\n" + ("x" * 6400)).encode())
        self.assertEqual(too_long["status"], "BLOCKED")
        self.assertEqual(too_long["reason"], "AGENTS_LENGTH_LIMIT_EXCEEDED")

    def test_06a_oversized_existing_agents_receives_only_bounded_compact_pointers(self):
        prefix = "# Existing repository instructions\n"
        existing_text = prefix + ("x" * (6802 - len(prefix)))
        existing = existing_text.encode("utf-8")

        result = plan_agents_guidance(existing, gateway_routing_block="# verified pinned routing")

        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "append")
        self.assertTrue(result["content"].startswith(existing))
        addition = result["content"][len(existing):]
        self.assertIn(b"Bootstrap Agent Skills: `.agents/skills/README.md`.", addition)
        self.assertIn(b"GitHub operation routing: `.github/agent-capabilities.md`.", addition)
        self.assertLessEqual(result["added_chars"], 512)
        self.assertEqual(result["existing_chars"], 6802)
        self.assertTrue(result["limit_exceeded_by_existing_content"])

        again = plan_agents_guidance(result["content"], gateway_routing_block="# verified pinned routing")
        self.assertEqual(again["status"], "READY")
        self.assertEqual(again["action"], "noop")
        self.assertEqual(again["content"], result["content"])

    def test_06b_exact_legacy_gateway_block_is_replaced_by_a_pointer_only(self):
        source = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_text(encoding="utf-8")
        heading = "## Required operation routing — do not stop at Connector capability gaps"
        block = source[source.index(heading):].rstrip()
        existing = ("# Repository instructions\\n" + block + "\n").encode()
        result = plan_agents_guidance(existing, gateway_routing_block=block)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "replace")
        self.assertNotIn(heading.encode(), result["content"])
        self.assertIn(b".github/agent-capabilities.md", result["content"])

    def test_06d_legacy_agents_suffix_is_compacted_only_when_it_matches_the_pinned_capability_file(self):
        legacy = (ROOT / "migration-bases/gateway-capabilities-legacy-f0a74.md").read_bytes()
        old_text = legacy.decode("utf-8")
        heading = "## Required operation routing — do not stop at Connector capability gaps"
        old_block = old_text[old_text.index(heading):].rstrip()
        prefix = "# gh-fleet project instructions\nKeep every local invariant.\n\n"
        existing = (prefix + old_block + "\n").encode("utf-8")
        result = plan_agents_guidance(existing, gateway_routing_block="# verified new routing",
            legacy_gateway_capabilities=legacy)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "replace")
        self.assertTrue(result["content"].startswith(prefix.encode("utf-8")))
        self.assertIn(b"Keep every local invariant.", result["content"])
        self.assertNotIn(heading.encode("utf-8"), result["content"])
        self.assertIn(b".github/agent-capabilities.md", result["content"])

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

    def test_06c_exact_legacy_agents_gateway_pointer_is_compacted_under_budget(self):
        from adoption import COMPACT_GATEWAY_POINTER_LINE, LEGACY_GATEWAY_POINTER_LINE
        prefix = "# Project instructions\\nCanonical skills: .agents/skills/\\n"
        suffix = "\\n" + ("x" * (6472 - len(prefix) - len(LEGACY_GATEWAY_POINTER_LINE) - 1))
        existing = (prefix + LEGACY_GATEWAY_POINTER_LINE + suffix).encode()
        self.assertEqual(len(existing.decode("utf-8")), 6473)
        result = plan_agents_guidance(existing, gateway_routing_block="# verified child routing block")
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "replace")
        self.assertEqual(result["actual_chars"], len(result["content"].decode("utf-8")))
        self.assertLessEqual(result["actual_chars"], 6500)
        self.assertIn(b"Gateway lock/config", result["content"])
        self.assertIn(b".github/agent-capability-status.md", result["content"])

    def test_10_legacy_policy_rejects_unknown_task_types_instead_of_widening(self):
        base = (ROOT / "migration-bases/legacy-agent-policy-v1.json").read_bytes()
        source = (ROOT / ".github/agent-policy.json").read_bytes()
        destination = b'{\n  "schema_version": 1,\n  "gateway_ref": "354fb3ceb133764a8842abcb1f9d8f0879bf51f9",\n  "trusted_actor_ids": [6056661],\n  "enabled_task_types": ["shell"]\n}\n'
        result = reconcile_file(path=".github/agent-policy.json", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("legacy-agent-policy-v1", base))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "POLICY_TASK_TYPES_CHANGED")

    def test_10b_legacy_policy_rejects_unregistered_gateway_pin(self):
        base = (ROOT / "migration-bases/legacy-agent-policy-v1.json").read_bytes()
        source = (ROOT / ".github/agent-policy.json").read_bytes()
        destination = b'{\n  "schema_version": 1,\n  "gateway_ref": "' + b"1" * 40 + b'",\n  "trusted_actor_ids": [6056661],\n  "enabled_task_types": ["inspect", "test"]\n}\n'
        result = reconcile_file(path=".github/agent-policy.json", source=source, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("legacy-agent-policy-v1", base))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "POLICY_DESTINATION_GATEWAY_PIN_UNRECOGNIZED")

    def test_11_gateway_routing_partial_markers_block(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        destination = b"# Local doc\\n<!-- github-agent-gateway:required-operation-routing:start -->\\n"
        result = reconcile_file(path=".github/agent-capabilities.md", source=base, source_mode="100644",
            destination=destination, destination_mode="100644", base=base,
            rule=self.rule("gateway-capabilities-v2", base))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "GATEWAY_ROUTING_MARKER_CONFLICT")

    def test_12_gateway_dev14_pin_reuses_the_verified_v2_capability_base(self):
        entry = GATEWAY_CAPABILITY_BASES["e9920a81af2ca57e0843c494c9241bceb9ee852c"]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.14")
        self.assertEqual(digest(base), entry["sha256"])

    def test_13b_lockless_legacy_gateway_base_requires_matching_policy_pin_and_exact_bytes(self):
        legacy_ref = "f0a74d0aa000696c2f3c0ccd228e5e228f104890"
        base = (ROOT / "migration-bases/gateway-capabilities-legacy-f0a74.md").read_bytes()
        policy = json.dumps({"gateway_ref": legacy_ref}).encode("utf-8")
        selected, selected_ref = select_gateway_capability_base(
            gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "e9920a81af2ca57e0843c494c9241bceb9ee852c"},
            destination_files={".github/agent-capabilities.md": base, ".github/agent-policy.json": policy},
            capability_bases={legacy_ref: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_ref, legacy_ref)
        changed = base + b"local drift\n"
        with self.assertRaisesRegex(ValueError, "lockless legacy capability content"):
            select_gateway_capability_base(
                gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "e9920a81af2ca57e0843c494c9241bceb9ee852c"},
                destination_files={".github/agent-capabilities.md": changed, ".github/agent-policy.json": policy},
                capability_bases={legacy_ref: base},
            )

    def test_13e_known_lockless_legacy_pin_appends_managed_block_to_custom_capabilities(self):
        legacy_ref = "354fb3ceb133764a8842abcb1f9d8f0879bf51f9"
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        custom = b"# Repository-owned Gateway contract\n\nKeep these local operations and release boundaries.\n"
        policy = json.dumps({"gateway_ref": legacy_ref}).encode("utf-8")
        selected, selected_ref = select_gateway_capability_base(
            gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "a" * 40},
            destination_files={".github/agent-capabilities.md": custom, ".github/agent-policy.json": policy},
            capability_bases={GATEWAY_CAPABILITIES_BASE_COMMIT: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_ref, GATEWAY_CAPABILITIES_BASE_COMMIT)
        merged = reconcile_file(path=".github/agent-capabilities.md", source=base, source_mode="100644",
            destination=custom, destination_mode="100644", base=selected,
            rule=self.rule("gateway-capabilities-v2", selected))
        self.assertEqual(merged["status"], "READY")
        self.assertTrue(merged["content"].startswith(custom))
        self.assertIn(b"## Required operation routing", merged["content"])
        self.assertIn(b"Keep these local operations and release boundaries.", merged["content"])

    def test_13f_unknown_lockless_gateway_pin_remains_blocked(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        custom = b"# Repository-owned Gateway contract\n"
        policy = json.dumps({"gateway_ref": "1" * 40}).encode("utf-8")
        with self.assertRaisesRegex(ValueError, "lockless legacy capability content"):
            select_gateway_capability_base(
                gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "a" * 40},
                destination_files={".github/agent-capabilities.md": custom, ".github/agent-policy.json": policy},
                capability_bases={GATEWAY_CAPABILITIES_BASE_COMMIT: base},
            )

    def test_13g_agents_pointer_preserves_custom_capability_document_without_legacy_heading(self):
        from adoption import LEGACY_GATEWAY_POINTER_LINE
        existing = ("# Repository instructions\n\nCanonical skills live in .agents/skills/\n"
                    + LEGACY_GATEWAY_POINTER_LINE + "\n").encode("utf-8")
        custom = b"# Custom Gateway contract\nNo canonical routing section exists here.\n"
        result = plan_agents_guidance(existing, gateway_routing_block="# verified current routing block",
            legacy_gateway_capabilities=custom)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["action"], "replace")
        self.assertIn(b"# Repository instructions", result["content"])
        self.assertNotIn(LEGACY_GATEWAY_POINTER_LINE.encode("utf-8"), result["content"])
        self.assertIn(b"Gateway lock/config", result["content"])

    def test_13h_custom_legacy_fallback_keeps_unknown_boundaries_fail_closed(self):
        legacy_ref = "354fb3ceb133764a8842abcb1f9d8f0879bf51f9"
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        policy = json.dumps({"gateway_ref": legacy_ref}).encode("utf-8")
        cases = [
            (b"# Custom doc\n<!-- github-agent-gateway:required-operation-routing:start -->\n", {}),
            (b"# Custom doc\n## Required operation routing (locally edited)\n", {}),
            (b"# Custom doc\n", {".github/agent-gateway.json": b"{}"}),
        ]
        for custom, extra in cases:
            files = {".github/agent-capabilities.md": custom, ".github/agent-policy.json": policy} | extra
            with self.subTest(extra=bool(extra), custom=custom[:30]):
                with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_UNKNOWN"):
                    select_gateway_capability_base(
                        gateway_source={"repository": "mojtaba-arvin/github-agent-gateway", "commit": "a" * 40},
                        destination_files=files,
                        capability_bases={GATEWAY_CAPABILITIES_BASE_COMMIT: base},
                    )

    def test_13d_apply_and_preview_share_the_legacy_gateway_policy_context(self):
        self.assertEqual(GATEWAY_CHILD_CONTEXT_PATHS, (".github/agent-policy.json",))

    def test_13c_exact_minimal_legacy_gateway_locator_requires_matching_policy_pin(self):
        legacy_ref = "f0a74d0aa000696c2f3c0ccd228e5e228f104890"
        source = {"repository": "mojtaba-arvin/github-agent-gateway"}
        locator = {"schema_version": 1, "gateway_repository": source["repository"]}
        policy = json.dumps({"gateway_ref": legacy_ref}).encode("utf-8")
        files = {".github/agent-policy.json": policy}
        self.assertTrue(_is_exact_lockless_legacy_locator(
            existing_doc=locator, destination_files=files,
            capability_base_commit=legacy_ref, gateway_source=source,
        ))
        self.assertFalse(_is_exact_lockless_legacy_locator(
            existing_doc=locator | {"custom_field": "preserve"}, destination_files=files,
            capability_base_commit=legacy_ref, gateway_source=source,
        ))
        self.assertFalse(_is_exact_lockless_legacy_locator(
            existing_doc=locator, destination_files={".github/agent-policy.json": json.dumps({"gateway_ref": "1" * 40}).encode()},
            capability_base_commit=legacy_ref, gateway_source=source,
        ))

    def test_13_gateway_dev10_historical_pin_remains_supported(self):
        entry = GATEWAY_CAPABILITY_BASES["615e6e0984dedf5e53482ea3496f52fda0089c64"]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.10")
        self.assertEqual(digest(base), entry["sha256"])

    def test_14_gateway_dev16_pin_reuses_the_verified_v2_capability_base(self):
        entry = GATEWAY_CAPABILITY_BASES["29586ae1812de18759eea13b35877711d67be4bb"]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.16")
        self.assertEqual(digest(base), entry["sha256"])

    def test_15a_gateway_dev29_pin_reuses_the_verified_v2_capability_base(self):
        ref = "e46c51332114434575010fe75d7a3a585e76f52e"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.29")
        self.assertEqual(digest(base), entry["sha256"])

    def test_15_gateway_dev31_pin_reuses_the_verified_v2_capability_base(self):
        entry = GATEWAY_CAPABILITY_BASES["9fa3901e16c99b66569ca147c78c8c567ef2677c"]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.31")
        self.assertEqual(digest(base), entry["sha256"])

    def test_16_gateway_dev32_pin_resolves_verified_base_and_preserves_routing_markers(self):
        ref = "397ab4a217b91487d6952e60f715c0f719fb3758"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.32")
        self.assertEqual(digest(base), entry["sha256"])

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "aa4152fa0b4193078e78c1803b32bb343f19f3f8",
            "version": "0.1.0-rc.7",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": entry["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": entry["version"],
        }
        base_text = base.decode("utf-8")
        source_text = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_text(encoding="utf-8")
        heading = "## Required operation routing — do not stop at Connector capability gaps"
        self.assertEqual(base_text.count(heading), 1)
        source_index = source_text.find(heading)
        self.assertGreaterEqual(source_index, 0)
        source_section = source_text[source_index:].rstrip()
        base_index = base_text.find(heading)
        destination_text = (
            base_text[:base_index] + GATEWAY_ROUTING_START + "\n" + source_section
            + "\n" + GATEWAY_ROUTING_END + "\n"
        )
        destination = destination_text.encode("utf-8")
        destination_files = {
            ".github/agent-capabilities.md": destination,
            ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
            ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
        }

        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=destination_files,
            capability_bases={ref: base},
        )
        self.assertEqual(selected_base, base)
        self.assertEqual(selected_ref, ref)

        source = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        result = reconcile_file(
            path=".github/agent-capabilities.md",
            source=source,
            source_mode="100644",
            destination=destination,
            destination_mode="100644",
            base=base,
            rule=self.rule(entry["migration_id"], base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["content"], destination)
        self.assertIn(GATEWAY_ROUTING_START.encode("utf-8"), result["content"])
        self.assertIn(GATEWAY_ROUTING_END.encode("utf-8"), result["content"])

        malformed = destination_text.replace(GATEWAY_ROUTING_END + "\n", "").encode("utf-8")
        blocked = reconcile_file(
            path=".github/agent-capabilities.md",
            source=source,
            source_mode="100644",
            destination=malformed,
            destination_mode="100644",
            base=base,
            rule=self.rule(entry["migration_id"], base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["reason"], "GATEWAY_ROUTING_MARKER_CONFLICT")

    def test_16b_gateway_dev39_locator_and_lock_select_the_exact_v2_base(self):
        ref = "2c05d343d76b5b9e471a19e5457df49227f9c3e4"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-dev.39")
        self.assertEqual(digest(base), entry["sha256"])

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "aa4152fa0b4193078e78c1803b32bb343f19f3f8",
            "version": "0.1.0-rc.7",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": entry["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": entry["version"],
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-capabilities.md": base,
                ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
            },
            capability_bases={ref: base},
        )
        self.assertEqual(selected_base, base)
        self.assertEqual(selected_ref, ref)

    def test_16c_gateway_rc5_historical_pin_selects_its_exact_capability_base(self):
        ref = "55ec64eb37f031fd6a5fc92a323f0931fbf69e80"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["version"], "0.1.0-rc.5")
        self.assertEqual(entry["sha256"], "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58")
        self.assertEqual(entry["skill_blob_sha"], "de32b01524b859c3a81ad9fcbd955c433671c1fa")
        self.assertEqual(entry["capability_catalog_path"], "templates/agent-capabilities.md")
        self.assertEqual(entry["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")
        self.assertEqual(digest(base), entry["sha256"])

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "aa4152fa0b4193078e78c1803b32bb343f19f3f8",
            "version": "0.1.0-rc.7",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": entry["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": entry["version"],
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-capabilities.md": base,
                ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
            },
            capability_bases={ref: base},
        )
        self.assertEqual(selected_base, base)
        self.assertEqual(selected_ref, ref)

    def test_16d_mixed_gateway_child_bundle_uses_attested_previous_document_base_and_current_pin(self):
        current_ref = "72b81a9ec8310aa73dbd326dd56f411b64bac384"
        previous_ref = "4e860a14efc0376661e05930d1394481d61162fd"
        current_entry = GATEWAY_CAPABILITY_BASES[current_ref]
        previous_entry = GATEWAY_CAPABILITY_BASES[previous_ref]
        current_base = (ROOT / current_entry["source_path"]).read_bytes()
        previous_base = (ROOT / previous_entry["source_path"]).read_bytes()
        self.assertEqual(digest(current_base), current_entry["sha256"])
        self.assertEqual(digest(previous_base), previous_entry["sha256"])

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "aa4152fa0b4193078e78c1803b32bb343f19f3f8",
            "version": "0.1.0-rc.7",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": current_ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": current_entry["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": current_ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": current_entry["version"],
        }
        locator_bytes = json.dumps(locator).encode("utf-8")
        lock_bytes = json.dumps(lock).encode("utf-8")
        destination_files = {
            ".github/agent-gateway.json": locator_bytes,
            ".github/agent-gateway-skill.json": lock_bytes,
            ".github/agent-capabilities.md": previous_base,
        }
        attestation = "a" * 64
        target_manifest = {
            "gateway": {
                "commit": current_ref,
                "skill_version": current_entry["version"],
                "child_bundle": {
                    "status": "INSTALLED_QUALIFIED",
                    "source_commit": current_ref,
                    "skill_version": current_entry["version"],
                    "qualification_attestation_sha256": attestation,
                    "files": {path: digest(content) for path, content in destination_files.items()},
                }
            },
            "verification": {
                "evidence": {
                    "gateway_instance_qualification": {
                        "status": "GATEWAY_INSTANCE_QUALIFIED",
                        "gateway_ref": current_ref,
                        "gateway_skill_version": current_entry["version"],
                        "previous_gateway_ref": previous_ref,
                        "previous_gateway_skill_version": previous_entry["version"],
                        "attestation_sha256": attestation,
                    }
                }
            },
        }
        capability_bases = {
            current_ref: current_base,
            previous_ref: previous_base,
            "02f80f6c40089e7689b4e470c49b1b3289a13084": previous_base,
            "6ec2cf505cae86b296542a37fabaeaeb2d3ca254": previous_base,
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=destination_files,
            capability_bases=capability_bases,
            target_manifest=target_manifest,
        )
        self.assertEqual(selected_base, previous_base)
        self.assertEqual(selected_ref, previous_ref)

        # A customized installed file is not byte-identical to its historical base.
        # The manifest separately records the current-file digest and exact immutable
        # reconciliation base; both must be verified before selecting that base.
        customized_capability = previous_base + b"\n\n# destination-owned extension\n"
        customized_files = dict(destination_files)
        customized_files[".github/agent-capabilities.md"] = customized_capability
        customized_manifest = copy.deepcopy(target_manifest)
        customized_manifest["gateway"]["child_bundle"]["files"][".github/agent-capabilities.md"] = digest(customized_capability)
        customized_manifest["desired_state"] = {
            "managed_paths": {
                ".github/agent-capabilities.md": {
                    "owner": "externally-managed",
                    "sha256": digest(customized_capability),
                    "reconciliation": {
                        "version": 1,
                        "migration_id": "gateway-capabilities-v2",
                        "base_source_path": previous_entry["source_path"],
                        "base_sha256": previous_entry["sha256"],
                    },
                }
            }
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=customized_files,
            capability_bases=capability_bases,
            target_manifest=customized_manifest,
        )
        self.assertEqual(selected_base, previous_base)
        self.assertEqual(selected_ref, previous_ref)

        invalid_reconciliation = copy.deepcopy(customized_manifest)
        invalid_reconciliation["desired_state"]["managed_paths"][".github/agent-capabilities.md"]["reconciliation"]["base_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_AMBIGUOUS"):
            select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=customized_files,
                capability_bases=capability_bases,
                target_manifest=invalid_reconciliation,
            )

        invalid_migration = copy.deepcopy(customized_manifest)
        invalid_migration["desired_state"]["managed_paths"][".github/agent-capabilities.md"]["reconciliation"]["migration_id"] = "unknown-migration"
        with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_AMBIGUOUS"):
            select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=customized_files,
                capability_bases=capability_bases,
                target_manifest=invalid_migration,
            )

        invalid_manifest = copy.deepcopy(target_manifest)
        invalid_manifest["verification"]["evidence"]["gateway_instance_qualification"]["previous_gateway_ref"] = current_ref
        invalid_manifest["verification"]["evidence"]["gateway_instance_qualification"]["previous_gateway_skill_version"] = current_entry["version"]
        with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_AMBIGUOUS"):
            select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=destination_files,
                capability_bases=capability_bases,
                target_manifest=invalid_manifest,
            )


    def test_17_verified_historical_gateway_bases_match_exact_template_bytes_and_preserve_destination(self):
        source = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        self.assertEqual(digest(source), GATEWAY_CAPABILITIES_SOURCE_SHA256)
        expected = {
            "f0449ac02c74de7bf2c195b63e70a8198f842d97": ("0.1.0-rc.2", "migration-bases/gateway-capabilities-rc2-f0449.md", "94fdcb957799b917911da096ce4377773db07f426b31077232d00f6a444ca422"),
            "02f80f6c40089e7689b4e470c49b1b3289a13084": ("0.1.0-dev.24", "migration-bases/gateway-capabilities-v2.md", "fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e"),
            "6ec2cf505cae86b296542a37fabaeaeb2d3ca254": ("0.1.0-dev.16", "migration-bases/gateway-capabilities-v2.md", "fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e"),
            "c12ccf84905e40ab645cc883d153374b1e21260f": ("0.1.0-rc.2", "migration-bases/gateway-capabilities-current-source.md", "28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea"),
            "174bcf2389a904b535635aa131632affc4e17d7e": ("0.1.1-rc.4", "migration-bases/gateway-capabilities-rc4-self-document.md", "c8919cde179c72956381d3fd174ed891494125863c8110f0a18fd33e38003ea0"),
            "72b81a9ec8310aa73dbd326dd56f411b64bac384": ("0.1.0-rc.5", "migration-bases/gateway-capabilities-current-source.md", "28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea"),
            "55ec64eb37f031fd6a5fc92a323f0931fbf69e80": ("0.1.0-rc.5", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "fcf85840c6dfd8f3f68dd72d8a6bd1ef597f74fc": ("0.1.1-rc.5", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "5b34eb3008920a73ecaa1c714e2593ffe5b271e4": ("0.1.1", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "3ea399043c2cddc7610c15ce75771ba18af09a49": ("0.1.2", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "3a4c433942f0f35d253efb3114a7ec351d3f075b": ("0.2.0", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "ae2c2dc23f7056016981f232f52e8bf6d718bd50": ("0.2.1", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "a0c9a59c003816de20e03106278b654ad3d894e7": ("0.3.2", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "86ae19a2c69c68d4b313d5480046d1590668b8ba": ("0.1.0", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "aa4152fa0b4193078e78c1803b32bb343f19f3f8": ("0.1.0-rc.7", "migration-bases/gateway-capabilities-rc5-55ec64.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "875be29368d8d49ce4d811ed21e9b6db635b5299": ("0.1.1-rc.2", "migration-bases/gateway-capabilities-rc2-875be.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
            "ffb4ad06a19341c4f072181ba2191e0209228769": ("0.1.1-rc.3", "migration-bases/gateway-capabilities-rc2-875be.md", "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"),
        }
        for ref, (version, source_path, expected_sha) in expected.items():
            entry = GATEWAY_CAPABILITY_BASES[ref]
            base = (ROOT / source_path).read_bytes()
            with self.subTest(ref=ref):
                expected_migration = (
                    GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID
                    if ref == "174bcf2389a904b535635aa131632affc4e17d7e"
                    else GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID
                )
                self.assertEqual(entry["migration_id"], expected_migration)
                self.assertEqual(entry["version"], version)
                self.assertEqual(entry["source_path"], source_path)
                self.assertEqual(entry["sha256"], expected_sha)
                self.assertEqual(digest(base), expected_sha)
                if ref in {"fcf85840c6dfd8f3f68dd72d8a6bd1ef597f74fc", "5b34eb3008920a73ecaa1c714e2593ffe5b271e4", "3ea399043c2cddc7610c15ce75771ba18af09a49", "3a4c433942f0f35d253efb3114a7ec351d3f075b", "ae2c2dc23f7056016981f232f52e8bf6d718bd50", "a0c9a59c003816de20e03106278b654ad3d894e7"}:
                    self.assertEqual(entry["capability_catalog_path"], "templates/agent-capabilities.md")
                    self.assertEqual(entry["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")
                if ref == "5b34eb3008920a73ecaa1c714e2593ffe5b271e4":
                    self.assertEqual(entry["skill_blob_sha"], "2172469f904a5635cb7f83f0dfbd14381d17eb11")
                if ref == "3ea399043c2cddc7610c15ce75771ba18af09a49":
                    self.assertEqual(entry["skill_blob_sha"], "8995b2532605d6f7a022f00c4c8af2360c27295b")
                if ref == "3a4c433942f0f35d253efb3114a7ec351d3f075b":
                    self.assertEqual(entry["skill_blob_sha"], "6ec20e8815b46a76e3fea6132f5c8a0781a4956a")
                if ref == "ae2c2dc23f7056016981f232f52e8bf6d718bd50":
                    self.assertEqual(entry["skill_blob_sha"], "74ca1d99009752b4d4780c6d90e124335c615d1b")
                if ref == "a0c9a59c003816de20e03106278b654ad3d894e7":
                    self.assertEqual(entry["skill_blob_sha"], "c41cf58e9faf5c5b2565657ff12b3fcd0b2e34f0")
                destination = base + bytes([10, 10]) + b"Keep destination-only capability notes." + bytes([10])
                result = reconcile_file(
                    path=".github/agent-capabilities.md",
                    source=source,
                    source_mode="100644",
                    destination=destination,
                    destination_mode="100644",
                    base=base,
                    rule=self.rule(entry["migration_id"], base),
                )
                self.assertEqual(result["status"], "READY")
                self.assertIn(b"Keep destination-only capability notes.", result["content"])

    def test_18_malformed_historical_routing_marker_fails_closed(self):
        base = (ROOT / "migration-bases/gateway-capabilities-v2.md").read_bytes()
        source = (ROOT / "migration-bases/gateway-capabilities-rc5-55ec64.md").read_bytes()
        text = base.decode("utf-8")
        heading = "## Required operation routing — do not stop at Connector capability gaps"
        index = text.index(heading)
        customized = (
            text
            + "\n\n<!-- github-agent-gateway:required-operation-routing:start -->\n"
        )
        result = reconcile_file(
            path=".github/agent-capabilities.md",
            source=source,
            source_mode="100644",
            destination=customized.encode("utf-8"),
            destination_mode="100644",
            base=base,
            rule=self.rule(GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID, base),
            source_sha256="b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "GATEWAY_ROUTING_MARKER_CONFLICT")

    def test_19_verified_historical_gateway_refs_are_selected_from_exact_locks(self):
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "version": "0.1.0",
        }
        expected = {
            "f0449ac02c74de7bf2c195b63e70a8198f842d97": ("0.1.0-rc.2", "migration-bases/gateway-capabilities-rc2-f0449.md"),
            "02f80f6c40089e7689b4e470c49b1b3289a13084": ("0.1.0-dev.24", "migration-bases/gateway-capabilities-v2.md"),
            "6ec2cf505cae86b296542a37fabaeaeb2d3ca254": ("0.1.0-dev.16", "migration-bases/gateway-capabilities-v2.md"),
            "c12ccf84905e40ab645cc883d153374b1e21260f": ("0.1.0-rc.2", "migration-bases/gateway-capabilities-current-source.md"),
            "174bcf2389a904b535635aa131632affc4e17d7e": ("0.1.1-rc.4", "migration-bases/gateway-capabilities-rc4-self-document.md"),
            "72b81a9ec8310aa73dbd326dd56f411b64bac384": ("0.1.0-rc.5", "migration-bases/gateway-capabilities-current-source.md"),
            "55ec64eb37f031fd6a5fc92a323f0931fbf69e80": ("0.1.0-rc.5", "migration-bases/gateway-capabilities-rc5-55ec64.md"),
            "fcf85840c6dfd8f3f68dd72d8a6bd1ef597f74fc": ("0.1.1-rc.5", "migration-bases/gateway-capabilities-rc5-55ec64.md"),
            "5b34eb3008920a73ecaa1c714e2593ffe5b271e4": ("0.1.1", "migration-bases/gateway-capabilities-rc5-55ec64.md"),
            "86ae19a2c69c68d4b313d5480046d1590668b8ba": ("0.1.0", "migration-bases/gateway-capabilities-rc5-55ec64.md"),
        }
        for ref, (version, source_path) in expected.items():
            base = (ROOT / source_path).read_bytes()
            locator = {
                "schema_version": 1,
                "gateway_repository": gateway_source["repository"],
                "gateway_ref": ref,
                "gateway_repository_id": gateway_source["repository_id"],
                "gateway_app_id": gateway_source["app_id"],
                "gateway_visibility": gateway_source["visibility"],
                "gateway_skill_version": version,
            }
            lock = {
                "schema_version": 1,
                "document_type": "gateway_agent_skill_lock",
                "skill": "github-agent-gateway",
                "source": {
                    "repository_config": ".github/agent-gateway.json",
                    "repository_field": "gateway_repository",
                    "ref_field": "gateway_ref",
                    "ref": ref,
                    "path": "skills/github-agent-gateway/SKILL.md",
                    "version_file": "VERSION",
                },
                "version": version,
            }
            with self.subTest(ref=ref):
                selected, selected_ref = select_gateway_capability_base(
                    gateway_source=gateway_source,
                    destination_files={
                        ".github/agent-capabilities.md": base,
                        ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
                        ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
                    },
                    capability_bases={ref: base},
                )
                self.assertEqual(selected, base)
                self.assertEqual(selected_ref, ref)

    def test_19b_gateway_v032_current_pin_is_selected_from_exact_locator_and_lock(self):
        ref = "a0c9a59c003816de20e03106278b654ad3d894e7"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": ref,
            "version": "0.3.2",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": "0.2.3",
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.2.3",
        }
        selected, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files={
                ".github/agent-capabilities.md": base,
                ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
                ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
            },
            capability_bases={ref: base},
        )
        self.assertEqual(selected, base)
        self.assertEqual(selected_ref, ref)
    def test_20_unknown_locked_gateway_ref_remains_blocked(self):
        ref = "1" * 40
        version = "0.1.0-rc.2"
        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "version": "0.1.0",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_ref": ref,
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": version,
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": version,
        }
        with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_UNKNOWN"):
            select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files={
                    ".github/agent-capabilities.md": b"# customized capability document" + bytes([10]),
                    ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
                    ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
                },
                capability_bases={},
            )

    def test_21_every_registered_gateway_base_has_a_verified_digest_and_child_migration_id(self):
        for ref, entry in GATEWAY_CAPABILITY_BASES.items():
            base = (ROOT / entry["source_path"]).read_bytes()
            with self.subTest(ref=ref):
                expected_migration = (
                    GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID
                    if ref == "174bcf2389a904b535635aa131632affc4e17d7e"
                    else GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID
                )
                self.assertEqual(entry["migration_id"], expected_migration)
                self.assertEqual(digest(base), entry["sha256"])

    def test_23_gateway_v037_base_is_registered_against_exact_source_content(self):
        ref = "10e7da0acfaeb97cfb211df63517dc7183ba522a"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()

        self.assertEqual(entry["version"], "0.3.7")
        self.assertEqual(entry["migration_id"], GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID)
        self.assertEqual(entry["source_path"], "migration-bases/gateway-capabilities-v0.3.7.md")
        self.assertEqual(
            entry["sha256"],
            "bbcb1e4e04a8ea93147ea9babd738b71f5c2ce307c69f32b96b36eac6eb983aa",
        )
        self.assertEqual(digest(base), entry["sha256"])

    def test_24_historical_branch_policy_release_bases_match_verified_snapshots(self):
        expected_pairs = {
            ("1.1.3", "944e2a687ca46dd47eab3f801056e1f9c04024bc"),
            ("1.1.4", "b4832535dfa02725f0585025fc3cc428d3c0d104"),
        }
        self.assertEqual(set(HISTORICAL_BOOTSTRAP_BRANCH_POLICY_DOCUMENTS), expected_pairs)
        for release_pair, files in HISTORICAL_BOOTSTRAP_BRANCH_POLICY_DOCUMENTS.items():
            with self.subTest(release_pair=release_pair):
                metadata = files["docs/branch-naming-policy.md"]
                content = (ROOT / metadata["source_path"]).read_bytes()
                self.assertEqual(digest(content), metadata["sha256"])
                self.assertEqual(metadata["blob_sha"], "4bc328ac911699805d68eb4908c67a56a51384fd")

    def test_22_gateway_v040_pin_selects_the_byte_identical_v033_base(self):
        ref = "1adf15e1a814099b07c9430b4a83ce0162de8e26"
        previous_ref = "8b0b156156411db9cc4ba964e71cbe420a0dc75a"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        previous = GATEWAY_CAPABILITY_BASES[previous_ref]
        base = (ROOT / entry["source_path"]).read_bytes()

        self.assertEqual(entry["version"], "0.4.0")
        self.assertEqual(entry["source_path"], previous["source_path"])
        self.assertEqual(entry["sha256"], previous["sha256"])
        self.assertEqual(digest(base), entry["sha256"])
        self.assertEqual(entry["skill_blob_sha"], "9cc8845eafd29fdcfa18119ce93334098e2e5b6f")
        self.assertEqual(entry["capability_catalog_path"], "templates/agent-capabilities.md")
        self.assertEqual(entry["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": ref,
            "version": "0.4.0",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": ref,
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": gateway_source["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.4.0",
        }
        destination_files = {
            ".github/agent-capabilities.md": base,
            ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
            ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=destination_files,
            capability_bases={ref: base},
        )
        self.assertEqual(selected_base, base)
        self.assertEqual(selected_ref, ref)

    def test_23_gateway_v083_pin_selects_the_byte_identical_v040_base(self):
        ref = "e2735e19014b2be88633d346fc465056b153a3f2"
        previous_ref = "1adf15e1a814099b07c9430b4a83ce0162de8e26"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        previous = GATEWAY_CAPABILITY_BASES[previous_ref]
        base = (ROOT / entry["source_path"]).read_bytes()

        self.assertEqual(entry["version"], "0.8.3")
        self.assertEqual(entry["source_path"], previous["source_path"])
        self.assertEqual(entry["sha256"], previous["sha256"])
        self.assertEqual(digest(base), entry["sha256"])
        self.assertEqual(entry["skill_blob_sha"], "f46e6d4458c62745d9909249b99fff420e7ec15e")
        self.assertEqual(entry["capability_catalog_path"], "templates/agent-capabilities.md")
        self.assertEqual(entry["capability_catalog_blob_sha"], "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec")

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": ref,
            "version": "0.8.3",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": ref,
            "gateway_repository_id": gateway_source["repository_id"],
            "gateway_app_id": gateway_source["app_id"],
            "gateway_visibility": gateway_source["visibility"],
            "gateway_skill_version": gateway_source["version"],
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": "0.8.3",
        }
        destination_files = {
            ".github/agent-capabilities.md": base,
            ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
            ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=destination_files,
            capability_bases={ref: base},
        )
        self.assertEqual(selected_base, base)
        self.assertEqual(selected_ref, ref)

    def test_22_bootstrap_manifest_keeps_its_separate_template_reconciliation_digest(self):
        manifest = json.loads((ROOT / "bootstrap-manifest.json").read_text(encoding="utf-8"))
        rule = manifest["desired_state"]["managed_paths"][".github/agent-capabilities.md"]["reconciliation"]
        base_path = "migration-bases/gateway-capabilities-v2.md"
        base = (ROOT / base_path).read_bytes()
        self.assertEqual(rule["migration_id"], "gateway-capabilities-v2")
        self.assertEqual(rule["base_source_path"], base_path)
        self.assertEqual(rule["base_sha256"], GATEWAY_CAPABILITIES_BASE_SHA256)
        self.assertEqual(digest(base), rule["base_sha256"])


    def test_16c_gateway_dev7_legacy_three_field_locator_requires_exact_skill_lock(self):
        ref = "1e7789d9948655adafc62615d00926d4049377cb"
        entry = GATEWAY_CAPABILITY_BASES[ref]
        base = (ROOT / entry["source_path"]).read_bytes()
        self.assertEqual(entry["version"], "0.1.0-dev.7")
        self.assertEqual(digest(base), entry["sha256"])

        gateway_source = {
            "repository": "mojtaba-arvin/github-agent-gateway",
            "repository_id": 1485549376,
            "app_id": 6081322,
            "visibility": "public",
            "commit": "86ae19a2c69c68d4b313d5480046d1590668b8ba",
            "version": "0.1.0",
        }
        locator = {
            "schema_version": 1,
            "gateway_repository": gateway_source["repository"],
            "gateway_ref": ref,
        }
        lock = {
            "schema_version": 1,
            "document_type": "gateway_agent_skill_lock",
            "skill": "github-agent-gateway",
            "source": {
                "repository_config": ".github/agent-gateway.json",
                "repository_field": "gateway_repository",
                "ref_field": "gateway_ref",
                "ref": ref,
                "path": "skills/github-agent-gateway/SKILL.md",
                "version_file": "VERSION",
            },
            "version": entry["version"],
        }
        destination_files = {
            ".github/agent-capabilities.md": base,
            ".github/agent-gateway.json": json.dumps(locator).encode("utf-8"),
            ".github/agent-gateway-skill.json": json.dumps(lock).encode("utf-8"),
        }
        selected_base, selected_ref = select_gateway_capability_base(
            gateway_source=gateway_source,
            destination_files=destination_files,
            capability_bases={ref: base},
        )
        self.assertEqual(selected_base, base)
        self.assertEqual(selected_ref, ref)

        mismatched_lock = json.loads(json.dumps(lock))
        mismatched_lock["version"] = "0.1.0-dev.9"
        mismatched_files = dict(destination_files)
        mismatched_files[".github/agent-gateway-skill.json"] = json.dumps(mismatched_lock).encode("utf-8")
        with self.assertRaisesRegex(ValueError, "GATEWAY_CAPABILITY_BASE_UNKNOWN"):
            select_gateway_capability_base(
                gateway_source=gateway_source,
                destination_files=mismatched_files,
                capability_bases={ref: base},
            )

    def test_update_policy_v1_merges_identical_schema_addition_and_unions_migration_ids(self):
        base_doc = {
            "$defs": {
                "managed_path": {
                    "properties": {
                        "reconciliation": {
                            "properties": {
                                "migration_id": {"enum": ["legacy-agent-policy-v1"]},
                            },
                        },
                    },
                },
            },
            "properties": {"schema_version": {"const": 2}},
        }
        source_doc = json.loads(json.dumps(base_doc))
        destination_doc = json.loads(json.dumps(base_doc))
        policy_ref = {"$ref": "#/$defs/update_policy"}
        policy_definition = {
            "type": "object",
            "additionalProperties": False,
            "required": ["enabled"],
            "properties": {"enabled": {"type": "boolean"}},
        }
        for document in (source_doc, destination_doc):
            document["properties"]["update_policy"] = policy_ref
            document["$defs"]["update_policy"] = policy_definition
        source_doc["$defs"]["managed_path"]["properties"]["source_sha256"] = {
            "type": "string",
            "pattern": "^[0-9a-f]{64}$",
        }
        source_doc["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"] = [
            "legacy-agent-policy-v1",
            "update-policy-v1",
            "template-update-three-way-v1",
        ]
        destination_doc["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"] = [
            "legacy-agent-policy-v1",
            "update-policy-v1",
        ]
        encode = lambda document: (json.dumps(document, indent=2) + "\n").encode("utf-8")
        base, source, destination = encode(base_doc), encode(source_doc), encode(destination_doc)

        merged = reconcile_file(
            path="bootstrap-manifest.schema.json",
            source=source,
            source_mode="100644",
            destination=destination,
            destination_mode="100644",
            base=base,
            rule=self.rule("update-policy-v1", base),
        )
        self.assertEqual(merged["status"], "READY")
        self.assertEqual(merged["kind"], "THREE_WAY_MERGE")
        result = json.loads(merged["content"].decode("utf-8"))
        self.assertEqual(
            result["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"],
            ["legacy-agent-policy-v1", "update-policy-v1", "template-update-three-way-v1"],
        )
        self.assertIn("source_sha256", result["$defs"]["managed_path"]["properties"])
        self.assertEqual(result["properties"]["update_policy"], policy_ref)
        self.assertEqual(result["$defs"]["update_policy"], policy_definition)

        divergent = json.loads(json.dumps(destination_doc))
        divergent["$defs"]["update_policy"]["properties"]["enabled"]["type"] = "string"
        conflict = reconcile_file(
            path="bootstrap-manifest.schema.json",
            source=source,
            source_mode="100644",
            destination=encode(divergent),
            destination_mode="100644",
            base=base,
            rule=self.rule("update-policy-v1", base),
        )
        self.assertEqual(conflict["status"], "BLOCKED")
        self.assertEqual(conflict["kind"], "THREE_WAY_CONFLICT")
        self.assertEqual(conflict["reason"], "UPDATE_POLICY_SCHEMA_DIVERGED")

        wrong_path = reconcile_file(
            path="other-schema.json",
            source=source,
            source_mode="100644",
            destination=destination,
            destination_mode="100644",
            base=base,
            rule=self.rule("update-policy-v1", base),
        )
        self.assertEqual(wrong_path["status"], "BLOCKED")
        self.assertEqual(wrong_path["reason"], "UPDATE_POLICY_MIGRATION_PATH_UNSUPPORTED")

    def test_update_policy_v1_accepts_noncanonical_destination_json_but_rejects_duplicate_keys(self):
        base_doc = {
            "$defs": {
                "managed_path": {
                    "properties": {
                        "reconciliation": {
                            "properties": {
                                "migration_id": {"enum": ["legacy-agent-policy-v1"]},
                            },
                        },
                    },
                },
            },
            "properties": {"schema_version": {"const": 2}},
        }
        source_doc = json.loads(json.dumps(base_doc))
        destination_doc = json.loads(json.dumps(base_doc))
        policy_ref = {"$ref": "#/$defs/update_policy"}
        policy_definition = {
            "type": "object",
            "additionalProperties": False,
            "required": ["enabled"],
            "properties": {"enabled": {"type": "boolean"}},
        }
        for document in (source_doc, destination_doc):
            document["properties"]["update_policy"] = policy_ref
            document["$defs"]["update_policy"] = policy_definition
        source_doc["$defs"]["managed_path"]["properties"]["source_sha256"] = {
            "type": "string",
            "pattern": "^[0-9a-f]{64}$",
        }
        source_doc["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"] = [
            "legacy-agent-policy-v1",
            "update-policy-v1",
            "template-update-three-way-v1",
        ]
        destination_doc["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"] = [
            "legacy-agent-policy-v1",
            "update-policy-v1",
        ]
        encode = lambda document: (json.dumps(document, indent=2) + "\n").encode("utf-8")
        base = encode(base_doc)
        source = encode(source_doc)
        destination_noncanonical = json.dumps(destination_doc, sort_keys=True, separators=(",", ":")).encode("utf-8")

        merged = reconcile_file(
            path="bootstrap-manifest.schema.json",
            source=source,
            source_mode="100644",
            destination=destination_noncanonical,
            destination_mode="100644",
            base=base,
            rule=self.rule("update-policy-v1", base),
        )
        self.assertEqual(merged["status"], "READY")
        self.assertEqual(merged["kind"], "THREE_WAY_MERGE")
        result = json.loads(merged["content"].decode("utf-8"))
        self.assertEqual(
            result["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"],
            ["legacy-agent-policy-v1", "update-policy-v1", "template-update-three-way-v1"],
        )
        self.assertEqual(
            (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
            merged["content"],
        )

        noncanonical_source = json.dumps(source_doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
        invalid_source = reconcile_file(
            path="bootstrap-manifest.schema.json",
            source=noncanonical_source,
            source_mode="100644",
            destination=destination_noncanonical,
            destination_mode="100644",
            base=base,
            rule=self.rule("update-policy-v1", base),
        )
        self.assertEqual(invalid_source["status"], "BLOCKED")
        self.assertEqual(invalid_source["reason"], "UPDATE_POLICY_SCHEMA_SOURCE_NOT_CANONICAL")

        duplicate_key_destination = destination_noncanonical.replace(
            b'"schema_version"', b'"schema_version":2,"schema_version"',
            1,
        )
        duplicate = reconcile_file(
            path="bootstrap-manifest.schema.json",
            source=source,
            source_mode="100644",
            destination=duplicate_key_destination,
            destination_mode="100644",
            base=base,
            rule=self.rule("update-policy-v1", base),
        )
        self.assertEqual(duplicate["status"], "BLOCKED")
        self.assertEqual(duplicate["reason"], "UPDATE_POLICY_SCHEMA_JSON_INVALID")

    def test_template_update_three_way_v1_merges_disjoint_edits_and_fails_closed(self):
        path = "docs/example.txt"
        base = b"first: base\nmiddle: unchanged\nlast: base\n"
        source = b"first: source\nmiddle: unchanged\nlast: base\n"
        destination = b"first: base\nmiddle: unchanged\nlast: destination\n"
        rule = self.rule("template-update-three-way-v1", base)

        merged = reconcile_file(
            path=path, source=source, source_mode="100644",
            destination=destination, destination_mode="100644",
            base=base, rule=rule,
        )
        self.assertEqual(merged["status"], "READY")
        self.assertEqual(merged["kind"], "THREE_WAY_MERGE")
        self.assertEqual(merged["migration_id"], "template-update-three-way-v1")
        self.assertEqual(
            merged["content"],
            b"first: source\nmiddle: unchanged\nlast: destination\n",
        )

        overlapping_destination = b"first: destination\nmiddle: unchanged\nlast: base\n"
        conflict = reconcile_file(
            path=path, source=source, source_mode="100644",
            destination=overlapping_destination, destination_mode="100644",
            base=base, rule=rule,
        )
        self.assertEqual(conflict["status"], "BLOCKED")
        self.assertEqual(conflict["kind"], "THREE_WAY_CONFLICT")

        invalid_rule = self.rule("template-update-three-way-v1", base + b"tampered\n")
        invalid = reconcile_file(
            path=path, source=source, source_mode="100644",
            destination=destination, destination_mode="100644",
            base=base, rule=invalid_rule,
        )
        self.assertEqual(invalid["status"], "BLOCKED")
        self.assertEqual(invalid["kind"], "INVALID_RECONCILIATION_RULE")


if __name__ == "__main__":
    unittest.main()
