# Versioned adoption reconciliation contract

## Safety model

Adoption and existing-adopter Template Update remain all-or-nothing. The default collision behavior is still `BLOCKED`. Reconciliation is opt-in per managed-path manifest entry and requires a versioned, allowlisted migration identifier plus an immutable base file whose SHA-256 matches the manifest. Template Update loads that base only from the exact pinned Bootstrap source commit. Unknown migration IDs, missing bases, unsafe modes, invalid text, stale destination heads, and overlapping edits fail closed.

## Supported decisions

- `IDENTICAL`: bytes and mode match; adopt without rewriting.
- `MODE_ONLY_DRIFT`: bytes match but the executable bit differs; write the same bytes with the source mode and record before/after mode evidence.
- `PRESERVED_REPOSITORY_OWNED`: an exact pinned legacy snapshot is retained byte-for-byte and mode-for-mode, omitted from write operations, and recorded as repository-owned in the adopted manifest. Any deviation from that exact snapshot is blocked.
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

The schema restricts migration IDs to `legacy-agent-policy-v1`, `legacy-agent-workflow-v1`, `legacy-inspect-preserve-v1`, `gateway-capabilities-v1`, `gateway-capabilities-v2`, `gateway-child-capabilities-v1`, and `gateway-capabilities-rc4-self-document-v1`. The first four remain the Bootstrap manifest's own template-reconciliation contracts. `gateway-child-capabilities-v1` reconciles the exact Gateway child result against a historical Gateway template selected from the destination's immutable locator/Skill-lock pair. The one-time `gateway-capabilities-rc4-self-document-v1` migration replaces the known RC4 repository-root self-document with the standard consumer template using a whole-file three-way merge; only non-conflicting destination edits survive. Every base is loaded from the exact pinned Bootstrap source commit; it is never fetched from a floating branch or inferred from destination text. The `legacy-inspect-preserve-v1` rule accepts only an exact historical inspect-task blob; it preserves that blob and its original mode as repository-owned state, while new repositories still receive the canonical managed task.

## Plan and Apply binding

The composite plan carries per-path owner, migration ID, before/after content SHA-256, before/after mode, rationale, and Gateway-child validation state. `reconciliation_evidence` is a canonical plan field and therefore contributes to `plan_digest`. Apply re-reads the exact destination base SHA, recomputes the plan, verifies the embedded merged-content digest, and refuses any stale head or changed plan. No default-branch writes are performed.

## Limitations

Gateway capability reconciliation is bounded to 65,536 UTF-8 bytes per resulting document. This supports the observed 24,795-character customized adopter document with headroom while remaining bounded; larger results fail closed with `GATEWAY_CAPABILITIES_SIZE_LIMIT`. This limit applies to the merged result and never permits truncation.\n\nThis merge engine is intentionally conservative and line-oriented. It does not merge binary or non-UTF-8 files, JSON semantic structures, YAML semantics, or overlapping edits. The allowlisted migration IDs are capabilities, not blanket permission: a migration is enabled only when the exact manifest entry supplies a verified base and migration metadata. Do not register a legacy policy/workflow migration until its historical base blob and transformation have been verified at a pinned source revision.

## Immutable migration registrations

The manifest pins historical file blobs by source commit and SHA-256. The migration inputs are committed under `migration-bases/` and are never loaded from a floating branch:

- `legacy-agent-policy-v1`: Bootstrap commit `d0618b21528c93166e3e0142d08a424a783e7e2c`, `.github/agent-policy.json`, SHA-256 `8223034dc051834872470114dc6c5e9a3e8d19cd1e6daa9f059d41add59b6b6b`. The semantic migration retires only the old Gateway pin and preserves destination trusted actor IDs and any stricter supported task-type subset.
- `legacy-agent-workflow-v1`: Bootstrap commit `d0618b21528c93166e3e0142d08a424a783e7e2c`, `.github/workflows/agent-task.yml`, SHA-256 `c6948ac484684c8432382709bad376621454b1c071578ac594342e0b1877ff2c`. Disjoint workflow edits merge; overlapping edits block.
- `gateway-capabilities-v1`: Gateway commit `1e7789d9948655adafc62615d00926d4049377cb`, `templates/agent-capabilities.md`, SHA-256 `6b10f18a9c8fca638dad8a699b23197546b16c43e39de764197d63165dbe16c8`. Only the exact Required operation routing section is appended to a customized capability document; partial or conflicting managed sections block.

The policy migration is gated by a verified Gateway `BOOTSTRAP_CHILD` result in the same composite plan. Unknown task types, invalid actor IDs, unsupported policy shapes, stale bases, binary files, partial routing markers, and overlapping edits fail closed. No migration base is inferred from a destination file.


The legacy Gateway dev29 locator `e46c51332114434575010fe75d7a3a585e76f52e` with Skill lock version `0.1.0-dev.29` is also mapped to the verified v2 capability base because its `templates/agent-capabilities.md` bytes exactly match the pinned migration base. The locator and Skill lock must both match; no version-only fallback is permitted.

The current Gateway child source is pinned at post-publication self-pin commit `1adf15e1a814099b07c9430b4a83ce0162de8e26` (`VERSION` 0.4.0) with Skill blob `9cc8845eafd29fdcfa18119ce93334098e2e5b6f`. Its exact `templates/agent-capabilities.md` bytes are identical to the verified 0.3.3 snapshot (SHA-256 `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58`), so the existing immutable snapshot is reused under a distinct commit/version mapping without a version-only fallback. The 0.3.3 source `8b0b156156411db9cc4ba964e71cbe420a0dc75a` remains a historical mapping. Gateway `0.3.2` source `a0c9a59c003816de20e03106278b654ad3d894e7`, `0.2.0` source `3a4c433942f0f35d253efb3114a7ec351d3f075b`, `0.1.2` source `3ea399043c2cddc7610c15ce75771ba18af09a49`, and `0.1.1` source `5b34eb3008920a73ecaa1c714e2593ffe5b271e4` remain immutable historical mappings. The previous RC5 source `fcf85840c6dfd8f3f68dd72d8a6bd1ef597f74fc` remains a historical immutable mapping. The returned `.github/agent-capabilities.md` must be sourced from the pinned manifest's `templates/agent-capabilities.md` and match SHA-256 `b14c433a269befb1060b4d86a852c1c9c8d371063fbcae834e0c9c22e5fe0f58` before any child reconciliation. `GATEWAY_CAPABILITY_BASES` selects a base only when the destination's immutable locator and Skill lock agree on both ref and version. Gateway RC4 commit `174bcf2389a904b535635aa131632affc4e17d7e` is registered only as a legacy base for its misdeclared repository-root self-document (SHA-256 `c8919cde179c72956381d3fd174ed891494125863c8110f0a18fd33e38003ea0`); it is never accepted as a current consumer source. Historical refs remain bound to their exact commit, version, snapshot bytes, and source path. A heading match or similar-looking routing text is insufficient; customized routing sections, unknown refs, and lock/locator mismatches fail closed. Destination-only sections remain untouched; no base is guessed.


The `legacy-inspect-preserve-v1` migration is deliberately distinct from the older `legacy-inspect-v1` normalizer. It accepts only the exact pinned legacy inspect blob, preserves its original bytes and mode, and causes initial adoption to record `.github/agent-tasks/inspect.sh` as `repository-owned`. A changed or unrecognized destination is blocked. New installations without the legacy file still receive the canonical managed task.

## Forward schema-v2 contract updates

For an existing schema-v2 adopter, validate the destination manifest against the exact pinned Bootstrap source schema for the requested Template Update. The destination's installed `bootstrap-manifest.schema.json` is itself a Bootstrap-managed path and may be older than the pinned source; validating the manifest against that stale schema before planning the schema replacement would prevent supported new values from ever reaching the update PR.

The destination schema document must still be valid JSON on the supported Draft 2020-12 contract. Its content is reconciled as an ordinary managed path using the manifest's exact historical base, ownership, digest, and three-way merge rules. Exact, non-conflicting destination edits remain preservable; missing/unknown bases, conflicting edits, unsafe modes, or manifest values invalid under the pinned source schema remain fail-closed with no partial operations. This is a Template Update, not initial adoption, and it does not authorize direct writes or default-branch mutation.
