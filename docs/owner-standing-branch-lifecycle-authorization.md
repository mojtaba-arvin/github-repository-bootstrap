# Autonomous Branch Lifecycle Policy

## Contract

Bootstrap adopters inherit `owner-branch-lifecycle-authorization:v1` from the configured central Gateway. The Gateway policy is the sole source of owner authorization; this template must not create a second per-repository confirmation ceremony.

For repositories covered by the owner's standing policy, agents must not ask for per-branch deletion approval, per-batch authorization, repeated GH-005 race acknowledgement, or confirmation to continue routine merge/repair/cleanup work. Gateway creates internal authorization records and child requests automatically. The internal authorization record is not a user-facing confirmation request.

The policy scope is resolved by Gateway from authenticated actor and target repository identity. A consumer must never infer that a repository is covered merely because it uses Bootstrap. If the owner policy is unavailable, revoked, or does not cover the target, continue non-destructive work and report the exact missing policy capability without asking a question whose answer is already represented by owner policy.

## Autonomous disposition

- Wanted unique work: create/reuse an issue-linked PR, port changes without rewriting shared history, repair conflicts/failing checks, and merge only after required reviews and checks pass.
- Already integrated or redundant work: verify exact tree/blob equivalence or merged history, then close obsolete work and request guarded deletion through Gateway.
- Terminal work with no unique material and no active dependency: close related obsolete PRs and request guarded deletion through Gateway.
- Unique content that is demonstrably obsolete or superseded: record the exact paths and evidence, then use the standing authorization's bounded discard rules; do not ask the owner again.
- Unique content that may still be useful or whose purpose is ambiguous: preserve it, continue investigating and porting candidate changes; never silently discard it.
- Active PR, workflow, checkpoint, release, or dependency: preserve only that ref until its concrete dependency is resolved.
- Incomplete inventory or changed SHA: block only the dependent destructive action and continue independent work.

## Safety is not optional

The standing authorization does not bypass default/protected branches, rulesets, required reviews/checks, privacy boundaries, exact expected SHA checks, or repository-local stronger controls. GH-005's compare-then-delete race is acknowledged once at policy enrollment; it remains non-atomic and must be mitigated by immediate SHA revalidation, serialized mutations, and read-after-delete. No agent may describe it as atomic.

Archive/provenance retention is not a default. Use it only when the owner explicitly requests recoverability and the information cannot be preserved in the normal PR, Issue, manifest, report, or evidence index.

## Agent continuation contract

A policy or preflight failure is a typed outcome for the affected action, not a reason to stop the entire task. Continue roadmap implementation, independent PRs, tests, reviews, and other repositories. Do not ask the user to select among routine lifecycle dispositions already determined by evidence and this policy. Log exact blockers and retry only after their underlying state changes.

## Propagated surfaces

This contract applies to the Branch Lifecycle Skill and playbook, Bootstrap Adoption guidance, Gateway Operation Routing guidance, and any generated adopter manifest or skill package that carries branch-lifecycle instructions. Local consumer customization may add stricter safeguards but must not reintroduce per-operation confirmation for covered repositories.
