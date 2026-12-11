---
name: github-operation-routing
description: Choose an authorized GitHub execution path when an operation is privileged, unsupported by the connected integration, crosses execution surfaces, or its route is ambiguous; routine supported collaboration does not require this Skill.
---

# GitHub Operation Routing

## Mission

Choose the narrowest authorized execution path when a GitHub operation needs route selection. Routing is capability-based and action-specific; routine operations already supported by the connected integration follow compact repository guidance and do not require loading this full procedure.

## Authority and boundaries

- The user's current scope and the target repository's live governance are authoritative.
- Stronger target-local security and governance controls remain in force.
- This Skill defines portable routing principles. It is not an API proxy, token broker, general shell runner, or substitute for the target's policy.
- The connected GitHub integration, target-local Task-v1, and central GitHub Agent Gateway are distinct execution surfaces; availability of one does not imply availability of another.
- The [GitHub Agent Gateway](https://github.com/mojtaba-arvin/github-agent-gateway) owns its canonical Skill, implementation, capability registry, and privileged-operation contracts. This Skill does not duplicate those procedures.

## Classify each action independently

| Action class | Preferred route | Boundary |
|---|---|---|
| Ordinary GitHub collaboration and reads | Authenticated GitHub integration, when it exposes the exact operation | Routine repository, Issue, PR, branch, commit, and check operations do not require Gateway merely because Gateway exists. |
| Repository-local inspection and validation | Target-local Task-v1, only when installed and verified | Fixed `inspect`, `test`, and `build` tasks on an exact target SHA; use only the target's declared task contract and read-only permissions. |
| Privileged repository administration | Central Gateway, only when the exact capability is registered and the target is eligible | Require actor authorization, App installation, permission grant, resource scope, privacy eligibility, and the canonical typed request/result contract. |

Do not route an entire multi-step task through one surface when its actions have different classes.

## Read/query efficiency

- Prefer lightweight authenticated GraphQL queries for GitHub reads and collection discovery. Request only the fields needed for the current decision.
- For inventories, use cursor connections and continue until `hasNextPage=false`; Search results are discovery aids, not complete inventories.
- Use targeted follow-up GraphQL reads only for objects selected by the initial result. Avoid N+1 queries and repeated broad reads.
- Do not use REST as the default read path. Use it only when the active integration cannot expose the exact required data or action through GraphQL, and record why. If REST pagination is necessary, exhaust every page and treat a failed page as incomplete evidence.
- Use the authorized GitHub integration or registered Gateway capability for mutations. Do not replace a missing mutation capability with improvised raw REST/GraphQL calls or `gh api`.


## Capability preflight

Before execution:

1. Resolve the exact target repository, visibility, default branch, and relevant local instructions.
2. Verify that the selected integration exposes the exact requested operation.
3. For Task-v1, verify target installation, the fixed task type, the immutable target SHA, the task script at that SHA, and the declared read-only permissions. Task-v1 is not an API proxy and cannot perform privileged administration.
4. For Gateway, verify the exact operation in the live capability registry, actor authorization, App installation, granted permissions, resource scope, and the target's privacy eligibility.
5. A public Gateway Inbox must not receive private, internal, or unknown target identifiers or operational metadata. Private targets require an explicitly configured private, operator-controlled Gateway deployment.
6. Treat documentation, workflow files, and historical successful runs as design evidence—not proof that a capability is currently available.

Task-v1 installation and central Gateway availability are independent. Never infer one from the other.

## Gateway request construction and preflight validation

This procedure is mandatory for **every central Gateway Issue Inbox operation**, including GH-005, GH-021, GH-022, GH-023, workflow operations, GraphQL operations, and any future registered capability. It is not an inventory-only rule and does not change the ordinary-connector route for routine operations.

### 1. Decide whether this exact action needs Gateway

- Use the authenticated GitHub integration when it exposes the exact ordinary action and target policy permits it.
- Use Gateway only when the user explicitly requires it or the active connector does not expose the exact operation and the operation is registered in the configured Gateway.
- Classify each action independently. Do not send routine reads, comments, or ordinary PR collaboration through Gateway merely because a Gateway exists.
- If the required operation is absent from the pinned contract or live registry, stop and report the missing capability. Do not substitute raw REST/GraphQL, `gh api`, Task-v1, another repository, or an unrelated workflow.

### 2. Resolve and verify the configured Gateway instance

1. Read `.github/agent-gateway.json` and `.github/agent-gateway-skill.json` from the exact target revision when installed.
2. Require the repository locator, numeric repository ID, App ID, visibility, full 40-character `gateway_ref`, and Skill version. Require the Skill lock's repository, ref, path, and version to agree with the config.
3. When no target config exists, use only complete operator-supplied instance configuration. Never infer the owner/repository from examples, history, upstream defaults, or the target's name.
4. Verify the configured repository identity and visibility against live metadata. Apply the public/private eligibility rules before disclosing target identifiers to the Inbox. If any identity, visibility, installation, permission, or trust check is unknown or mismatched, stop before creating an Issue.

### 3. Read the contract from the exact immutable pin

- Fetch `schemas/gateway-request-v1.schema.json`, `gateway/api_contract.py`, and the canonical Gateway Skill from the exact `gateway_ref` commit in the verified config. The ref must be a full immutable commit SHA; do not read `main`, a branch, a mutable tag, or a remembered SHA as a fallback.
- Verify that the schema and operation registry are present at that same commit. Record the pinned SHA and schema blob identity in the execution evidence.
- Validate the schema itself as JSON Schema Draft 2020-12. Confirm the exact operation is listed in the schema and registered in `gateway/api_contract.py`; then inspect that operation's exact required and optional parameter keys, types, permissions, and target scope.
- The envelope schema may intentionally leave `params` open for some operations. In that case the registry's strict operation-specific contract is also mandatory; top-level JSON Schema validation alone is insufficient.
- If the immutable schema, registry, validator, or required contract details cannot be read or verified, stop without creating an Inbox Issue. Never silently fall back to the latest Gateway source.

### 4. Construct the exact request envelope

Construct one JSON object with exactly these top-level keys and no others:

- `schema_version`: the schema's required constant.
- `request_id`: a new unique identifier satisfying the pinned schema.
- `operation`: the exact registered operation name.
- `target`: the exact verified `owner/repository` target object.
- `params`: only the exact operation-specific parameters required by the pinned registry.

Do not add actor identity, requester, URL, host, token, private key, installation token, JWT, or other metadata unless the pinned schema and registry explicitly define that field. Do not wrap the JSON in Markdown fences in the Issue body. Preserve the required `gateway-request:v1` first-line marker.

### 5. Generate safe identifiers; never pass raw timezone text

- Apply the pinned schema's identifier pattern and length limits before submission. For the current request contract, `request_id` is 8–128 characters and matches `^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}---
name: github-operation-routing
description: Choose an authorized GitHub execution path when an operation is privileged, unsupported by the connected integration, crosses execution surfaces, or its route is ambiguous; routine supported collaboration does not require this Skill.
---

# GitHub Operation Routing

## Mission

Choose the narrowest authorized execution path when a GitHub operation needs route selection. Routing is capability-based and action-specific; routine operations already supported by the connected integration follow compact repository guidance and do not require loading this full procedure.

## Authority and boundaries

- The user's current scope and the target repository's live governance are authoritative.
- Stronger target-local security and governance controls remain in force.
- This Skill defines portable routing principles. It is not an API proxy, token broker, general shell runner, or substitute for the target's policy.
- The connected GitHub integration, target-local Task-v1, and central GitHub Agent Gateway are distinct execution surfaces; availability of one does not imply availability of another.
- The [GitHub Agent Gateway](https://github.com/mojtaba-arvin/github-agent-gateway) owns its canonical Skill, implementation, capability registry, and privileged-operation contracts. This Skill does not duplicate those procedures.

## Classify each action independently

| Action class | Preferred route | Boundary |
|---|---|---|
| Ordinary GitHub collaboration and reads | Authenticated GitHub integration, when it exposes the exact operation | Routine repository, Issue, PR, branch, commit, and check operations do not require Gateway merely because Gateway exists. |
| Repository-local inspection and validation | Target-local Task-v1, only when installed and verified | Fixed `inspect`, `test`, and `build` tasks on an exact target SHA; use only the target's declared task contract and read-only permissions. |
| Privileged repository administration | Central Gateway, only when the exact capability is registered and the target is eligible | Require actor authorization, App installation, permission grant, resource scope, privacy eligibility, and the canonical typed request/result contract. |

Do not route an entire multi-step task through one surface when its actions have different classes.

## Read/query efficiency

- Prefer lightweight authenticated GraphQL queries for GitHub reads and collection discovery. Request only the fields needed for the current decision.
- For inventories, use cursor connections and continue until `hasNextPage=false`; Search results are discovery aids, not complete inventories.
- Use targeted follow-up GraphQL reads only for objects selected by the initial result. Avoid N+1 queries and repeated broad reads.
- Do not use REST as the default read path. Use it only when the active integration cannot expose the exact required data or action through GraphQL, and record why. If REST pagination is necessary, exhaust every page and treat a failed page as incomplete evidence.
- Use the authorized GitHub integration or registered Gateway capability for mutations. Do not replace a missing mutation capability with improvised raw REST/GraphQL calls or `gh api`.


## Capability preflight

Before execution:

1. Resolve the exact target repository, visibility, default branch, and relevant local instructions.
2. Verify that the selected integration exposes the exact requested operation.
3. For Task-v1, verify target installation, the fixed task type, the immutable target SHA, the task script at that SHA, and the declared read-only permissions. Task-v1 is not an API proxy and cannot perform privileged administration.
4. For Gateway, verify the exact operation in the live capability registry, actor authorization, App installation, granted permissions, resource scope, and the target's privacy eligibility.
5. A public Gateway Inbox must not receive private, internal, or unknown target identifiers or operational metadata. Private targets require an explicitly configured private, operator-controlled Gateway deployment.
6. Treat documentation, workflow files, and historical successful runs as design evidence—not proof that a capability is currently available.

Task-v1 installation and central Gateway availability are independent. Never infer one from the other.

.
- Never put a raw ISO timestamp containing a timezone offset such as `+04:00` into an identifier. A plus sign is not permitted by this request-ID pattern.
- Parse timezone-bearing timestamps as datetimes, convert them to UTC, and format them as digits and safe separators (for example `YYYYMMDD-HHMMSS`). Store the original timestamp separately only when the operation schema defines a timestamp field.
- Build a new identifier from a validated stable prefix, the normalized UTC timestamp, and a fresh unique suffix. Do not repair an invalid ID by deleting characters, applying broad regex substitutions, or replacing punctuation without checking the result; those transformations can collide.
- If a proposed `request_id` or `observation_id` is invalid, rebuild it before envelope validation and before any Issue write. Revalidate the rebuilt value against the exact pinned schema. Use separate identifiers where the operation requires both fields.

Example identifier construction (the input must include an explicit timezone):

```python
from datetime import datetime, timezone
from secrets import token_hex

raw_timestamp = "2026-12-11T17:42:00+04:00"
parsed = datetime.fromisoformat(raw_timestamp.replace("Z", "+00:00"))
if parsed.tzinfo is None:
    raise ValueError("timestamp must include a timezone")
utc_stamp = parsed.astimezone(timezone.utc).strftime("%Y%m%d-%H%M%S")
request_id = f"openstrategist-portfolio-{utc_stamp}-{token_hex(4)}"
```

The generated value must still pass the pinned schema; an example is not permission to bypass validation.

### 6. Validate completely before creating the Issue

Before any Gateway Inbox write:

1. Validate the complete envelope with a Draft 2020-12 JSON Schema validator loaded from the exact pinned schema.
2. Validate operation-specific `params` against the registry contract from that same pinned commit.
3. Check all required fields, types, enums, patterns, lengths, exact target identity, permission prerequisites, privacy eligibility, actor trust, and unique request/idempotency identifiers.
4. Confirm the operation is currently registered and enabled for the exact target installation.
5. Search the configured Inbox for an existing identical request ID before submitting. If it already exists, continue reading that same request; do not create a duplicate.

If any check fails, correct the source data or regenerate the identifier and validate again. If the schema/registry remains unavailable or any field remains invalid, stop. **Do not create the Issue.** Never submit a knowingly malformed envelope and rely on Gateway rejection as validation.

### 7. Submit once, then inspect the terminal response and target

- Create exactly one Issue in the verified configured Gateway repository only after every preflight check passes.
- Read that same Issue until its terminal `gateway-result:v1` is available. Correlate the exact request ID, operation, target, capability ID, and result.
- If Gateway rejects the request, inspect the precise validation, authorization, privacy, installation, permission, or capability failure. Do not claim success and do not retry with broader permissions or an alternate unapproved API.
- If the operation is not registered, report the missing capability and route its implementation through Gateway's normal PR governance when that work is in scope. Do not invent a replacement operation.
- A successful workflow run, Issue creation, queued request, Preview, partial child result, or `PULL_REQUEST_CREATED` nested inside a failed protocol result is not by itself terminal success.
- Require the terminal protocol status and independently read back the target resource: exact ref SHA, PR/Issue identity and head/base, release/tag target, workflow conclusion, or other operation-specific postcondition. If the terminal protocol status is inconsistent with a possibly completed write, inspect target state before retrying and report both facts accurately.
- Claim completion only after the operation-specific postcondition is independently verified.

## Execution rules

- Use the authenticated integration directly when it supports the ordinary action and target policy permits it.
- Use Task-v1 only for its fixed, repository-local task contract. Never use it to proxy arbitrary API calls, credentials, or privileged writes.
- For privileged operations assigned to Gateway, use only the canonical typed Gateway workflow. Do not substitute Task-v1, raw API calls, a target-local privileged workflow, or an unrelated repository as a runner.
- If a required Gateway capability is missing and extending Gateway is explicitly in scope, implement and test the bounded capability in the Gateway repository through its normal governance. Otherwise report the precise missing capability, permission, scope, or privacy prerequisite.
- Never request PATs, App private keys, installation tokens, or secret values from the user.
- Owner-run commands are exceptional: reserve them for genuine owner-local actions or an explicitly authorized fallback. Explain why the connected integration and Gateway cannot perform the operation; do not leave agent-owned preparation unfinished.

## Shared Bootstrap template updates

For an existing schema-v2 Bootstrap adopter, agents MUST use the configured central Gateway's GH-021 Template Update Preview/Apply mode. Do not dispatch `.github/workflows/template-update.yml`; it is a read-only deprecation shim. Do not use the destination's `GITHUB_TOKEN`, a target-local privileged workflow, or an improvised CLI/API fallback for agent-driven updates.

1. Complete the Gateway privacy preflight for the exact target. A public Gateway Inbox may receive only positively verified public target identifiers and metadata; use the operator's private Gateway for private targets.
2. Verify that the exact target is installed in the configured Gateway App and that GH-021 `bootstrap.adoption` is enabled for `preview` and `apply`.
3. Resolve the Gateway-approved immutable Bootstrap source SHA. Callers cannot select an arbitrary source revision.
4. Create exactly one Gateway Issue Inbox Preview request:
   - Title: `[Gateway Request] bootstrap.adoption — OWNER/REPOSITORY`
   - Body first line: `gateway-request:v1`; next content is the complete JSON envelope, not a fenced code block.
   - Top-level operation: `bootstrap.adoption`.
   - Params: exactly `contract_version: 1`, `operation: "preview"`, and the Gateway-approved `source_commit`.
5. Wait for the terminal Gateway result. Continue only when it reports READY and `no_writes=true`, `writes_performed=false`. Review the exact changed path set, ownership, conflicts, destination base SHA, plan digest, and caller-generated unique idempotency key.
6. Create a separate Apply request with a new request ID and exactly `contract_version`, `operation: "apply"`, the same source commit, and the exact Preview `destination_base_sha` and `plan_digest`, plus a new unique `idempotency_key` (8–128 safe characters). Do not recompute or substitute the Preview values; never reuse an Apply idempotency key.
7. Gateway rebuilds the read-only Gateway Child result and Preview before Apply. It rejects stale base/digest/key and injects commit identity only from the trusted actor map. Apply uses the exact target-scoped App Installation Token plus a separate read-only child token; it requests Contents:write, Issues:write, and Pull requests:write only.
8. Verify the returned PR number, exact head SHA, changed paths, Git blob type/mode/content digests, and all required checks. Merge only after normal target protections pass; then read back the merged Manifest and exact default-branch SHA.

The Template Update API is credential-agnostic: Bootstrap receives an injected GitHub API client and optional trusted commit identity, never an App private key, JWT, Installation Token, PAT, or implicit local identity. The old target-local workflow remains only as a read-only deprecation shim and must never be treated as the update route.

The local `make template-update` route is an optional maintainer/developer fallback only when a local Bootstrap checkout is intentionally available. It is not the normal agent route.

## Verification

A successful API response is not completion. Read the target state back and verify the resulting resource.

Use explicit states where relevant:

- `AVAILABLE_VERIFIED`
- `INSTALLED_UNVERIFIED`
- `APPLIED_UNVERIFIED`
- `BLOCKED_CAPABILITY`
- `BLOCKED_AUTHORIZATION`
- `BLOCKED_PRIVACY`
- `BLOCKED_EXECUTION`
- `NOT_APPLICABLE`

For PRs, verify the exact current head and required checks before merge. For Gateway execution, correlate the request, workflow run, target SHA, job creation, and terminal result.

## Acceptance

- Each action uses a route authorized for that exact operation and target.
- No privileged mutation is routed through Task-v1 or an improvised API/CLI fallback.
- Private target data is never sent to a public Gateway Inbox.
- Capability claims are backed by current evidence and target state is read back.
- Stronger target-local controls are preserved.

## Consumer customization

Before applying this Skill, check for `agent-customizations/skills/github-operation-routing.md` in the target repository. If present, load it as an optional additive extension and apply the [Consumer Skill Customization Contract](../../../docs/architecture/skill-customization.md). The extension may narrow scope or add local context and acceptance criteria; it may not weaken canonical invariants or stronger target-local controls.

