# Bootstrap Self-Adoption and Self-Hosting Architecture

- **Status:** Accepted decision; implementation tracked by [#272](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/272).
- **Decision date:** 2026-12-10
- **Related:** [Adoption program #149](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/149), [credential-agnostic GitHub client #247](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/247), [self-adoption conformance #273](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/273), [live acceptance #274](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/274).

## Context

This repository is both the canonical Bootstrap implementation and the reusable template source. It must demonstrate that the product can safely maintain a real repository without granting its in-development code authority over itself.

Using the current default branch as the source for updating that same branch creates a circular and moving trust boundary. It also makes a successful run ambiguous: the candidate implementation would be validating and applying itself before it has passed the repository's normal release and review gates.

Self-adoption must therefore be a controlled, versioned conformance process, not a special privileged path and not a second updater.

## Decision

Bootstrap is both:

1. **Template Provider:** develops, validates, versions, and publishes reusable baseline artifacts.
2. **Template Consumer:** verifies and adopts a previously released baseline through the same ownership, preview, PR, CI, and read-back guarantees expected of independent consumers.

These roles are separated by an immutable release boundary. A candidate revision MUST NOT use itself, the moving default branch, or a mutable tag as its source of truth. Self-adoption MUST select a previously published release commit by its full immutable SHA.

For an already-enrolled repository with a valid current manifest, self-maintenance uses the canonical manifest-v2 template-update path. The first-adoption planner is used only if the repository has no valid Bootstrap manifest. A supported legacy manifest is migrated through the registered migration path. These routes must not be conflated.

## Lifecycle

1. **Develop:** make changes on a non-default branch.
2. **Validate:** run the complete unit suite, compatibility validation, policy checks, and required CI on the exact candidate commit.
3. **Release:** publish a versioned GitHub Release whose API metadata reports `immutable: true`; its tag must resolve to the exact full commit SHA.
4. **Select prior source:** for the current self-maintenance cycle, select a previously released Bootstrap SHA. Never select the candidate SHA or a moving ref.
5. **Preview:** observe the repository at one exact destination base SHA and produce the canonical deterministic plan and digest.
6. **Review plan:** inspect every path, ownership class, mode, digest, conflict, and intended change. Preview is read-only.
7. **Apply:** bind Apply to the reviewed plan digest, exact source SHA, and exact destination base SHA. Create one issue-linked branch and one PR.
8. **Verify:** read back the PR head, parent/base, changed path set, file modes, and content digests. Verify the exact-head CI results.
9. **Accept:** merge only through ordinary human review and the repository's required checks. No automatic merge.
10. **Close the evidence loop:** read back the merge commit and resulting manifest/file digests. The accepted release becomes eligible as the prior source for a later cycle.

The first cycle may require a deliberate bootstrap enrollment or migration if repository state does not yet satisfy the current manifest contract. That is a separately reviewed transition, not permission to skip the release boundary.

## Invariants

### Immutable source and destination snapshots

- Source content is read only from one full, verified, immutable Bootstrap commit SHA.
- The selected source must be a published prior release with GitHub `immutable: true`; a mutable or draft Release is never eligible.
- The release tag must resolve to the selected full commit SHA; its publication timestamp must precede the candidate commit timestamp.
- The selected source must not be the candidate under evaluation.
- Destination planning is based on one exact default-branch commit SHA.
- Apply rejects a stale destination base; it does not silently re-plan or widen the reviewed change.

### Ownership

The write set is exactly the paths classified as `bootstrap-managed`.

- `repository-owned`: preserve; never replace through template synchronization.
- `owner-managed`: preserve; requires a separate, explicitly authorized owner operation.
- `externally-managed`: preserve; the independent component remains authoritative.
- Unknown or ambiguous ownership: fail closed.

A matching path name does not establish Bootstrap ownership. Local drift in a Bootstrap-managed file is a conflict unless the canonical updater's explicit baseline rules prove that replacement is safe.

### Change safety

- Preview is read-only, deterministic, and repeatable.
- Apply is idempotent and bound to the reviewed plan.
- One issue-linked branch and one PR contain the complete proposed change.
- No direct default-branch writes, force pushes, ruleset bypass, automatic merge, permission changes, secret changes, or weakening of required checks.
- A divergent partial branch is never overwritten. Retries reuse work only after exact plan, parent, source, and content verification.
- Exact read-back is mandatory; successful dispatch or object creation alone is not success.

### Credential and execution boundary

The planner and change-set model are credential-agnostic. Bootstrap accepts an already-constructed GitHub API client; it does not create JWTs, read App private keys, mint installation tokens, or persist credentials.

The configured Gateway App is the preferred privileged execution authority for Gateway-backed operations. Gateway alone owns its App credentials. A direct GitHub Connector or another authorized client may be injected where supported. Gateway is not a runtime dependency of Bootstrap consumers, and the planner must not depend on Gateway-specific authentication semantics.

This contract is implemented in coordination with [#247](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/247). Do not treat the current CLI-backed implementation or a destination workflow token as proof of the required Gateway App-backed path.

## State model and claims

The following conformance states describe the observed relationship between a repository and a selected Bootstrap contract:

| State | Meaning |
|---|---|
| `NOT_ADOPTED` | No valid Bootstrap manifest/ownership enrollment is present. |
| `ADOPTED` | A valid manifest and exact managed-file state match the recorded accepted Bootstrap source/baseline. |
| `DRIFTED` | A valid adoption exists, but one or more managed paths differ from the recorded baseline or desired source. |
| `NON_COMPLIANT` | The manifest, ownership model, component compatibility, or safety invariants are invalid or ambiguous. |

A state is meaningful only with its observation timestamp, exact destination SHA, exact Bootstrap source SHA, and relevant plan/manifest digests. It is not a permanent claim about a moving repository.

A manifest, generated fixture, successful unit test, or open PR does not by itself prove live self-adoption. A **live accepted self-adoption** claim requires all of the following:

- prior released source tag/version and full source SHA;
- exact destination base SHA and canonical plan digest;
- issue-linked PR number, exact head SHA, and exact changed paths/modes/digests;
- passing required checks for that exact head;
- merge commit SHA from normal repository policy;
- post-merge read-back of manifest and all Bootstrap-managed file digests.

If any item is missing, report the result as incomplete or unverified rather than adopted.

## Conformance and live acceptance

Automated conformance tests MUST prove prior-release selection, moving-ref rejection, deterministic planning, ownership preservation, drift/conflict handling, stale-base rejection, idempotent retry, exact PR read-back, and no default-branch mutation before merge. Tests must run without a GitHub CLI installation or authenticated CLI session.

A separate live acceptance procedure MUST use a qualified Gateway App-backed client for the exact public target, or explicitly record the authorized adapter used. It must produce the evidence listed above. Fake clients and fixtures prove deterministic logic only; they do not prove live Gateway identity, permissions, or GitHub writes.

Implementation is split deliberately:

- [#247](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/247): inject credential-agnostic GitHub client and remove implicit CLI identity.
- [#273](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/273): deterministic prior-release self-adoption conformance.
- [#274](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/274): live Gateway-backed acceptance and evidence record.
- [#228](https://github.com/mojtaba-arvin/github-repository-bootstrap/issues/228): preserve API errors and valid adoption branch naming.

## Consequences

Bootstrap can prove that its released contract is usable by a real repository without trusting its own unreviewed development state. The process adds a release boundary and explicit evidence collection, but does not add a second planner, a fleet manager, a hosted control plane, or a runtime dependency for consumers.

The same safety contract applies to self-maintenance and independent adopters. Self-hosting is a conformance property, not an exemption from repository governance.
