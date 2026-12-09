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

The schema restricts migration IDs to `legacy-agent-policy-v1`, `legacy-agent-workflow-v1`, and `gateway-capabilities-v1`. The base is loaded from the exact pinned Bootstrap source commit; it is never fetched from a floating branch or inferred from the destination.

## Plan and Apply binding

The composite plan carries per-path owner, migration ID, before/after content SHA-256, before/after mode, rationale, and Gateway-child validation state. `reconciliation_evidence` is a canonical plan field and therefore contributes to `plan_digest`. Apply re-reads the exact destination base SHA, recomputes the plan, verifies the embedded merged-content digest, and refuses any stale head or changed plan. No default-branch writes are performed.

## Limitations

This merge engine is intentionally conservative and line-oriented. It does not merge binary or non-UTF-8 files, JSON semantic structures, YAML semantics, or overlapping edits. The allowlisted migration IDs are capabilities, not blanket permission: a migration is enabled only when the exact manifest entry supplies a verified base and migration metadata. Do not register a legacy policy/workflow migration until its historical base blob and transformation have been verified at a pinned source revision.