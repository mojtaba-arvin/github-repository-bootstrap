# Gateway operation routing for agents

## Two separate Gateway capabilities

Bootstrap distributes two different capabilities. Do not treat them as one installation:

1. **Target-local task-v1** is the read-only workflow and fixed scripts installed in the target repository. Its task allowlist is exactly `inspect`, `test`, and `build`; it runs on that repository's own Actions Runner with `contents: read` and no Gateway App credentials. It is not a repository-administration API.
2. **Central Gateway control plane** (the central Gateway) is the operator's GitHub Agent Gateway repository, Issue Inbox workflows, GitHub App, and operation registry. Privileged GitHub API operations execute here using a short-lived installation token scoped to the exact target. The target receives no Gateway private key, JWT, installation token, PAT, or privileged workflow.

The template's initialization workflow is also Gateway-orchestrated: the Gateway verifies the human administrator and dispatches the target-owned initialization workflow. This requires the operator's Gateway App to be installed on the destination repository. GitHub template creation does not copy App installations or Gateway credentials.

**A dedicated Gateway tool is not required.** The central Gateway is an Issue-Inbox execution path: an agent uses the ordinary authenticated GitHub integration's Issue-create and Issue-read operations in the exact configured Gateway repository. GitHub Actions authenticates and dispatches the request; the Gateway GitHub App performs the registered privileged operation. No Gateway-specific ChatGPT action, MCP server, standalone runtime, or direct privileged connector mutation is needed. Therefore, a missing direct connector action for the requested mutation is not a tooling blocker—it is the signal to route through the configured Gateway Issue Inbox after the required preflight.

## ChatGPT / GitHub Connector procedure

Follow these steps for each privileged operation. Do not invent a direct connector capability or assume that a Gateway repository is configured merely because this document exists.

1. **Classify the operation by meaning and side effects before inspecting connector coverage. A missing direct connector action is not evidence that the action is unavailable.** Determine whether the requested action is routine collaboration, repository-local task-v1, or privileged administration from its meaning and side effects—not from the active connector's tool list. For a privileged action, a missing direct connector action is an explicit reason to inspect the configured Gateway catalog and exact operation registry. It is not evidence that the action is unavailable. Do not stop with a connector-capability explanation, invent a direct tool, or improvise raw API/CLI access before the Gateway check. If ordinary GitHub Issue create/read actions are available, use them for the Gateway Inbox; no Gateway-specific tool is needed. If the user explicitly requires Gateway, use it even if a similar direct mutation exists. Use the connected GitHub integration for ordinary Issue/PR collaboration and other supported routine operations. Never route privileged operations through task-v1.
2. **Resolve the configured Gateway locator.** Obtain the exact `GATEWAY_REPOSITORY=OWNER/REPOSITORY` from explicit operator/session configuration. Never guess, silently use the upstream author's repository, or substitute a remembered example. If no exact locator is available, stop before any Inbox write and ask for that one missing locator.
3. **Verify privacy and qualify the exact instance before submission.** For Bootstrap adoption, use GH-022 `gateway.instance.qualify` with the exact operator config and target repository before invoking the child Skill. Require the returned Gateway ID/SHA/Skill version, App ID, target ID, installation ID, and explicit minimum permission map to match. A public Gateway may qualify only a target positively verified as `public`. If either visibility is unknown, the target is private/internal/inaccessible, or the Gateway is not the configured instance, stop. Use an explicitly configured private Gateway for private targets; never send private target metadata to a public Inbox.
4. **Resolve the immutable consumer pin and live Gateway runtime separately.**
   - Read the target's `.github/agent-gateway.json` and `.github/agent-gateway-skill.json`. Load the canonical Skill and VERSION only from the exact full `gateway_ref`; verify repository, ref, path, and version. This is the consumer's reviewed procedure/compatibility baseline, not a live runtime query.
   - Resolve the configured Gateway repository's current default-branch SHA. Then identify the exact Gateway SHA that will process the request from the queue/dispatch workflow and run evidence. Current `main` is not proof of what is deployed.
   - At the exact deployed SHA, inspect the capability catalog, `gateway/api_contract.py`, request schema, strict operation validator, dispatcher/handler, relevant workflow, and tests. Record the full SHA and blob identities. A docs entry, workflow file, route string, or prior successful run alone does not prove current support.
   - The deployed implementation determines which routes execute; the pinned Skill governs the consumer's procedure and security boundaries. A bounded read-only route added after the pin may be used only when the exact deployed handler and schema are verified, protocol compatibility is proven, and the target is freshly qualified for the required read permissions. A mutation absent from the pinned Skill/compatibility contract requires a reviewed Skill/lock upgrade or explicit versioned compatibility contract before execution.
   - If the runtime SHA, route, schema, handler, permissions, or compatibility cannot be established, fail closed before mutation. For read-only diagnostics, report the exact missing evidence instead of guessing.
5. **Verify target eligibility and capability.** Confirm that the exact target is included in this Gateway App installation and that the operation-specific App permissions are granted. The catalog describes implementation intent; it does not prove that this fork's App permissions or installation are configured.
6. **Submit exactly one request Issue.** The authenticated GitHub actor must be in the Gateway fork's `.github/control-plane-policy.json` `trusted_actor_ids`. Create one Issue in the configured Gateway repository:
   - Title: `[Gateway Request] <operation> — <OWNER/REPOSITORY>`
   - Body: the literal marker `gateway-request:v1` on the first line, followed by raw JSON (not a fenced code block).
   - Required JSON keys only: `schema_version`, `request_id`, `operation`, `target`, `params`.
   - Use a new unique 8–128 character `request_id`; never add `requested_by`, actor identity, URL, host, token, private key, or credentials. A numeric App ID is allowed only as non-secret identity metadata inside GH-022 `params.instance_config`.
7. **Read the asynchronous result.** Read the Issue and its comments from the configured Gateway repository. Match both `gateway-preview:v1` and `gateway-result:v1` to the exact `request_id`. Issue creation, preview, and Apply dispatch are not operation success. If no terminal result is available yet, leave the request pending and continue checking the same Issue; do not create a duplicate request.
8. **Verify target state.** Require a terminal `status: ok` and inspect the returned operation, target, request ID, and verification data. Independently read the target resource after a mutation when the connector exposes the read. For workflow dispatch, correlate the exact target run and verify its terminal conclusion. If Apply fails after a write may have reached GitHub, inspect target state before retrying.
9. **Close the audit loop.** Keep the Gateway Issue as the audit record. After reviewing and verifying the result, the original requester may comment exactly `/gateway ack`; this is optional and is not a deletion command.

If the active GitHub integration genuinely cannot create or read Issues in the configured Gateway repository, the Issue Inbox transport is unavailable in this session; report that precise missing transport. Do not confuse this with the absence of a dedicated Gateway tool or a direct privileged mutation—neither is required. Do not claim Gateway was invoked, and do not silently substitute an unapproved direct API/CLI mutation.

## GH-022 — Gateway instance qualification

Use `gateway.instance.qualify` before Bootstrap consumes Gateway-owned files or performs a later operation. It is a read-only identity/installation check, not an adoption operation.

The request target must be the exact destination repository. Its params must contain the complete, non-secret operator instance config and an explicit minimum permission map:

```json
{
  "instance_config": {
    "schema_version": 1,
    "gateway_repository": "OWNER/GATEWAY",
    "gateway_repository_id": 123456,
    "gateway_app_id": 123456,
    "gateway_ref": "FULL_40_CHARACTER_COMMIT_SHA",
    "gateway_visibility": "public",
    "gateway_skill_version": "0.8.3"
  },
  "required_permissions": {
    "actions": "write",
    "contents": "read"
  }
}
```

Validate this object against the Gateway's `schemas/gateway-instance-config-v1.schema.json`; `gateway_skill_version` must equal the root `VERSION` at the exact pinned `gateway_ref`. Choose the minimum permission map for the next operation; for GH-001 `workflow.dispatch`, request `Actions:write` and `Contents:read`. Do not include an installation ID, token, private key, JWT, or any other credential. The protected Gateway workflow supplies the App ID and installation ID from its token-mint step; the exact-target installation token verifies the repository scope. Require top-level `status: ok` and `data.qualification.status: GATEWAY_INSTANCE_QUALIFIED`, then compare the returned identities and permission map. Every failure, mismatch, or non-terminal result blocks the Bootstrap Preview. GH-022 performs GET requests only and does not create target refs, commits, PRs, or settings.

## GH-021 — Bootstrap adoption, existing-adopter Template Update, self-adoption, and administration evidence

GH-021 is a bounded family of Bootstrap operations. The exact deployed Gateway capability catalog and request schema are authoritative; do not infer support from a Skill heading alone.

### Current immutable source identities

As observed on 2026-12-28:

- The target's configured Gateway repository is mojtaba-arvin/github-agent-gateway (repository ID 1485549376), App ID 6081322, public visibility, child Skill version 0.8.3, and pinned child ref e2735e19014b2be88633d346fc465056b153a3f2.
- The current central Gateway runtime was resolved from its default branch at 9abc10ef0754e033d202df6083cbe7b044449db7. Re-resolve the exact runtime SHA for every new request; this runtime SHA is not the target's child lock.
- The Gateway v1.2.2 Template Update source is the immutable Bootstrap release commit 2a4f666e054a3973f2c461c8621ea45b2e12068e. Its release manifest binds functional source 0087d4d27000462a629447723c21c00166fb8b38 and Gateway child 0.8.3 at e2735e19014b2be88633d346fc465056b153a3f2.
- The current Gateway main's GH-021 self-adoption engine is pinned separately at Bootstrap commit 222f4cfe13f1a578d95fa112c4ba5ab5efca501a. The engine commit is not the self-adoption source_commit.
- The current Gateway main's repository-administration evidence recorder source is 087fc8e3bea86e2cd3605fe4f1205b13b335b54d.

The Gateway runtime SHA, Bootstrap release source commit, Bootstrap functional source commit, self-adoption engine commit, repository-administration recorder commit, and Gateway child ref are distinct identities. Never substitute one for another. The target's child lock e2735e is the v0.8.3 child explicitly bound by the v1.2.2 Bootstrap release manifest; do not silently replace it with the live Gateway main SHA.

### Existing-adopter Template Update

Use operation bootstrap.adoption with operation=template_update_preview and source_commit=2a4f666e054a3973f2c461c8621ea45b2e12068e for a new v1.2.2 Preview. The strict Preview params are exactly:

```json
{
  "contract_version": 1,
  "operation": "template_update_preview",
  "source_commit": "2a4f666e054a3973f2c461c8621ea45b2e12068e"
}
```

Apply only the exact READY Preview using operation=template_update_apply and the same source_commit plus its exact destination_base_sha, plan_digest, and a unique idempotency_key. Do not recalculate or copy a digest from another target/base. Apply permissions are Contents:write, Workflows:write, Issues:write, and Pull requests:write. The Gateway creates/reuses the target tracking Issue, branch, and normal PR; it is not a direct write to target files.

### Self-adoption

Use the separate top-level operation bootstrap.self_adoption. Preview requires contract_version=1, operation=preview, source_commit=2a4f666e054a3973f2c461c8621ea45b2e12068e, and candidate_commit. The candidate must be a distinct full lowercase SHA descended from the source commit and created after the immutable v1.2.2 Release publication timestamp. Preview is read-only and requires Contents:read.

Apply binds the exact same source_commit and candidate_commit to the READY Preview destination_base_sha and plan_digest plus a unique idempotency_key. Apply requires Contents:write, Issues:write, and Pull requests:write. It updates the manifest self-adoption provenance; it does not imply consumer rollout or destination repository updates. Never use an older source as a new self-adoption source when the current capability catalog designates v1.2.2 as primary.

### Post-merge repository-administration audit and record

After the exact content PR merges, run bootstrap.adoption with operation=repository_admin_audit, exact merged_pr_number, and exact merge_sha. The audit independently reads repository settings, active rulesets, default-branch protection, and the manifest blob SHA. Although the audit is read-only, GitHub's repository endpoint exposes merge-related settings only with Contents:write; the minimum audit permissions are Contents:write, Pull requests:read, and Administration:read.

Only after a terminal audit result, run bootstrap.adoption with operation=repository_admin_record. Bind the exact approved recorder source commit, merged PR/merge SHA, current destination base SHA, audit Issue number, audit request ID, audit idempotency key, and a deterministic record idempotency key. The recorder creates a manifest-only PR; it does not mutate repository settings. Its minimum target permissions are Contents:write, Pull requests:write, and Administration:read; the separate Gateway control-plane token needs Issues:read when reading the audit Issue.

### Current capability status

| Capability | Current catalog status | Safe boundary |
|---|---|---|
| GH-005 branch/ref deletion | live_e2e_verified_with_non_atomic_delete_limit | Expected-SHA preflight and immediate revalidation; GitHub delete-ref is not atomic. |
| GH-020 existing-PR automation commit | live_e2e_verified | Exact PR head and maintainer authorization gates remain mandatory. |
| GH-021 Bootstrap adoption / Template Update / self-adoption / admin audit and record | live_e2e_verified_bounded_catalog | Only the exact source commits and request modes in the live catalog are allowed. |
| GH-022 Gateway instance qualification | live_e2e_verified | Read-only; explicitly request the minimum target App permission map for the next operation. |
| GH-024 repository auto-merge setting | live_e2e_verified for allow_auto_merge | The optional delete_branch_on_merge field is code-registered but pending target App-backed acceptance. |
| GH-026 repository default-branch update | code_implemented_pending_live_app_acceptance | Do not invoke until live App-backed acceptance is recorded. |
| GH-027 repository merge-method settings | code_implemented_pending_live_app_acceptance | Do not invoke until live App-backed acceptance is recorded. |


## GH-005 — guarded branch/ref deletion

Gateway 0.8.3 adds a first-class batch path for bulk cleanup. For an eligible public target owned by the same account as the configured Gateway, prefer one closed owner authorization Issue plus one `workflow.dispatch` request to `.github/workflows/gateway-branch-cleanup-batch.yml` for up to 100 refs. This replaces N per-ref Issue/Preview/queue/Apply lifecycles. The batch shares repository inventories, independently validates each ref, uses bounded GraphQL mutation chunks, and returns a per-ref terminal outcome. It is non-atomic and may partially complete.

### Preferred bulk path (Gateway 0.8.3+)

The authorization Issue body starts with `gateway-authorization:v1` and contains one JSON object binding:
- exact public `target_repository`, live `default_branch`, and full `expected_default_branch_sha`;
- `non_atomic_sha_preflight_acknowledged: true`;
- 1–100 unique `refs` entries, each with `ref` (`heads/...`), exact `expected_sha`, `disposition`, substantive `lifecycle_evidence` naming the exact ref/SHA, and `confirm_no_linked_issue_work: true`;
- `confirm_unique_content_discard: true` only for an explicitly reviewed `DISCARD` entry.

The Issue must be owner-authored and closed before dispatch. Compute SHA-256 over its exact UTF-8 body bytes including marker and newline; do not normalize whitespace or reserialize JSON. Then submit one owner-authored Gateway `workflow.dispatch` request targeting `.github/workflows/gateway-branch-cleanup-batch.yml` on `main`, with `authorization_issue_number` and `authorization_sha256`. Bind the protected dispatcher inputs `request_id_input`, `source_issue_number_input`, `actor_id_input`, and `actor_login_input` so the workflow verifies exact request/run/actor correlation.

Require one terminal outcome for every authorized ref: `deleted_verified`, `still_present`, or `rejected_preflight`. Independently read back the exact refs and observed SHAs. Never blindly replay a partial batch; re-review remaining refs and create a new authorization against current SHAs.

The public batch workflow is restricted to public same-owner targets with the Gateway App installed. Private/internal/unknown/cross-owner targets must never be disclosed to a public Inbox; use an authorized private Gateway or another explicitly authorized route. Shared-inventory failure or default-branch drift aborts the batch before mutation; per-ref stale SHA, protection/ruleset, dependency, or unique-content failures reject that ref without authorizing unsafe siblings.

### Owner-standing authorization for this repository

The configured Gateway's `owner-branch-lifecycle-authorization:v1` policy covers `rest.refs.delete` for repositories owned by `mojtaba-arvin`; it does not grant standing authorization for the separate GH-005 batch `workflow.dispatch` operation. For this owner-scoped repository, use the single-ref Inbox path for each reviewed branch. Do not create a user-authored batch authorization Issue or ask for repeated no-linked-work/race acknowledgements; the Gateway creates its internal authorization records and child requests under the standing policy. The Gateway still requires the exact ref/default SHAs, complete lifecycle evidence, and live dependency checks; its `confirm_*` booleans are agent attestations after those checks, not user prompts.

### Single-ref compatibility path

The registered `rest.refs.delete` operation remains supported for one branch or targets not eligible for the public batch workflow. It requires these App permissions on the exact target installation:

- `Contents: write`
- `Administration: read`
- `Pull requests: read`
- `Issues: read`
- `Actions: read`

Before requesting deletion, independently establish that the branch is obsolete and not needed by an open PR, release, deployment, or active work. Record its full current 40-character commit SHA. Never request deletion of the default branch, a protected branch, a branch matched by an active repository ruleset, or a branch referenced as the head or base of an open PR.

Request shape:

```text
gateway-request:v1
{
  "schema_version": 1,
  "request_id": "agent-YYYYMMDD-ref-delete-0001",
  "operation": "rest.refs.delete",
  "target": {
    "repository": "OWNER/REPOSITORY"
  },
  "params": {
    "ref": "heads/branch-name",
    "expected_sha": "FULL_40_CHARACTER_BRANCH_HEAD_SHA",
    "expected_default_branch_sha": "FULL_40_CHARACTER_DEFAULT_BRANCH_SHA",
    "lifecycle_disposition": "DELETE",
    "lifecycle_evidence": "Exact target ref heads/branch-name at expected SHA FULL_40_CHARACTER_BRANCH_HEAD_SHA; default branch main at expected SHA FULL_40_CHARACTER_DEFAULT_BRANCH_SHA; disposition DELETE; complete branch/open-PR/linked-Issue/active-workflow inventories and exact ref read-back are complete; no active dependency remains. PR #1234 is merged to main and preserves every branch-specific changed path.",
    "confirm_no_linked_issue_work": true,
    "replacement_pr_number": 1234
  }
}
```

`confirm_no_linked_issue_work: true` is required as an agent attestation after complete live scans. For `lifecycle_disposition=DISCARD`, also provide `confirm_unique_content_discard: true` only after reviewing and enumerating every unique path that will be discarded; age, closure, or supersession alone is not evidence. For a merged replacement PR, name the exact PR in `lifecycle_evidence` and provide `replacement_pr_number`; for an open replacement PR transfer, also provide its exact `replacement_pr_branch` and `replacement_pr_head_sha`.

Replace every placeholder with live, verified values. The `ref` value is `heads/<branch-name>`, not `refs/heads/<branch-name>`. Gateway re-reads the branch SHA and rejects a mismatch; checks the default branch, branch protection, active repository rulesets, open PR head/base references, linked Issues, and active workflows; revalidates the SHA immediately before deletion; deletes the ref; and verifies that the ref is absent.

**Important API limitation:** GitHub's delete-ref endpoint does not support atomic compare-and-delete. Gateway expected-SHA preflight and immediate revalidation are mandatory preconditions, not a server-side atomic guard. Never describe deletion as atomic or weaken protection to make it pass.

If Gateway reports stale SHA, protected/default branch, active ruleset, open-PR/Issue/workflow dependency, missing permission, uninstalled App, untrusted actor, or visibility rejection, stop and report that exact reason. Do not retry with broader permissions or bypass controls.

## Ownership and credential boundaries

- The operator owns the Gateway fork, GitHub App, App ID, private key, and trusted actor list.
- `GATEWAY_APP_ID` and `GATEWAY_APP_PRIVATE_KEY` exist only in the Gateway repository's Actions variable/secret configuration.
- The App must be installed on every exact target repository that needs central operations, with only the required permissions approved.
- A target repository needs no Gateway token, secret, PAT, privileged workflow, or extra package.
- GitHub Actions remains the default runner. No standalone runtime, paid provider, local clone, or workstation package installation is required for the Issue Inbox flow.
- Target branch protection, rulesets, required checks, and repository policy remain authoritative.

## Canonical references

Use the operator's configured Gateway instance and read its current files before claiming live support:

- [Gateway agent guide](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/docs/agent/agent-guide.md)
- [ChatGPT integration notes](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/docs/integrations/chatgpt/README.md)
- [Capability catalog](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/docs/product/capabilities.md)
- [Operation registry](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/gateway/api_contract.py)
- [Fork and operator setup](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/docs/operator/fork-setup.md)

These links identify canonical upstream documentation, not a substitute for checking the configured fork's live state, visibility, permissions, and App installation.


## Repository administrative settings reconciliation

Repository settings are not files and are not installed by template creation or Adoption. Bootstrap tracks them in the versioned repository_administration manifest block. The default policy requires allow_auto_merge=true and delete_branch_on_merge=true, while preserving existing merge methods and rulesets. Adoption Preview is read-only. After the exact content PR is merged, run the GH-021 repository_admin_audit and repository_admin_record modes described above to capture the exact observation and a manifest-only evidence PR.

GH-024 rest.repository.auto_merge.update is live App-backed for the allow_auto_merge boolean only. Its optional delete_branch_on_merge field is registered but pending target App-backed acceptance. GH-027 rest.repository.merge_settings.update (merge methods and delete_branch_on_merge) and GH-026 rest.repository.default_branch.update remain code-implemented but pending live App-backed acceptance. Do not use these pending operations or substitute a direct REST/CLI write.

If allow_auto_merge is disabled, use GH-024 only after verifying the configured Gateway instance, exact deployed registry/handler/schema, target installation permission, pinned Skill compatibility, and explicit administrator authorization. Read back the target repository settings independently and record APPLIED_VERIFIED only when allow_auto_merge=true is confirmed. If allow_auto_merge already matches the desired value, do not issue a mutation; record NOT_REQUESTED with readback=MATCH through the GH-021 evidence recorder. A currently true delete_branch_on_merge value may be observed and recorded, but do not attempt to mutate it through GH-024 until its optional field has target App-backed acceptance.

At the 2026-12-28 read-back for this repository, GitHub reported allow_auto_merge=true, delete_branch_on_merge=true, allow_squash_merge=true, allow_merge_commit=false, and allow_rebase_merge=false. The main branch has an active repository ruleset. The manifest's repository_administration.observed state is still NOT_OBSERVED until the exact GH-021 audit and record cycle is completed. Do not infer the manifest evidence from a raw settings read.

Missing permissions or unavailable reads are FORBIDDEN/UNKNOWN; do not infer success from a queued request. Do not change merge methods, rulesets, branch protections, required checks, review requirements, or merge-queue policy as part of this operation. The local configure_auto_merge.py command is a separate explicit administrator fallback and must never be invoked automatically by Adoption or Template Update.
## GH-026 — guarded repository default-branch update

The canonical Gateway child Skill at the pinned Gateway 0.8.3 source documents the typed `rest.repository.default_branch.update` operation. It is a high-risk, allowlisted repository-administration operation requiring `administration:write`.

A request must bind the exact current default branch, the requested existing branch, and that target branch's full expected commit SHA. Gateway rechecks both branch preconditions immediately before changing only the repository `default_branch` field, then reads back repository metadata and the target ref. Stale or mismatched preconditions fail without mutation.

This operation does not create, move, or delete refs and does not change protections, rulesets, visibility, or other repository settings. Do not use a direct API/CLI fallback. The current capability catalog records GH-026 as code_implemented_pending_live_app_acceptance; a source pin or contract test alone is not operational acceptance.


## GH-020 — explicit automation commit authorization

When Gateway updates an existing PR branch through GH-020, the target's live base branch must expose the owner-controlled `COMMIT_IDENTITY.md` and static `scripts/check_commit_identity.py` contract. The exact Gateway bot login must be in the validator's literal `AUTO_LOGINS` set, and the exact PR must carry the maintainer-applied `allow-automation-commits` label. Both gates are required. Bootstrap does not auto-add either authorization. See the [Gateway automation commit-identity contract](reference/commit-identity-automation-contract-v1.md) for the v1 policy, failure taxonomy, and ownership boundaries. This GH-020 policy is separate from Template Update Preview/Apply and Task-v1 trusted actors.


## Gateway permission and lifecycle preflight

Before a privileged operation, distinguish Gateway control-plane permissions, Gateway atomic-claim storage, the exact target App installation token, and any target workflow `GITHUB_TOKEN`. Do not report a Gateway claim-write failure as a target `workflows:write` failure, and do not widen target permissions as a generic workaround. Require exact deployed-SHA evidence, operation-specific minimum permissions, enabled workflow/input compatibility where applicable, and terminal lifecycle metadata before Apply. See the [Gateway compatibility preflight contract](reference/gateway-compatibility-preflight-v1.md) for the failure taxonomy and ownership boundaries.
