# Trusted Bootstrap Repair v1: installation and legacy migration

## What the workflow does

The managed workflow at .github/workflows/trusted-bootstrap-repair.yml accepts only a Gateway-dispatched workflow_dispatch event from mojtaba-repository-automation[bot]. It checks out the Gateway validator at the immutable gateway_ref in .github/agent-gateway.json, verifies the exact Gateway source Issue and requester, validates the target PR and content digests, then prepares a normal issue-linked PR from the protected default branch.

The workflow never executes candidate PR code. It reads candidate file bytes as data, applies only the path set registered for the exact target repository and repair profile, and verifies the created PR and content by read-back. It never writes directly to the protected default branch, changes required checks, edits rulesets, or grants bypass.

The candidate PR is evidence-only: its body must contain exactly one standalone `Refs #N` line naming an open, non-PR tracking Issue in this repository. In the task contract, `source_issue_number` is this tracking Issue; the candidate PR is discovered independently by exact base/head SHA and authenticated author. The generated repair branch is derived from the tracking Issue's canonical type and number, never from the candidate PR number; the generated PR uses `Closes #N` so the tracking Issue closes only after the generated repair PR merges.

## New repositories

1. Install the current Bootstrap release using the Gateway Preview/Apply adoption path.
2. Confirm .github/workflows/trusted-bootstrap-repair.yml is present and the manifest declares it as bootstrap-managed.
3. Confirm .github/agent-gateway.json.gateway_ref is a full immutable 40-character commit SHA and resolves to the reviewed Gateway validator.
4. Confirm the repository's normal PR gate is required and the default branch remains protected.
5. Run the protected self-test profile only on the Bootstrap test fixture. The candidate PR must link exactly one open tracking Issue with a standalone `Refs #N` line. Verify that the workflow creates the canonical `fix/issue-N` repair PR from that Issue, that required checks pass, and that the PR and file content are read back exactly.
6. Keep the candidate PR separate and unmerged. Merge the generated repair PR only after its checks pass; its `Closes #N` reference closes the tracking Issue. Remove remaining test branches through Gateway after verifying no open PR references them.

## Existing Bootstrap consumers

1. Discover the consumer's current default branch SHA, installed manifest, Gateway pin, active rulesets, classic branch protection, required checks, and existing repair PRs.
2. Run Bootstrap Template Update Preview against the exact current destination SHA. Do not overwrite owner-managed files or rewrite unrelated settings.
3. Include the repair workflow, the immutable Gateway pin, and its manifest managed-path declaration in one reviewed Template Update PR.
4. Apply only after exact-head policy and package-integrity checks pass. Verify the merged commit and read back the installed workflow and pin.
5. Dispatch repairs only after installation is verified on the protected default branch.

## Legacy repositories with a trusted-base check deadlock

A PR-only migration cannot repair a required check that loads its validator from the protected base branch when that validator is itself the defect. The candidate PR will continue to be evaluated by the old base-branch validator. Installing a new workflow in an ordinary PR does not change this fact.

The safe migration has two distinct phases:

1. **Prepare and independently validate.** Install or otherwise invoke the trusted workflow from a protected ref, verify the Gateway request, exact repository, exact base/head SHAs, current/proposed content digests, and fixed repair profile. Produce a repair PR and retain the complete read-back evidence.
2. **One-time protected-branch migration.** If the existing required check still blocks the repair PR, a repository administrator must authorize a narrowly scoped, temporary migration exception. The exception must be limited to the Gateway App and the single repair PR, must not weaken or remove unrelated checks, and must be removed immediately after the merge. Read back the full ruleset and branch protection before and after the operation. If that authorization is not available, stop before merging; do not fabricate status checks, push to the protected branch, or disable policy.

The workflow does not create this exception automatically. The Gateway control plane must record the exact pre-state, intended temporary delta, target PR/head SHA, actor, App identity, expiry/rollback condition, and post-state read-back. A migration is complete only when the repair commit is on the default branch, the original required checks are restored, the temporary exception is absent, and a fresh main-branch CI run succeeds.

## Recovery and idempotency

- Reuse the deterministic `fix/issue-N` branch derived from the linked open tracking Issue if its exact content and PR read-back match the request; never derive `issue-N` from the candidate PR number.
- Reject a pre-existing branch with different content; do not create recovery-N duplicates automatically.
- If the base SHA, candidate head SHA, source Issue, installation identity, or content digest changes, create a new Preview request bound to the new facts.
- Keep candidate and generated repair PRs open until the generated PR has passed checks and its merge is verified.
- Never delete a branch while an open PR or useful unmerged work still references it.


## Failure diagnostics

The trusted repair helper reports failed GitHub CLI requests with the HTTP status and a bounded diagnostic message when GitHub provides one. The formatter removes authorization/cookie headers, token-like values, control characters, and excess output; it never prints request headers or credentials. Object and list requests use the same formatter.

A stale default-branch SHA is a separate preflight rejection, not a PR-creation API failure. The helper checks the exact dispatched base against the live default branch before it resolves candidate PRs or writes a repair branch, file, or PR. If the branch moved, create a new request bound to the new exact base/head facts rather than retrying the stale request.

## Evidence required for completion

- Gateway Preview and Apply result for the exact request ID.
- Immutable Gateway validator SHA and target workflow run URL.
- Exact source Issue author and dispatch correlation.
- Target repository ID, default branch, base SHA, candidate PR number/head SHA.
- Before and proposed file SHA-256 values and canonical request digest.
- Generated repair PR number, branch, head SHA, and exact file read-back.
- Required-check results, merge SHA, fresh main CI result, and ruleset/branch-protection read-back showing restoration.
