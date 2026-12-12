# Versioned adoption reconciliation contract

## Safety model

Adoption remains all-or-nothing. The default collision behavior is still `BLOCKED`. Reconciliation is opt-in per managed-path manifest entry and requires a versioned, allowlisted migration identifier plus an immutable base file whose SHA-256 matches the manifest. Unknown migration IDs, missing bases, unsafe modes, invalid text, stale destination heads, and overlapping edits fail closed.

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

The schema restricts migration IDs to `legacy-agent-policy-v1`, `legacy-agent-workflow-v1`, `gateway-capabilities-v1`, and `gateway-capabilities-v2`. The base is loaded from the exact pinned Bootstrap source commit; it is never fetched from a floating branch or inferred from the destination.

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


The current Gateway source is pinned at `2c05d343d76b5b9e471a19e5457df49227f9c3e4` (`0.1.0-dev.39`). Capability migration bases are selected only from the destination's immutable `.github/agent-gateway-skill.json` ref: `1e7789d9948655adafc62615d00926d4049377cb` uses `gateway-capabilities-v1` (`migration-bases/gateway-capabilities-v1.md`, SHA-256 `6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8`); `bf0f9a8904b66ce827e7790f3b22be2c32b8b141`, `e9920a81af2ca57e0843c494c9241bceb9ee852c`, `29586ae1812de18759eea13b35877711d67be4bb`, `c62ece165bd211888192e6f3bed0569536b40568`, `9fa3901e16c99b66569ca147c78c8c567ef2677c`, and `397ab4a217b91487d6952e60f715c0f719fb3758` use `gateway-capabilities-v2` (`migration-bases/gateway-capabilities-v2.md`, SHA-256 `fb2a3c7a1d4df5c9f1e94af6e1fc252a99ab4f0087cdae529ed2ac1ae291821e`), because the installed template blob is unchanged across those source revisions. Gateway dev32 is therefore a known historical base even though the current Bootstrap child source is dev39. An unknown or missing lock for an existing capability document blocks migration; no base is guessed.
