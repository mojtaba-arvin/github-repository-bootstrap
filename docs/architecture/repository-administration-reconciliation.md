# Repository administration reconciliation

## Purpose and boundary

Bootstrap has two independent state domains:

1. **Repository content** — files represented by `desired_state.managed_paths`, reconciled through the normal immutable-source, issue-linked PR workflow.
2. **GitHub administration** — repository settings, rulesets, branch protection, Actions permissions, App installations, collaborators, environments, and other resources that are not Git files.

A successful file Preview, Apply, adoption PR, or manifest update is never evidence that GitHub administration is configured. Administrative state must be observed and reconciled independently.

## Manifest contract

Schema-v2 manifests may carry the optional `repository_administration` object (contract version 1). It contains:

- `desired`: policy intent, not an assertion about current GitHub state.
- `observed`: values read from the exact destination repository, observation timestamp, and explicit completeness status.
- `reconciliation`: operation identity, terminal status, and independent read-back result.

The default Bootstrap baseline is intentionally narrow:
- `allow_auto_merge = true`.
- `delete_branch_on_merge = true`.
- `can_approve_pull_request_reviews = true`, which corresponds to GitHub's **Allow GitHub Actions to create and approve pull requests** setting.
- Preserve the destination's existing `default_workflow_permissions` value (`read` or `write`); this reconciliation must never broaden it.

- Preserve the destination's existing enabled merge methods.
- Preserve all existing rulesets and branch protection except the explicitly Bootstrap-managed rulesets named `canonical-branch-naming`, `protected-semver-tags`, and `standard-main-governance`; reconcile those idempotently and fail closed on conflicting definitions. Never weaken or replace unrelated rulesets.

A consumer may explicitly set `delete_branch_on_merge = false` while retaining the Bootstrap default of `true`. This opts the destination out of GitHub's automatic merged-branch deletion; terminal task branches must then be removed only through the configured Gateway GH-005 guarded lifecycle, after complete dependency inventory, exact ref/SHA revalidation, and post-delete read-back. The manifest setting does not itself authorize or perform any branch deletion.

Both `bootstrap.sh --apply` and the evidence recorder use the manifest's explicit boolean. The default remains `true` only for legacy manifests without a desired administration contract; an explicit `false` is applied and verified as `false`, never normalized back to `true`.

The policy does not infer a desired merge-method set from the source template. A destination may legitimately have a different allowed method set.

Legacy schema-v2 manifests without this optional object remain valid and are reported as `NOT_CONFIGURED` until an explicit Template Update migration is merged. That migration copies only the desired contract from the exact pinned Bootstrap source. It initializes destination observations to `NOT_OBSERVED` (all setting values null and rulesets `UNVERIFIED`) and reconciliation to `NOT_REQUESTED` (`request_id=null`, `readback=NOT_ATTEMPTED`). It never copies source-repository observations, request IDs, terminal results, or read-back evidence. Existing destination administration blocks are preserved rather than replaced.

## Lifecycle

1. **Preview:** read-only. Read repository metadata and every required ruleset/branch-protection resource. Record `OBSERVED`, `PARTIAL`, `FORBIDDEN`, or `UNKNOWN`. An inaccessible endpoint is never interpreted as an absent rule or as success.
2. **File Apply:** create only the issue-linked content PR. Do not mutate repository settings during adoption or template-file synchronization.
3. **Post-merge audit:** re-read settings from the destination. Compare with `desired`; if Auto-merge is disabled, record `NEEDS_UPDATE`. Do not enable Auto-merge on a PR before repository-level Auto-merge is enabled.
4. **Authorized reconciliation:** a separate administrator-authorized operation may enable Auto-merge. Use the configured and positively qualified Gateway instance. Before submitting, verify the exact deployed operation catalog, strict request schema, handler, target installation permission, and pinned Skill compatibility. GH-024 (`rest.repository.auto_merge.update`) is eligible only when all of those checks confirm support. A documentation string or a stale consumer lock alone is not proof of deployed support.
   The Actions pull-request-creation setting is a separate reconciliation: `bootstrap.sh --apply` reads it through Gateway GH-003 (`rest.request`, `GET /actions/permissions/workflow`) and, only when disabled, submits the one-field `PUT` to the same registered endpoint. The GET requires target App repository `Administration:read`; the PUT requires `Administration:write`. The caller's GitHub CLI identity creates only the Gateway Inbox request Issue; the target setting is changed by the configured Gateway App. The operation reads the setting back and verifies that `default_workflow_permissions` did not change. It runs before other administration writes so a permission failure leaves the remaining settings untouched.
5. **Read-back:** require the Gateway terminal result for the exact request and independently re-read `allow_auto_merge`. Also verify `delete_branch_on_merge` against the manifest desired boolean; record `APPLIED_VERIFIED` only when Auto-merge is `true` and branch deletion matches that explicit policy. A queued request, successful dispatch, missing read permission, or unreadable response is not success.
6. **PR-level Auto-merge:** only after repository-level capability is verified, confirm the selected merge method is enabled and all exact-head checks, reviews, branch protections, and merge-queue requirements remain satisfied. Then enable Auto-merge on the exact PR. Never merge directly to work around an Auto-merge setting failure.

## Status semantics

| Status | Meaning |
|---|---|
| `NOT_OBSERVED` | No current destination observation exists. |
| `OBSERVED` | All fields in the contract were read successfully. |
| `PARTIAL` | Some administrative resources could not be read. |
| `FORBIDDEN` | GitHub explicitly denied a required read or write. |
| `UNKNOWN` | The result is missing, ambiguous, stale, or cannot be correlated. |
| `NEEDS_UPDATE` | A verified observation differs from desired state. |
| `AWAITING_ADMIN_AUTHORIZATION` | The change is eligible but no explicit administrator authorization exists. |
| `APPLIED_VERIFIED` | The Gateway operation succeeded and independent read-back matches desired state. |
| `BLOCKED` | The operation is unsupported, ineligible, unauthorized, or violates a safety invariant. |

## Actions workflow pull-request permission

Fresh installation and every supported Bootstrap administration reconciliation must leave GitHub Actions able to create pull requests with the repository's `GITHUB_TOKEN`. The corresponding GitHub UI control is **Settings → Actions → General → Workflow permissions → Allow GitHub Actions to create and approve pull requests**; the REST field is `can_approve_pull_request_reviews`.

- The desired value is `true`. Already-enabled is a verified no-op.
- Inspect and change the value only through the configured Gateway GH-003 `rest.request` operation on the exact `/actions/permissions/workflow` endpoint.
- Inspection requires the target GitHub App installation's repository `Administration:read`; enabling requires repository `Administration:write`. Do not request organization administration or use a user PAT as a workaround.
- The PUT body contains only `can_approve_pull_request_reviews: true`. Read the current `default_workflow_permissions` value and verify it is unchanged after the write; never set it to `write` as a side effect.
- `bootstrap.sh --apply` performs this check after exact PR-head/check preflight and before any other administration writes. It waits for the correlated Gateway terminal result and independently reads the value back. A missing permission, rejected request, timeout, malformed result, or read-back mismatch fails closed and must not be reported as `APPLIED_VERIFIED`.
- A private target must never be named in a public Gateway Inbox request. Use a configured private Gateway for private destinations.
- Manual fallback when the target App cannot be granted the required repository permission: open **Settings → Actions → General → Workflow permissions** and enable **Allow GitHub Actions to create and approve pull requests**. Then rerun the supported reconciliation so it can verify the effective value. The script must not silently continue as fully configured.

This setting is independent of branch protection and rulesets. It does not add bypass actors, alter required checks, change merge methods, or broaden the default token permission.

## Safety invariants

- Never disable a merge method as a side effect of enabling Auto-merge.
- Never alter rulesets, branch protection, required checks, review requirements, bypass actors, or merge-queue policy through this reconciliation.
- Never treat a 403 as an empty ruleset collection.
- Never infer target admin rights from the connected agent's access to Issues or PRs.
- Never use direct Connector REST/GraphQL or a local CLI fallback implicitly when Gateway is the required privileged path.
- Keep secrets, App private keys, installation tokens, and PATs out of target files and manifests.
- Reconcile settings only after an explicit administrator authorization; file adoption remains read-only with respect to repository administration.

## Durable evidence and fleet reporting

A post-merge Gateway audit is not complete evidence until its result is recorded in the destination manifest through a reviewed follow-up PR. Use `scripts/github-repository-bootstrap/repository_admin_evidence.py` to normalize the exact Gateway result into `repository_administration.observed.evidence` and `repository_administration.reconciliation.terminal_evidence`. The evidence binds the target repository ID, merged PR number and merge SHA, manifest blob SHA, Gateway audit request ID/idempotency key, observation timestamp, ruleset digest, branch-protection state, GH-024 request ID, terminal result URL/run, and independent read-back.

`APPLIED_VERIFIED` is permitted only when all of the following are true: the exact-target audit is fully `OBSERVED`; the audit binds the merged PR and exact merge SHA; the GH-024 request has a terminal `ok` result; its payload reports `verified=true` and `allow_auto_merge=true`; the independently read-back value is `true`; and the explicit authorization issue is recorded. A failed GH-024 request remains `UNKNOWN` even if a later read observes `true`; do not rewrite a failed operation as success. If the setting is already true and no GH-024 mutation was required, record `NOT_REQUESTED` with `readback=MATCH`.

Retries must reuse the same audit idempotency key for the same target and merge SHA. A different request for an already-recorded merge SHA is rejected to avoid duplicate evidence or duplicate mutation. Never update the target manifest directly on its default branch; the Gateway record path must open a normal reviewable PR.

The configured adopter inventory is `config/repository-administration-adopters.json`. Build the fleet report from the current target manifests with:

```sh
python3 scripts/github-repository-bootstrap/repository_admin_evidence.py \
  --config config/repository-administration-adopters.json \
  --manifests /path/to/target-manifests.json \
  --source-commit <immutable-bootstrap-source-sha> \
  --output reports/repository-administration/fleet-audit.json
```

The report enumerates every configured adopter, including `NOT_RECORDED` entries, and includes desired/observed settings, observation time, exact source PR/merge SHA, audit request/idempotency keys, GH-024 terminal status, and independent read-back. Missing or conflicting evidence must remain visible; it must never be silently omitted.
