# Versioned adoption reconciliation contract

## Safety model

Adoption and existing-adopter Template Update remain all-or-nothing. The default collision behavior is still `BLOCKED`. Reconciliation is opt-in per managed-path manifest entry and requires a versioned, allowlisted migration identifier plus an immutable base file whose SHA-256 matches the manifest. Template Update loads that base only from the exact pinned Bootstrap source commit. Unknown migration IDs, missing bases, unsafe modes, invalid text, stale destination heads, and overlapping edits fail closed.

## Supported decisions

- `IDENTICAL`: bytes and mode match; adopt without rewriting.
- `MODE_ONLY_DRIFT`: bytes match but the executable bit differs; write the same bytes with the source mode and record before/after mode evidence.
- `THREE_WAY_MERGE`: merge disjoint UTF-8 line edits against a pinned base. Preserve destination-only edits. The merged bytes are embedded in the immutable plan and independently digest-checked before the PR tree is created.
- `DESTINATION_PATH_COLLISION` / `THREE_WAY_CONFLICT`: no write for the conflicted path; any conflict blocks the complete transaction.

## Rule format

```json
{
  "reconciliation": {
    "version": 1,
    "migration_id": "legacy-agent-policy-v1",
    "base_source_path": "migration-bases/agent-policy-v1.json",
    "base_sha256": "<64 lowercase hex characters>"
  }
}
```

The schema restricts migration IDs to `legacy-agent-policy-v1`, `legacy-agent-workflow-v1`, `gateway-capabilities-v1`, `gateway-capabilities-v2`, and `gateway-child-capabilities-v1`. The first four remain the Bootstrap manifest's own template-reconciliation contracts. `gateway-child-capabilities-v1` is separate: it reconciles the exact Gateway child result against a historical Gateway template selected from the destination's immutable locator/Skill-lock pair. Every base is loaded from the exact pinned Bootstrap source commit; it is never fetched from a floating branch or inferred from destination text.

## Plan and Apply binding

The composite plan carries per-path owner, migration ID, before/after content SHA-256, before/after mode, rationale, and Gateway-child validation state. `reconciliation_evidence` is a canonical plan field and therefore contributes to `plan_digest`. Apply re-reads the exact destination base SHA, recomputes the plan, verifies the embedded merged-content digest, and refuses any stale head or changed plan. No default-branch writes are performed.

## Limitations

This merge engine is intentionally conservative and line-oriented. It does not merge binary or non-UTF-8 files, JSON semantic structures, YAML semantics, or overlapping edits. The allowlisted migration IDs are capabilities, not blanket permission: a migration is enabled only when the exact manifest entry supplies a verified base and migration metadata. Do not register a legacy policy/workflow migration until its historical base blob and transformation have been verified at a pinned source revision.

## Immutable migration registrations

The manifest pins historical file blobs by source commit and SHA-256. The migration inputs are committed under `migration-bases/` and are never loaded from a floating branch:

- `legacy-agent-policy-v1`: Bootstrap commit `d0618b21528c93166e3e0142d08a424a783e7e2c`, `.github/agent-policy.json`, SHA-256 `8223034dc051834872470114dc6c5e9a3e8d19cd1e6daa9f059d41add59b6b6b`. The semantic migration retires only the old Gateway pin and preserves destination trusted actor IDs and any stricter supported task-type subset.
- `legacy-agent-workflow-v1`: Bootstrap commit `d0618b21528c93166e3e0142d08a424a783e7e2c`, `.github/workflows/agent-task.yml`, SHA-256 `c6948ac484684c8432382709bad376621454b1c071578ac594342e0b1877ff2c`. Disjoint workflow edits merge; overlapping edits block.
- `gateway-capabilities-v1`: Gateway commit `1e7789d9948655adafc62615d00926d4049377cb`, `templates/agent-capabilities.md`, SHA-256 `6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8`. Only the exact Required operation routing section is appended to a customized capability document; partial or conflicting managed sections block.

The policy migration is gated by a verified Gateway `BOOTSTRAP_CHILD` result in the same composite plan. Unknown task types, invalid actor IDs, unsupported policy shapes, stale bases, binary files, partial routing markers, and overlapping edits fail closed. No migration base is inferred from a destination file.


The current Gateway child source is pinned at the stable `v0.1.0` release commit `86ae19a2c69c68d4b313d5480046d1590668b8ba` (`0.1.0`). The returned `.github/agent-capabilities.md` must match SHA-256 `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58` before any child reconciliation. `GATEWAY_CAPABILITY_BASES` selects a base only when the destination's immutable `.github/agent-gateway.json` locator and `.github/agent-gateway-skill.json` lock agree on both ref and version. Verified historical refs include `f0449ac02c74de7bf2c195b63e70a8198f842d97` (`0.1.0-rc.2`, exact snapshot SHA-256 `94fdcb957799b917911da096ce4377773db07f426b31077232d00f6a444ca422`), `02f80f6c40089e7689b4e470c49b1b3289a13084` (`0.1.0-dev.24`, existing v2 snapshot SHA-256 `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e`), `6ec2cf505cae86b296542a37fabaeaeb2d3ca254` (`0.1.0-dev.16`, same exact v2 bytes), and `c12ccf84905e40ab645cc883d153374b1e21260f` (`0.1.0-rc.2`, snapshot SHA-256 `28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea`). The older `72b81a9ec8310aa73dbd326dd56f411b64bac384` RC5 lock also uses the exact `28c7813dc0c2f3534ad09011655a5b11edd83696ab24dee0e84bf5f7ee8513ea` snapshot; the later `55ec64` RC5, historical `aa4152fa0b4193078e78c1803b32bb343f19f3f8` RC7, and current stable `86ae19a2c69c68d4b313d5480046d1590668b8ba` share the separate `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58` snapshot. Each ref is selected by its exact commit and version. A heading match or similar-looking routing text is insufficient: if the exact historical routing section differs, return `GATEWAY_ROUTING_SECTION_CUSTOMIZED`; if the ref is unregistered or lock/locator parity fails, return `GATEWAY_CAPABILITY_BASE_UNKNOWN`. Destination-only sections remain untouched. No base is guessed.
