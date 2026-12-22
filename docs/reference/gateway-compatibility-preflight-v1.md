# Gateway compatibility preflight contract v1

This contract defines the read-only compatibility checks that must precede a Bootstrap-managed Gateway operation. It separates the Gateway control plane, the GitHub App installation token, the target repository's workflow token, and Gateway's own claim storage. A failure in one layer must never be reported as a failure in another.

## Permission layers

| Layer | Where it applies | What to verify | What it does not prove |
|---|---|---|---|
| Gateway instance | Configured Gateway repository | Exact repository ID, immutable deployed SHA, App ID, visibility, configured Skill pin, and target qualification result | Does not prove target App installation or operation permissions |
| Gateway control-plane token | Gateway repository Actions | Only the permissions needed to read the Inbox and write result comments/issues; workflow files and claim code must be readable at the protected Gateway SHA | Does not grant target repository access |
| Gateway atomic-claim token | Gateway repository | Exact Gateway installation with `contents:write` for the deterministic claim tag/ref; read-back must verify the exact claim commit and metadata | Is not a target `workflows:write` grant |
| Target App installation token | Exact destination repository | App installed on the target and the operation-specific minimum permissions requested by the protected Gateway workflow | Does not prove a target workflow's `GITHUB_TOKEN` permissions |
| Target workflow token | A workflow executing inside the destination repository | The exact workflow declares only the job permissions required by its steps; Actions are enabled and the workflow is enabled | Does not grant Gateway App permissions or installation scope |

## Operation-specific preflight

1. Resolve the exact configured Gateway repository; never assume the upstream author's instance.
2. Run GH-022 `gateway.instance.qualify` against the exact target and require `GATEWAY_INSTANCE_QUALIFIED`. Verify the returned Gateway ID/SHA, App ID, target ID, installation ID, visibility, and explicit minimum permission map.
3. Inspect the deployed Gateway implementation at the exact workflow SHA: capability catalog, request schema, strict validator, executor, atomic-claim controller, relevant workflow, and lifecycle reconciler. The repository's current `main` SHA alone is not deployment evidence.
4. Resolve the exact target App installation and verify the requested permission subset. Do not infer it from repository Actions settings or a prior operation.
5. If a target-owned workflow is dispatched, read the exact workflow file and confirm it is present, enabled, accepts the required typed inputs, and has the minimum `permissions:` at job scope. Keep workflow-token permission checks separate from App installation permission checks.
6. Verify the operation's lifecycle contract: exact request ID and digest, queue marker, terminal result schema, target resource identity, and any required linked PR/merge/audit fields. Missing lifecycle metadata blocks Apply.
7. Run Preview where the operation defines one. Preview must be read-only and bind the exact target SHA, source SHA, plan digest, permissions, and operation contract version. Apply must consume that exact Preview without widening permissions.

## Failure taxonomy

| Code / condition | Correct owner | Safe handling |
|---|---|---|
| Gateway repository or deployed SHA cannot be verified | Gateway operator / control plane | Stop before Inbox mutation; do not guess a runtime |
| Target App is not installed or requested permission is absent | Target owner / App administrator | Report the exact missing App permission; do not request unrelated grants |
| Gateway atomic claim returns an HTTP 5xx or uncertain read-back | Gateway claim controller | Reconcile the exact claim ref and metadata; do not call it a target workflow permission failure |
| Target workflow is absent or disabled | Target repository | Report exact workflow path and enabled state; do not dispatch a substitute workflow |
| Target workflow job token lacks a declared permission | Target workflow definition | Correct only the relevant job-level permission through a reviewed change; do not broaden all workflow permissions |
| Contract version or required result metadata is unsupported/missing | Bootstrap/Gateway contract owners | Block Apply and implement a versioned compatibility migration |

## Least-privilege rules

- Never request every App permission as a generic compatibility workaround.
- Never add `workflows:write` to a target workflow token to compensate for a Gateway-side claim/ref write failure.
- Never add target secrets, App private keys, PATs, JWTs, or installation tokens to a consumer repository.
- Never infer App installation permissions from a successful `GITHUB_TOKEN` workflow run.
- Never treat Issue creation, workflow dispatch acceptance, or PR creation as terminal completion.
- Keep ambiguous mutation outcomes open and quarantined until the exact target resource can be read back.
- Close only after the operation's documented terminal postcondition is independently verified.

## Bootstrap responsibilities

Bootstrap owns the consumer-side documentation, schemas, template workflows, and compatibility checks that it actually ships. It must surface the operation's required contract version and target workflow inputs/permissions when those are part of the Bootstrap-owned template. It must not claim to verify the Gateway's live installation permissions from a local Preview; the protected Gateway qualification and token-mint steps are authoritative for that layer.

Gateway owns its control-plane token, atomic claim store, deployed workflow SHA, operation registry, target App token minting, and final result reconciliation. A Gateway-side storage error is repaired in Gateway, not by changing a consumer workflow.

## Bootstrap Template Update lifecycle

For Template Update Apply, a successful `PULL_REQUEST_CREATED` result is an intermediate state. The source request remains open until the exact target PR is merged and the post-merge repository-administration audit returns `MATCH`. A closed-unmerged PR, missing PR, changed head, uncorrelated run, or unavailable audit is not success and must not be blindly replayed.