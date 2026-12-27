# Template Update Preview/Apply Contract v1

The Bootstrap template updater exposes a credential-agnostic Python API for existing schema-v2 adopters. The caller owns GitHub App authentication and injects an object implementing `graphql(query, variables)` and `rest(method, endpoint, payload)`; Bootstrap never mints, stores, or discovers credentials.

## API

Import `preview_template_update`, `apply_template_update`, and `idempotency_key_for_preview` from `template_update_contract`.

- `preview_template_update(..., github_api_client=client)` runs the existing composite planner with `preview_only=True`. It must return `no_writes=true` and `writes_performed=false`. A READY result binds the exact immutable source commit, destination default-branch SHA, plan digest, changed paths, and audit plan.
- `preview_template_update(..., existing_pr_context={...})` additionally supports an initial-adoption PR whose manifest exists only on the PR head. The object must contain exactly `pull_request_number`, `tracking_issue_number`, `head_branch`, and `head_sha`. Bootstrap verifies that the PR and Issue are open in the same repository, the PR body links the exact Issue, the base branch is the destination default branch, and the head branch ref still equals the supplied immutable SHA.
- The canonical plan expands that request context with `base_branch`, `destination_base_sha`, `merge_base_sha`, `base_is_ancestor`, the complete `merge_policy` snapshot, and the exact `pr_delta`. All of these fields are validated and included in the plan digest so Apply cannot change the destination's ancestry or merge-policy decision after Preview.
- Existing-PR Preview constructs a virtual destination tree from the merge base, PR head, and current default-branch head. It binds the merge-base SHA, complete changed-file inventory, and per-path action/content digest into the plan. Non-overlapping text changes are merged; overlapping edits, delete/modify conflicts, unsupported file modes, binary/unreadable content, renames/copies, or incomplete file inventories fail closed. When the destination has moved the full AGENTS guide to `AGENTS.full.md`, the merge preserves that file and the compact root `AGENTS.md`, transplanting only the exact marked Bootstrap/Gateway guidance blocks from the adoption PR.
- `apply_template_update(preview, idempotency_key=..., github_api_client=client)` accepts only a READY Preview, checks that the top-level digest equals the embedded plan ID, verifies the payload-bound idempotency key, then reruns the same planner and passes the exact digest and destination base SHA to the Apply engine.
- For a new consumer update, Preview reads the destination's exact default-branch naming contract. It parses only a literal `PATTERN = re.compile(...)` assignment or a machine-readable `branch-policy.json` pattern; it never executes destination code. The source path, exact content SHA-256, and pattern are bound into the canonical plan digest. Apply selects a deterministic candidate accepted by that policy (no-slug or `update-shared-template` slug); unsupported, conflicting, or unparseable policy fails closed before ref creation. When no destination branch policy artifact exists, Bootstrap's no-slug default applies. Self-adoption always uses Bootstrap's own no-slug contract.
- For a normal existing-adopter update, Apply creates/reuses an issue-linked branch and PR. For `existing_pr_context`, Apply updates the exact existing PR branch in place: the new merge commit has parents `[original_pr_head_sha, current_default_branch_sha]`, and the existing branch ref advances with `force=false`. It creates no new Issue, branch, or PR. It never writes the default branch or auto-merges.
- The idempotency key is SHA-256 over target repository, source repository, source commit, destination base SHA, Preview digest, and—when present—the exact `existing_pr_context`. Any changed payload produces a different key and the prior key is rejected. An exact Apply replay is recognized only when the current PR head contains the exact operation marker and the expected two-parent order; the replay performs no additional writes.
- The verified Gateway BOOTSTRAP_CHILD result is a required Preview and Apply input for this v1 composite contract. It is included in the canonical plan digest; Apply must receive the same verified child result or the recomputed digest will not match. Gateway may also inject an explicit trusted commit identity resolved from its actor allowlist; Bootstrap validates and forwards it without reading local Git identity or environment variables.
- When the Gateway child contract is enabled, Preview also emits `gateway_compatibility` (contract version, status, exact workflow paths/blob SHA-256 digests, missing checks, and remediation). It validates the Bootstrap-managed `agent-task.yml`, `initialize-template.yml`, and retired `template-update.yml` inputs, correlation run-names, lifecycle markers, and least-privilege workflow permissions from the immutable source profile. The object is included in the canonical plan digest and recomputed by Apply. This is a source-template check only; it does not claim to verify the live Gateway App installation, deployed Gateway SHA, or target App permissions.

## Ownership and failure behavior

Only `bootstrap-managed` paths are eligible for update. `repository-owned`, `owner-managed`, and `externally-managed` paths remain untouched. Untracked branch-governance collisions recognized by the explicit preservation policy are recorded as `repository-owned`; all other untracked destination collisions, retired source ownership, unsafe paths, unapproved local drift, invalid source digests, stale destination bases, and Preview digest mismatches fail closed.

### Previously applied destination drift

When a destination manifest records `applied_state.status=APPLIED` and the exact Bootstrap `applied_state.source_commit`, Preview may use that immutable source commit as the three-way merge base for a Bootstrap-managed path. The source commit must be an ancestor of the requested source commit, the path must exist at that commit, and the base bytes must match the path's recorded `source_sha256` (or the legacy `sha256` field when no source digest has yet been recorded). A mismatch, missing object, unsupported mode, binary/oversized content, or overlapping edit remains blocked.

A successful update records both the resulting destination-content digest in `sha256` and the new pristine source digest in `source_sha256`. This keeps subsequent updates anchored to the exact prior source baseline even when a previous merge preserved destination edits. The merge combines only disjoint UTF-8 line edits; it never inserts conflict markers or chooses one side for overlapping changes.

An untracked destination collision matching a recognized branch-governance path is preserved byte-for-byte and recorded as `repository-owned` in the destination manifest. It is included in Preview ownership evidence and excluded from Bootstrap writes on subsequent updates. Other untracked collisions remain blocking.

## Minimal integration

```python
from pathlib import Path
from template_update_contract import preview_template_update, apply_template_update

preview = preview_template_update(
    target_repository="owner/consumer",
    source_commit="<40-character-source-sha>",
    source_root=Path("/workspace/bootstrap-at-source-sha"),
    github_api_client=app_backed_client,
    gateway_child_result=verified_gateway_child_result,
)
if preview["status"] != "READY":
    raise RuntimeError(f"Preview blocked: {preview['status']}")

result = apply_template_update(
    preview,
    idempotency_key=preview["idempotency_key"],
    source_root=Path("/workspace/bootstrap-at-source-sha"),
    github_api_client=app_backed_client,
    gateway_child_result=verified_gateway_child_result,
)
```

The stable JSON envelope is defined in [template-update-contract-v1.schema.json](../../schemas/template-update-contract-v1.schema.json). Contract tests run with `python -m unittest discover -s tests -p 'test_template_update_contract.py'`.


## Existing-adoption PR example

For an initial adoption PR, pass the exact identity captured from the open PR and its linked tracking Issue. The same object must be supplied to Apply through the Preview envelope:

```python
existing_pr_context = {
    "pull_request_number": 398,
    "tracking_issue_number": 397,
    "head_branch": "chore/issue-397-bootstrap-adoption",
    "head_sha": "<exact-40-character-pr-head-sha>",
}

preview = preview_template_update(
    target_repository="owner/consumer",
    source_commit="<40-character-source-sha>",
    source_root=Path("/workspace/bootstrap-at-source-sha"),
    github_api_client=app_backed_client,
    gateway_child_result=verified_gateway_child_result,
    existing_pr_context=existing_pr_context,
)
# Review the exact PR delta, merge-base evidence, and changed paths.
# Apply only the returned READY Preview and its exact idempotency key.
result = apply_template_update(
    preview,
    idempotency_key=preview["idempotency_key"],
    source_root=Path("/workspace/bootstrap-at-source-sha"),
    github_api_client=app_backed_client,
    gateway_child_result=verified_gateway_child_result,
)
```

## Repository administration is a separate lifecycle

Template Update Preview/Apply reconciles repository files only. It must not mutate GitHub repository settings, rulesets, branch protection, Actions permissions, or App installations. When a legacy destination manifest lacks `repository_administration`, the proposed manifest backfills only the desired contract from the exact pinned Bootstrap source and initializes destination evidence to `NOT_OBSERVED` / `NOT_REQUESTED`; it never copies source observations or Gateway operation evidence. If the destination already has the block, preserve its complete destination-owned observation and reconciliation state. After the content PR is merged, the caller must invoke the separate post-merge administrative audit described in [Repository administration reconciliation](../architecture/repository-administration-reconciliation.md), correlated to the exact merged PR and SHA. File-sync success and repository-administration status are separate. If the target manifest declares `allow_auto_merge=true` and the observed repository setting is false, report `NEEDS_UPDATE`; do not attempt PR-level Auto-merge. An administrator-authorized reconciliation may use the configured Gateway GH-024 operation only after verifying the exact deployed operation implementation, schema, permission, and pinned Skill compatibility, and must independently read back the resulting setting. A missing Gateway capability or insufficient read/write permission is an explicit `BLOCKED`, `FORBIDDEN`, or `UNKNOWN` result, not a successful template update.
