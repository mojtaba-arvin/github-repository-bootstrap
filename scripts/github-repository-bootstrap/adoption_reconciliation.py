#!/usr/bin/env python3
"""Versioned, fail-closed reconciliation primitives for repository adoption."""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from typing import Any

RECONCILIATION_VERSION = 1
MAX_TEXT_BYTES = 1_000_000
# Support customized Gateway capability documents up to 64 KiB while keeping
# reconciliation bounded. This covers the observed 24,795-character adopter
# document with headroom and remains well below the general text safety ceiling.
MAX_GATEWAY_CAPABILITIES_BYTES = 65_536
GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID = "gateway-child-capabilities-v1"
GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID = "gateway-capabilities-rc4-self-document-v1"
GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID = "gateway-generated-skill-pin-update-v1"
KNOWN_MIGRATIONS = frozenset({
    "legacy-agent-policy-v1",
    "legacy-agent-workflow-v1",
    "legacy-inspect-v1",
    "legacy-inspect-preserve-v1",
    "gateway-capabilities-v1",
    "gateway-capabilities-v2",
    "gateway-capabilities-legacy-f0a74-v1",
    GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
    GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID,
    GATEWAY_CHILD_SKILL_PIN_MIGRATION_ID,
    "template-update-three-way-v1",
    "update-policy-v1",
})


def content_sha256(content: bytes) -> str:
    if not isinstance(content, bytes):
        raise TypeError("reconciliation content must be bytes")
    return hashlib.sha256(content).hexdigest()


def validate_rule(rule: dict[str, Any], base: bytes) -> dict[str, Any]:
    """Accept only explicitly versioned migration identifiers and a verified base."""
    if not isinstance(rule, dict) or rule.get("version") != RECONCILIATION_VERSION:
        raise ValueError("unsupported reconciliation rule version")
    migration_id = rule.get("migration_id")
    if migration_id not in KNOWN_MIGRATIONS:
        raise ValueError("unknown reconciliation migration identifier")
    expected = rule.get("base_sha256")
    if not isinstance(expected, str) or expected != content_sha256(base):
        raise ValueError("reconciliation base digest mismatch")
    return {"version": RECONCILIATION_VERSION, "migration_id": migration_id, "base_sha256": expected}


def _edits(base_lines: list[str], changed_lines: list[str]) -> list[tuple[int, int, list[str]]]:
    matcher = difflib.SequenceMatcher(a=base_lines, b=changed_lines, autojunk=False)
    return [
        (start, end, changed_lines[new_start:new_end])
        for tag, start, end, new_start, new_end in matcher.get_opcodes()
        if tag != "equal"
    ]


def three_way_merge(base: bytes, source: bytes, destination: bytes) -> dict[str, Any]:
    """Merge disjoint UTF-8 line edits; overlapping edits fail closed without markers."""
    for value in (base, source, destination):
        if not isinstance(value, bytes) or len(value) > MAX_TEXT_BYTES or b"\x00" in value:
            return {"status": "BLOCKED", "reason": "UNSUPPORTED_CONTENT"}
        try:
            value.decode("utf-8")
        except UnicodeDecodeError:
            return {"status": "BLOCKED", "reason": "NON_UTF8_CONTENT"}
    if destination == base:
        merged = source
    elif source == base or source == destination:
        merged = destination
    else:
        base_lines = base.decode("utf-8").splitlines(keepends=True)
        source_lines = source.decode("utf-8").splitlines(keepends=True)
        destination_lines = destination.decode("utf-8").splitlines(keepends=True)
        left = _edits(base_lines, source_lines)
        right = _edits(base_lines, destination_lines)
        combined = list(left)
        for candidate in right:
            start, end, replacement = candidate
            duplicate = False
            for other_start, other_end, other_replacement in left:
                overlaps = max(start, other_start) < min(end, other_end)
                same_insertion = start == end == other_start == other_end
                insertion_inside = (
                    (start == end and other_start < start < other_end)
                    or (other_start == other_end and start < other_start < end)
                )
                if overlaps or insertion_inside or same_insertion:
                    if candidate == (other_start, other_end, other_replacement):
                        duplicate = True
                        break
                    return {"status": "BLOCKED", "reason": "OVERLAPPING_EDITS"}
            if not duplicate:
                combined.append(candidate)
        result = list(base_lines)
        for start, end, replacement in sorted(combined, key=lambda item: (item[0], item[1]), reverse=True):
            result[start:end] = replacement
        merged = "".join(result).encode("utf-8")
    return {
        "status": "READY",
        "content": merged,
        "before_sha256": content_sha256(destination),
        "source_sha256": content_sha256(source),
        "after_sha256": content_sha256(merged),
        "preserved_destination_changes": destination != base and merged != source,
    }


def verify_destination_base(expected_sha: str, actual_sha: str) -> dict[str, Any]:
    """Require exact destination identity before applying a previously previewed plan."""
    if expected_sha != actual_sha:
        return {"status": "STALE_DESTINATION", "expected_sha": expected_sha, "actual_sha": actual_sha}
    return {"status": "CURRENT", "expected_sha": expected_sha, "actual_sha": actual_sha}



GATEWAY_CAPABILITIES_BASE_COMMIT = "bf0f9a8904b66ce827e7790f3b22be2c32b8b141"
GATEWAY_CAPABILITIES_BASE_SHA256 = "fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e"
GATEWAY_CAPABILITIES_SOURCE_SHA256 = "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58"
GATEWAY_CAPABILITIES_MIGRATION_ID = "gateway-capabilities-v2"
GATEWAY_CAPABILITIES_V1_BASE_COMMIT = "1e7789d9948655adafc62615d00926d4049377cb"
GATEWAY_CAPABILITIES_V1_BASE_SHA256 = "6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8"
GATEWAY_CAPABILITY_BASES = {
    GATEWAY_CAPABILITIES_V1_BASE_COMMIT: {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_V1_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v1.md",
        "version": "0.1.0-dev.7",
    },
    GATEWAY_CAPABILITIES_BASE_COMMIT: {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.9",
    },
    "615e6e0984dedf5e53482ea3496f52fda0089c64": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.10",
    },
    "e9920a81af2ca57e0843c494c9241bceb9ee852c": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.14",
    },
    "29586ae1812de18759eea13b35877711d67be4bb": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.16",
    },
    "4e860a14efc0376661e05930d1394481d61162fd": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.19",
    },
    "f0a74d0aa000696c2f3c0ccd228e5e228f104890": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "ce7c30dd0023fc444ac8b6a35cd45e40e99a2beef69185896e6bbb9e4b48708f",
        "source_path": "migration-bases/gateway-capabilities-legacy-f0a74.md",
        "version": "0.1.0-dev.1",
    },
    "e46c51332114434575010fe75d7a3a585e76f52e": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.29",
    },
    "9fa3901e16c99b66569ca147c78c8c567ef2677c": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.31",
    },
    "397ab4a217b91487d6952e60f715c0f719fb3758": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.32",
    },
    "2c05d343d76b5b9e471a19e5457df49227f9c3e4": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.39",
    },
    "c62ece165bd211888192e6f3bed0569536b40568": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e",
        "source_path": "migration-bases/gateway-capabilities-dev30.md",
        "version": "0.1.0-dev.30",
    },
    "f0449ac02c74de7bf2c195b63e70a8198f842d97": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "94fdcb957799b917911da096ce4377773db07f426b31077232d00f6a444ca422",
        "source_path": "migration-bases/gateway-capabilities-rc2-f0449.md",
        "version": "0.1.0-rc.2",
    },
    "02f80f6c40089e7689b4e470c49b1b3289a13084": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.24",
    },
    "6ec2cf505cae86b296542a37fabaeaeb2d3ca254": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_BASE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-v2.md",
        "version": "0.1.0-dev.16",
        "routing_document_source_path": "migration-bases/gateway-routing-dev16-6ec2cf.md",
        "routing_document_sha256": "34252415bed39eb76328f8d775dfe03b29ce5ac8203e3598dbf854ed360cb435",
        "routing_document_blob_sha": "194a9fb652f6d8ac9225f8553e1bd485c9ff0869",
    },
    "c12ccf84905e40ab645cc883d153374b1e21260f": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea",
        "source_path": "migration-bases/gateway-capabilities-current-source.md",
        "version": "0.1.0-rc.2",
    },
    "174bcf2389a904b535635aa131632affc4e17d7e": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID,
        "sha256": "c8919cde179c72956381d3fd174ed891494125863c8110f0a18fd33e38003ea0",
        "source_path": "migration-bases/gateway-capabilities-rc4-self-document.md",
        "version": "0.1.1-rc.4",
        "skill_blob_sha": "273c55e9c67fc44f063dfbaf6f2b406de9d80e5a",
        "capability_catalog_path": ".github/agent-capabilities.md",
        "capability_catalog_blob_sha": "15a4ff3dc494e0c0838f67dd2218ecf3ad892066",
    },
    "72b81a9ec8310aa73dbd326dd56f411b64bac384": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea",
        "source_path": "migration-bases/gateway-capabilities-current-source.md",
        "version": "0.1.0-rc.5",
        "skill_blob_sha": "5ee15fa2dab3469d2e129e4aa8fa11c0567e954e",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "eaeb92a906dc8b6885f189dc38c670f68db407b5",
    },
    "55ec64eb37f031fd6a5fc92a323f0931fbf69e80": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.1.0-rc.5",
        "skill_blob_sha": "de32b01524b859c3a81ad9fcbd955c433671c1fa",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "fcf85840c6dfd8f3f68dd72d8a6bd1ef597f74fc": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.1.1-rc.5",
        "skill_blob_sha": "ee1547a72f9ac322826ba1554195d0bffc0b963f",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "5b34eb3008920a73ecaa1c714e2593ffe5b271e4": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.1.1",
        "skill_blob_sha": "2172469f904a5635cb7f83f0dfbd14381d17eb11",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "3ea399043c2cddc7610c15ce75771ba18af09a49": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.1.2",
        "skill_blob_sha": "8995b2532605d6f7a022f00c4c8af2360c27295b",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "3a4c433942f0f35d253efb3114a7ec351d3f075b": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.2.0",
        "skill_blob_sha": "6ec20e8815b46a76e3fea6132f5c8a0781a4956a",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "ae2c2dc23f7056016981f232f52e8bf6d718bd50": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.2.1",
        "skill_blob_sha": "74ca1d99009752b4d4780c6d90e124335c615d1b",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "a0c9a59c003816de20e03106278b654ad3d894e7": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.3.2",
        "skill_blob_sha": "c41cf58e9faf5c5b2565657ff12b3fcd0b2e34f0",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "86ae19a2c69c68d4b313d5480046d1590668b8ba": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.1.0",
        "skill_blob_sha": "7373f8a70e73e331d2f19ae22841918ae87ac313",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "aa4152fa0b4193078e78c1803b32bb343f19f3f8": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.1.0-rc.7",
        "skill_blob_sha": "1d0506784d03ebde7342a88cfc840a78ace843fa",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "8aaf71fd9bdbef1464c23f9057afc19cbfd6e281": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        "source_path": "migration-bases/gateway-capabilities-rc1-8aaf71.md",
        "version": "0.1.1-rc.1",
        "skill_blob_sha": "4d22631db96e7bffef8ec7e5cb10c30560e030a4",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
        "routing_document_source_path": "migration-bases/gateway-routing-v0.1.0-86ae.md",
        "routing_document_sha256": "f9fa1a7006594ac148c0d73b714f970d351bf8b97cc5e5211dca50e894582156",
        "routing_document_blob_sha": "6e92c8592ef61228246d98d2040e377e5dd2db1c",
    },
    "875be29368d8d49ce4d811ed21e9b6db635b5299": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        "source_path": "migration-bases/gateway-capabilities-rc2-875be.md",
        "version": "0.1.1-rc.2",
        "skill_blob_sha": "88b7e3c52c0f1527c0eeef1f89c3ccb23d0e592a",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
        "routing_document_source_path": "migration-bases/gateway-routing-rc2-875be.md",
        "routing_document_sha256": "c8919cde179c72956381d3fd174ed891494125863c8110f0a18fd33e38003ea0",
        "routing_document_blob_sha": "15a4ff3dc494e0c0838f67dd2218ecf3ad892066",
    },
    "ffb4ad06a19341c4f072181ba2191e0209228769": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58",
        "source_path": "migration-bases/gateway-capabilities-rc2-875be.md",
        "version": "0.1.1-rc.3",
        "skill_blob_sha": "a0514cae514076e849711391f86855068751f2d1",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
        "routing_document_source_path": "migration-bases/gateway-routing-rc2-875be.md",
        "routing_document_sha256": "c8919cde179c72956381d3fd174ed891494125863c8110f0a18fd33e38003ea0",
        "routing_document_blob_sha": "15a4ff3dc494e0c0838f67dd2218ecf3ad892066",
    },
    "8b0b156156411db9cc4ba964e71cbe420a0dc75a": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.3.3",
        "skill_blob_sha": "b5a4b5e9df966f78fddfea06159ecacff6b61357",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "1adf15e1a814099b07c9430b4a83ce0162de8e26": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.4.0",
        "skill_blob_sha": "9cc8845eafd29fdcfa18119ce93334098e2e5b6f",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "e2735e19014b2be88633d346fc465056b153a3f2": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": GATEWAY_CAPABILITIES_SOURCE_SHA256,
        "source_path": "migration-bases/gateway-capabilities-rc5-55ec64.md",
        "version": "0.8.3",
        "skill_blob_sha": "f46e6d4458c62745d9909249b99fff420e7ec15e",
        "capability_catalog_path": "templates/agent-capabilities.md",
        "capability_catalog_blob_sha": "66a3344912f9dcff353b2ae66fd0e1fbb0c5c8ec",
    },
    "10e7da0acfaeb97cfb211df63517dc7183ba522a": {
        "migration_id": GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID,
        "sha256": "bbcb1e4e04a8ea93147ea9babd738b71f5c2ce307c69f32b96b36eac6eb983aa",
        "source_path": "migration-bases/gateway-capabilities-v0.3.7.md",
        "version": "0.3.7",
    },

}

# Historical default branch-policy documents are accepted only for the exact
# published Bootstrap tag target recorded in the destination manifest.
HISTORICAL_BOOTSTRAP_BRANCH_POLICY_DOCUMENTS = {
    ("1.1.3", "944e2a687ca46dd47eab3f801056e1f9c04024bc"): {
        "docs/branch-naming-policy.md": {
            "blob_sha": "4bc328ac911699805d68eb4908c67a56a51384fd",
            "sha256": "deef1b9d9911c90f6455070b75d55c81473876140877fcf6b3110ea6424b0251",
            "source_path": "migration-bases/bootstrap-branch-policy-v1.1.3.md",
        },
    },
    ("1.1.4", "b4832535dfa02725f0585025fc3cc428d3c0d104"): {
        "docs/branch-naming-policy.md": {
            "blob_sha": "4bc328ac911699805d68eb4908c67a56a51384fd",
            "sha256": "deef1b9d9911c90f6455070b75d55c81473876140877fcf6b3110ea6424b0251",
            "source_path": "migration-bases/bootstrap-branch-policy-v1.1.3.md",
        },
    },
}
GATEWAY_ROUTING_START = "<!-- github-agent-gateway:required-operation-routing:start -->"
GATEWAY_ROUTING_END = "<!-- github-agent-gateway:required-operation-routing:end -->"
KNOWN_LEGACY_GATEWAY_REFS = {
    "5341146785be34cdf140892a7c965c1099321fc3",
    "354fb3ceb133764a8842abcb1f9d8f0879bf51f9",
    "f0a74d0aa000696c2f3c0ccd228e5e228f104890",
}


def _valid_actor_ids(value: Any) -> bool:
    return isinstance(value, list) and all(type(item) is int and item > 0 for item in value) and len(value) == len(set(value))


def _reconcile_legacy_policy(base: bytes, source: bytes, destination: bytes) -> dict[str, Any]:
    """Retire the legacy Gateway pin while preserving destination trust and task restrictions."""
    try:
        base_doc = json.loads(base.decode("utf-8"))
        source_doc = json.loads(source.decode("utf-8"))
        destination_doc = json.loads(destination.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_JSON_INVALID"}
    if not all(isinstance(item, dict) for item in (base_doc, source_doc, destination_doc)):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_SHAPE_CHANGED"}
    base_keys = {"schema_version", "gateway_ref", "trusted_actor_ids", "enabled_task_types"}
    source_keys = {"schema_version", "trusted_actor_ids", "enabled_task_types"}
    if set(base_doc) != base_keys or set(source_doc) != source_keys or not set(destination_doc).issubset(base_keys):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_SHAPE_CHANGED"}
    if any(item.get("schema_version") != 1 for item in (base_doc, source_doc, destination_doc)):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_SCHEMA_UNSUPPORTED"}
    if not isinstance(base_doc.get("gateway_ref"), str) or not re.fullmatch(r"[0-9a-f]{40}", base_doc["gateway_ref"]):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_BASE_GATEWAY_PIN_INVALID"}
    legacy_pin = destination_doc.get("gateway_ref")
    if legacy_pin is not None and (not isinstance(legacy_pin, str) or legacy_pin not in KNOWN_LEGACY_GATEWAY_REFS):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_DESTINATION_GATEWAY_PIN_UNRECOGNIZED"}
    allowed_tasks = {"inspect", "test", "build"}
    source_tasks = source_doc.get("enabled_task_types")
    destination_tasks = destination_doc.get("enabled_task_types")
    if (not isinstance(source_tasks, list) or not all(isinstance(task, str) for task in source_tasks)
        or set(source_tasks) != allowed_tasks or len(source_tasks) != len(allowed_tasks)
        or not isinstance(destination_tasks, list) or not all(isinstance(task, str) for task in destination_tasks)
        or len(destination_tasks) != len(set(destination_tasks)) or not set(destination_tasks).issubset(allowed_tasks)):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_TASK_TYPES_CHANGED"}
    actor_ids = destination_doc.get("trusted_actor_ids")
    if not _valid_actor_ids(actor_ids):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "POLICY_TRUSTED_ACTORS_INVALID"}
    merged_doc = dict(source_doc)
    merged_doc["trusted_actor_ids"] = actor_ids
    merged_doc["enabled_task_types"] = destination_tasks
    merged = (json.dumps(merged_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return {
        "status": "READY", "kind": "THREE_WAY_MERGE", "content": merged,
        "before_sha256": content_sha256(destination), "source_sha256": content_sha256(source),
        "after_sha256": content_sha256(merged), "base_sha256": content_sha256(base),
        "preserved_destination_changes": destination != base,
        "preserved_trusted_actor_ids": actor_ids,
        "preserved_enabled_task_types": destination_tasks,
        "retired_legacy_gateway_ref": legacy_pin,
    }


def _reconcile_gateway_capabilities(base: bytes, source: bytes, destination: bytes, expected_base_sha256: str, expected_source_sha256: str = GATEWAY_CAPABILITIES_BASE_SHA256) -> dict[str, Any]:
    """Replace only the exact pinned legacy routing section and preserve unrelated customization."""
    if content_sha256(base) != expected_base_sha256 or content_sha256(source) != expected_source_sha256:
        return {"status": "BLOCKED", "kind": "INVALID_RECONCILIATION_RULE", "reason": "GATEWAY_CAPABILITIES_BASE_NOT_PINNED"}
    try:
        base_text = base.decode("utf-8")
        source_text = source.decode("utf-8")
        destination_text = destination.decode("utf-8")
    except UnicodeDecodeError:
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "NON_UTF8_CONTENT"}
    if len(destination) > MAX_TEXT_BYTES or b"\x00" in destination:
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UNSUPPORTED_CONTENT"}
    heading = "## Required operation routing — do not stop at Connector capability gaps"
    base_index = base_text.find(heading)
    source_index = source_text.find(heading)
    if base_index < 0 or source_index < 0:
        return {"status": "BLOCKED", "kind": "INVALID_RECONCILIATION_RULE", "reason": "GATEWAY_ROUTING_SECTION_MISSING"}
    def routing_section(document: str, heading_index: int) -> str:
        end_index = document.find(GATEWAY_ROUTING_END, heading_index)
        section_end = end_index if end_index >= 0 else len(document)
        return document[heading_index:section_end].rstrip()

    old_section = routing_section(base_text, base_index)
    new_section = routing_section(source_text, source_index)
    managed_block = GATEWAY_ROUTING_START + "\n" + new_section + "\n" + GATEWAY_ROUTING_END
    has_start = GATEWAY_ROUTING_START in destination_text
    has_end = GATEWAY_ROUTING_END in destination_text
    if has_start or has_end:
        start_count = destination_text.count(GATEWAY_ROUTING_START)
        end_count = destination_text.count(GATEWAY_ROUTING_END)
        start_index = destination_text.find(GATEWAY_ROUTING_START)
        end_index = destination_text.find(GATEWAY_ROUTING_END)
        if start_count != 1 or end_count != 1 or start_index >= end_index:
            return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "GATEWAY_ROUTING_MARKER_CONFLICT"}
        if managed_block in destination_text:
            return {"status": "READY", "kind": "THREE_WAY_MERGE", "content": destination,
                    "before_sha256": content_sha256(destination), "source_sha256": content_sha256(source),
                    "after_sha256": content_sha256(destination), "base_sha256": content_sha256(base),
                    "preserved_destination_changes": True, "already_present": True}
        current_section = destination_text[start_index + len(GATEWAY_ROUTING_START):end_index].strip("\n")
        section_merge = three_way_merge(
            old_section.encode("utf-8"), new_section.encode("utf-8"), current_section.encode("utf-8")
        )
        if section_merge["status"] != "READY" or "content" not in section_merge:
            return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "GATEWAY_ROUTING_SECTION_OVERLAP"}
        merged_section = section_merge["content"].decode("utf-8").strip("\n")
        merged_block = GATEWAY_ROUTING_START + "\n" + merged_section + "\n" + GATEWAY_ROUTING_END
        merged = destination_text[:start_index] + merged_block + destination_text[end_index + len(GATEWAY_ROUTING_END):]
    elif new_section in destination_text:
        if destination_text.count(new_section) != 1:
            return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "GATEWAY_ROUTING_SECTION_AMBIGUOUS"}
        merged = destination_text.replace(new_section, managed_block, 1)
    elif old_section in destination_text:
        if destination_text.count(old_section) != 1:
            return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "GATEWAY_ROUTING_SECTION_AMBIGUOUS"}
        merged = destination_text.replace(old_section, managed_block, 1)
    elif heading in destination_text:
        destination_index = destination_text.find(heading)
        destination_section = destination_text[destination_index:].rstrip()
        section_merge = three_way_merge(
            old_section.encode("utf-8"), new_section.encode("utf-8"), destination_section.encode("utf-8")
        )
        if section_merge["status"] != "READY" or "content" not in section_merge:
            return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "GATEWAY_ROUTING_SECTION_OVERLAP"}
        merged_section = section_merge["content"].decode("utf-8").strip("\n")
        merged_block = GATEWAY_ROUTING_START + "\n" + merged_section + "\n" + GATEWAY_ROUTING_END
        prefix = destination_text[:destination_index].rstrip()
        merged = (prefix + "\n\n" if prefix else "") + merged_block + "\n"
    else:
        merged = destination_text.rstrip() + "\n\n" + managed_block + "\n"
    encoded = merged.encode("utf-8")
    if len(encoded) > MAX_GATEWAY_CAPABILITIES_BYTES:
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "GATEWAY_CAPABILITIES_SIZE_LIMIT"}
    return {
        "status": "READY", "kind": "THREE_WAY_MERGE", "content": encoded,
        "before_sha256": content_sha256(destination), "source_sha256": content_sha256(source),
        "after_sha256": content_sha256(encoded), "base_sha256": content_sha256(base),
        "preserved_destination_changes": destination != base, "already_present": False,
    }


def _reconcile_update_policy_schema(base: bytes, source: bytes, destination: bytes) -> dict[str, Any]:
    """Merge the canonical update-policy schema addition and migration IDs fail-closed."""
    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        document: dict[str, Any] = {}
        for key, value in pairs:
            if key in document:
                raise ValueError("duplicate JSON object key")
            document[key] = value
        return document

    try:
        base_doc = json.loads(base.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
        source_doc = json.loads(source.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
        destination_doc = json.loads(destination.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UPDATE_POLICY_SCHEMA_JSON_INVALID"}
    canonical_source = (json.dumps(source_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if canonical_source != source:
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UPDATE_POLICY_SCHEMA_SOURCE_NOT_CANONICAL"}

    def policy_shape(document: Any) -> tuple[Any, Any] | None:
        if not isinstance(document, dict):
            return None
        properties = document.get("properties")
        definitions = document.get("$defs")
        if not isinstance(properties, dict) or not isinstance(definitions, dict):
            return None
        return properties.get("update_policy"), definitions.get("update_policy")

    source_policy = policy_shape(source_doc)
    destination_policy = policy_shape(destination_doc)
    base_policy = policy_shape(base_doc)
    if (
        source_policy is None
        or destination_policy is None
        or source_policy[0] is None
        or not isinstance(source_policy[1], dict)
        or source_policy != destination_policy
        or (base_policy is not None and base_policy[0] is not None and base_policy != source_policy)
    ):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UPDATE_POLICY_SCHEMA_DIVERGED"}

    def migration_ids(document: Any) -> list[str] | None:
        try:
            values = document["$defs"]["managed_path"]["properties"]["reconciliation"]["properties"]["migration_id"]["enum"]
        except (KeyError, TypeError):
            return None
        if not isinstance(values, list) or not all(isinstance(item, str) and item for item in values):
            return None
        if len(values) != len(set(values)):
            return None
        return values

    base_ids = migration_ids(base_doc)
    source_ids = migration_ids(source_doc)
    destination_ids = migration_ids(destination_doc)
    if base_ids is None or source_ids is None or destination_ids is None:
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UPDATE_POLICY_MIGRATION_ENUM_INVALID"}
    if (
        source_ids[: len(base_ids)] != base_ids
        or destination_ids[: len(base_ids)] != base_ids
        or "update-policy-v1" not in source_ids
        or "update-policy-v1" not in destination_ids
    ):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UPDATE_POLICY_MIGRATION_ENUM_DIVERGED"}

    missing = object()
    conflict = object()
    enum_path = ("$defs", "managed_path", "properties", "reconciliation", "properties", "migration_id", "enum")

    def equal(left: Any, right: Any) -> bool:
        if left is missing or right is missing:
            return left is right
        return left == right

    def merge_json(base_value: Any, source_value: Any, destination_value: Any, path: tuple[str, ...]) -> Any:
        if path == enum_path:
            values = (base_value, source_value, destination_value)
            if not all(isinstance(value, list) for value in values):
                return conflict
            base_list, source_list, destination_list = values
            if (
                not all(isinstance(item, str) and item for value in values for item in value)
                or any(len(value) != len(set(value)) for value in values)
                or source_list[: len(base_list)] != base_list
                or destination_list[: len(base_list)] != base_list
            ):
                return conflict
            result = list(base_list)
            for value in (source_list, destination_list):
                for item in value[len(base_list) :]:
                    if item not in result:
                        result.append(item)
            return result
        if equal(source_value, base_value):
            return destination_value
        if equal(destination_value, base_value):
            return source_value
        if equal(source_value, destination_value):
            return source_value
        object_values = (base_value, source_value, destination_value)
        if all(value is missing or isinstance(value, dict) for value in object_values):
            keys: list[str] = []
            for value in object_values:
                if isinstance(value, dict):
                    for key in value:
                        if key not in keys:
                            keys.append(key)
            result: dict[str, Any] = {}
            for key in keys:
                child = merge_json(
                    base_value.get(key, missing) if isinstance(base_value, dict) else missing,
                    source_value.get(key, missing) if isinstance(source_value, dict) else missing,
                    destination_value.get(key, missing) if isinstance(destination_value, dict) else missing,
                    path + (key,),
                )
                if child is conflict:
                    return conflict
                if child is not missing:
                    result[key] = child
            return result
        return conflict

    merged_doc = merge_json(base_doc, source_doc, destination_doc, ())
    if merged_doc is conflict or not isinstance(merged_doc, dict):
        return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "reason": "UPDATE_POLICY_SCHEMA_OVERLAPPING_EDITS"}
    encoded = (json.dumps(merged_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return {
        "status": "READY",
        "kind": "THREE_WAY_MERGE",
        "content": encoded,
        "before_sha256": content_sha256(destination),
        "source_sha256": content_sha256(source),
        "after_sha256": content_sha256(encoded),
        "preserved_destination_changes": destination != base and encoded != source,
    }


def reconcile_file(
    *,
    path: str,
    source: bytes,
    source_mode: str,
    destination: bytes,
    destination_mode: str,
    base: bytes | None = None,
    rule: dict[str, Any] | None = None,
    source_sha256: str = GATEWAY_CAPABILITIES_SOURCE_SHA256,
) -> dict[str, Any]:
    """Classify exact equality, mode-only drift, safe three-way merge, or conflict."""
    if source_mode not in ("100644", "100755") or destination_mode not in ("100644", "100755"):
        return {"status": "BLOCKED", "kind": "UNSAFE_MODE", "path": path}
    if source == destination:
        if source_mode == destination_mode:
            return {"status": "READY", "kind": "IDENTICAL", "path": path, "content": source, "mode": source_mode}
        return {
            "status": "READY", "kind": "MODE_ONLY_DRIFT", "path": path,
            "content": source, "mode": source_mode,
            "before_sha256": content_sha256(destination), "after_sha256": content_sha256(source),
            "before_mode": destination_mode, "after_mode": source_mode,
            "migration_id": "mode-only-drift-v1", "reconciliation_version": RECONCILIATION_VERSION,
        }
    if base is not None and rule is not None:
        try:
            validated = validate_rule(rule, base)
        except ValueError as exc:
            return {"status": "BLOCKED", "kind": "INVALID_RECONCILIATION_RULE", "path": path, "reason": str(exc)}
        migration_id = validated["migration_id"]
        if migration_id == "legacy-inspect-preserve-v1":
            if destination != base:
                return {
                    "status": "BLOCKED",
                    "kind": "UNRECOGNIZED_LEGACY_INSPECT_CUSTOMIZATION",
                    "path": path,
                    "reason": "destination does not exactly match the pinned legacy inspect snapshot",
                }
            return {
                "status": "READY",
                "kind": "PRESERVED_REPOSITORY_OWNED",
                "path": path,
                "content": destination,
                "mode": destination_mode,
                "before_sha256": content_sha256(destination),
                "after_sha256": content_sha256(destination),
                "before_mode": destination_mode,
                "after_mode": destination_mode,
                "migration_id": migration_id,
                "reconciliation_version": RECONCILIATION_VERSION,
                "base_sha256": validated["base_sha256"],
                "preserved_destination_changes": False,
                "reason": "exact historical inspect task is retained byte-for-byte and mode-for-mode as repository-owned state",
            }
        if migration_id == "update-policy-v1":
            if path != "bootstrap-manifest.schema.json":
                return {"status": "BLOCKED", "kind": "THREE_WAY_CONFLICT", "path": path, "reason": "UPDATE_POLICY_MIGRATION_PATH_UNSUPPORTED"}
            merged = _reconcile_update_policy_schema(base, source, destination)
        elif migration_id == "legacy-agent-policy-v1":
            merged = _reconcile_legacy_policy(base, source, destination)
        elif migration_id in ("gateway-capabilities-v1", GATEWAY_CAPABILITIES_MIGRATION_ID, "gateway-capabilities-legacy-f0a74-v1"):
            if migration_id == "gateway-capabilities-legacy-f0a74-v1":
                expected_base_sha = validated["base_sha256"]
            else:
                expected_base_sha = GATEWAY_CAPABILITIES_BASE_SHA256 if migration_id == GATEWAY_CAPABILITIES_MIGRATION_ID else GATEWAY_CAPABILITIES_V1_BASE_SHA256
            merged = _reconcile_gateway_capabilities(base, source, destination, expected_base_sha)
        elif migration_id == GATEWAY_CHILD_CAPABILITIES_RC4_SELF_DOCUMENT_MIGRATION_ID:
            # Replace the known RC4 repository self-document with the consumer template.
            # Whole-file merge preserves only non-conflicting destination-specific edits.
            merged = three_way_merge(base, source, destination)
        elif migration_id == GATEWAY_CHILD_CAPABILITIES_MIGRATION_ID:
            merged = _reconcile_gateway_capabilities(
                base, source, destination, validated["base_sha256"], source_sha256
            )
        else:
            merged = three_way_merge(base, source, destination)
        if merged["status"] == "READY" and "content" in merged:
            if "kind" not in merged:
                merged = {**merged, "kind": "THREE_WAY_MERGE"}
            return {
                **merged,
                "path": path, "mode": source_mode,
                "before_mode": destination_mode, "after_mode": source_mode,
                "migration_id": migration_id, "reconciliation_version": RECONCILIATION_VERSION,
                "base_sha256": validated["base_sha256"],
            }
        return {"status": "BLOCKED", "kind": merged.get("kind", "THREE_WAY_CONFLICT"),
            "path": path, "reason": merged.get("reason", "THREE_WAY_CONFLICT")}
    return {
        "status": "BLOCKED", "kind": "DESTINATION_PATH_COLLISION", "path": path,
        "before_sha256": content_sha256(destination), "source_sha256": content_sha256(source),
    }
